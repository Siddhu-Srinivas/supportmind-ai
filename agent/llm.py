"""Resilient Groq LLM wrapper with retries, backoff, JSON repair, model fallback, and streaming."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from collections.abc import AsyncIterator
from typing import Any, TypeVar

from groq import APIConnectionError, APIStatusError, APITimeoutError, AsyncGroq, RateLimitError
from pydantic import BaseModel

from backend.config import Settings, get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _longest_tag_prefix_suffix(text_lower: str, tag: str) -> int:
    """Return length of the longest suffix of ``text_lower`` that is a proper prefix of ``tag``."""
    max_len = min(len(text_lower), len(tag) - 1)
    for length in range(max_len, 0, -1):
        if text_lower.endswith(tag[:length]):
            return length
    return 0


class ThinkTagStreamFilter:
    """Buffered streaming parser that strips ``<think>...</think>`` blocks across chunk boundaries."""

    OPEN_TAG = "<think>"
    CLOSE_TAG = "</think>"

    def __init__(self) -> None:
        self._buffer = ""
        self._in_think = False
        self._emitted_any = False

    def feed(self, chunk: str) -> str:
        """Consume one streamed chunk and return safe text ready to emit to users."""
        if not chunk:
            return ""

        self._buffer += chunk
        out_parts: list[str] = []

        while self._buffer:
            lower = self._buffer.lower()
            if not self._in_think:
                open_idx = lower.find(self.OPEN_TAG)
                if open_idx != -1:
                    if open_idx > 0:
                        safe = self._buffer[:open_idx]
                        out_parts.append(safe)
                        self._emitted_any = True
                    self._buffer = self._buffer[open_idx + len(self.OPEN_TAG) :]
                    self._in_think = True
                    continue

                hold_len = _longest_tag_prefix_suffix(lower, self.OPEN_TAG)
                emit_end = len(self._buffer) - hold_len
                if emit_end > 0:
                    safe = self._buffer[:emit_end]
                    if not self._emitted_any:
                        safe = safe.lstrip()
                    if safe:
                        out_parts.append(safe)
                        self._emitted_any = True
                self._buffer = self._buffer[emit_end:]
                break

            close_idx = lower.find(self.CLOSE_TAG)
            if close_idx != -1:
                self._buffer = self._buffer[close_idx + len(self.CLOSE_TAG) :]
                self._in_think = False
                if not self._emitted_any:
                    self._buffer = self._buffer.lstrip()
                continue

            # Keep only a possible partial closing tag tail while discarding reasoning text
            hold_len = _longest_tag_prefix_suffix(lower, self.CLOSE_TAG)
            self._buffer = self._buffer[len(self._buffer) - hold_len :] if hold_len else ""
            break

        return "".join(out_parts)

    def flush(self) -> str:
        """Finalize stream safely: drop unclosed reasoning or partial opening tag prefixes."""
        if self._in_think:
            self._buffer = ""
            return ""

        remainder = self._buffer
        self._buffer = ""
        if not remainder:
            return ""

        # Drop trailing incomplete `<think` fragment at stream EOF
        lower = remainder.lower()
        if self.OPEN_TAG.startswith(lower):
            return ""
        hold_len = _longest_tag_prefix_suffix(lower, self.OPEN_TAG)
        safe = remainder[: len(remainder) - hold_len] if hold_len else remainder
        if not self._emitted_any:
            safe = safe.lstrip()
        if safe:
            self._emitted_any = True
        return safe


def repair_and_parse_json(raw_text: str) -> dict[str, Any]:
    """Extract and repair JSON from messy LLM output (code fences, <think> tags, trailing commas).

    Args:
        raw_text: Raw model output string.

    Returns:
        Parsed dictionary.

    Raises:
        ValueError: If valid JSON cannot be recovered.
    """
    if not raw_text or not raw_text.strip():
        raise ValueError("Empty LLM response")

    text = _THINK_BLOCK_RE.sub("", raw_text).strip()
    fence_match = _CODE_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1).strip()

    # Fast path
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Extract balanced outermost JSON object
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object delimiters found")

    candidate = text[start : end + 1]
    # Remove trailing commas before } or ]
    candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
    # Replace smart quotes
    candidate = candidate.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'")

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON repair failed: {exc}") from exc

    raise ValueError("Parsed JSON was not an object")


class GroqLLMClient:
    """Groq async client with exponential backoff, primary->fallback model switching, and graceful degradation."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self.primary_model = self._settings.groq_primary_model
        self.fallback_model = self._settings.groq_fallback_model
        self._client: AsyncGroq | None = (
            AsyncGroq(api_key=self._settings.groq_api_key, timeout=30.0)
            if self._settings.has_groq_credentials
            else None
        )

    @property
    def is_configured(self) -> bool:
        return self._client is not None

    async def _call_model_with_retry(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 900,
        json_mode: bool = False,
        max_attempts: int = 3,
    ) -> str:
        if self._client is None:
            raise RuntimeError("GROQ_API_KEY is not configured")

        last_err: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}

                completion = await self._client.chat.completions.create(**kwargs)
                content = completion.choices[0].message.content or ""
                # Strip reasoning tags if qwen emits them
                return _THINK_BLOCK_RE.sub("", content).strip()
            except (RateLimitError, APITimeoutError, APIConnectionError, APIStatusError) as exc:
                last_err = exc
                status = getattr(exc, "status_code", None)
                # Fail fast on permanent 401/403/404 model/auth errors
                if status in (401, 403, 404):
                    raise RuntimeError(f"Model {model} unavailable ({status}): {exc}") from exc
                # On 400 with json_mode (e.g. tool/json format rejection), retry without json_mode once
                if status == 400 and json_mode:
                    logger.warning("Model %s rejected json_mode; retrying as plain text", model)
                    json_mode = False
                    continue
                if attempt < max_attempts:
                    delay = (0.6 * (2 ** (attempt - 1))) + random.uniform(0.05, 0.25)
                    logger.warning(
                        "Groq %s transient error (attempt %d/%d): %s; backing off %.2fs",
                        model,
                        attempt,
                        max_attempts,
                        type(exc).__name__,
                        delay,
                    )
                    await asyncio.sleep(delay)
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                break

        raise RuntimeError(f"Model {model} failed after retries: {last_err}")

    async def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float = 0.35,
        max_tokens: int = 850,
    ) -> tuple[str, str]:
        """Generate text using primary model, then fallback model, returning (text, model_used)."""
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_prompt})

        for model in (self.primary_model, self.fallback_model):
            try:
                text = await self._call_model_with_retry(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=False,
                )
                if text:
                    return text, model
            except Exception as exc:  # noqa: BLE001
                logger.warning("Groq model %s failed: %s", model, exc)

        raise RuntimeError("All configured Groq models unavailable")

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[T],
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> tuple[T, str]:
        """Generate structured JSON validated against a Pydantic model with repair & fallback."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        for model in (self.primary_model, self.fallback_model):
            for use_json_mode in (True, False):
                try:
                    raw = await self._call_model_with_retry(
                        model=model,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        json_mode=use_json_mode,
                        max_attempts=2,
                    )
                    parsed_dict = repair_and_parse_json(raw)
                    validated = schema_cls.model_validate(parsed_dict)
                    return validated, model
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "JSON parse/model error on %s (json_mode=%s): %s",
                        model,
                        use_json_mode,
                        exc,
                    )

        raise RuntimeError("JSON completion failed across primary and fallback models")

    async def stream_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float = 0.35,
        max_tokens: int = 850,
    ) -> AsyncIterator[tuple[str, str]]:
        """Stream text tokens from primary model with automatic fallback to non-streaming or fallback model."""
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_prompt})

        if self._client is None:
            raise RuntimeError("GROQ_API_KEY is not configured")

        for model in (self.primary_model, self.fallback_model):
            try:
                stream = await self._client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                )
                tag_filter = ThinkTagStreamFilter()
                async for chunk in stream:
                    delta = chunk.choices[0].delta.content or ""
                    if not delta:
                        continue
                    safe_text = tag_filter.feed(delta)
                    if safe_text:
                        yield safe_text, model
                tail = tag_filter.flush()
                if tail:
                    yield tail, model
                return
            except Exception as exc:  # noqa: BLE001
                logger.warning("Streaming failed on %s: %s", model, exc)

        # Plain-text non-streaming final rescue
        text, model_used = await self.complete_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        yield text, model_used
