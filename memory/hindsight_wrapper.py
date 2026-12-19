"""Verified Hindsight Python client wrapper with timeout handling and local persistence fallback.

Uses hindsight-client 1.3.2 async methods (acreate_bank, aretain, arecall, areflect,
alist_memories) when HINDSIGHT_API_KEY is configured, and falls back cleanly to a
persistent JSON-backed local memory engine when running offline or in tests.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from backend.config import DATA_DIR, Settings, get_settings
from memory.schemas import MemoryItem

logger = logging.getLogger(__name__)


class MemoryBackendError(RuntimeError):
    """Raised when the remote memory backend fails or times out."""


class MemoryBackendProtocol(Protocol):
    """Protocol implemented by both HindsightCloudBackend and LocalMemoryBackend."""

    mode: str

    async def ensure_bank(self, bank_id: str, name: str, mission: str) -> None: ...

    async def retain(
        self,
        bank_id: str,
        content: str,
        *,
        context: str | None = None,
        timestamp: str | None = None,
        metadata: dict[str, str] | None = None,
        tags: list[str] | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]: ...

    async def recall(
        self,
        bank_id: str,
        query: str,
        *,
        max_tokens: int = 2048,
        budget: str = "mid",
        tags: list[str] | None = None,
        source: str = "personal",
    ) -> list[MemoryItem]: ...

    async def reflect(
        self,
        bank_id: str,
        query: str,
        *,
        budget: str = "low",
        context: str | None = None,
    ) -> str: ...

    async def list_memories(self, bank_id: str, limit: int = 100) -> list[MemoryItem]: ...

    async def close(self) -> None: ...


class HindsightCloudBackend:
    """Async wrapper over the official `hindsight-client` SDK."""

    mode = "hindsight_cloud"

    def __init__(self, settings: Settings) -> None:
        try:
            from hindsight_client import Hindsight
        except ImportError as exc:
            raise RuntimeError(
                "HINDSIGHT_API_KEY is configured, but 'hindsight-client' is not installed. "
                "Install it with `pip install hindsight-client>=1.3.2`."
            ) from exc

        self._settings = settings
        self._timeout = settings.hindsight_timeout_seconds
        self._client = Hindsight(
            base_url=settings.hindsight_base_url,
            api_key=settings.hindsight_api_key,
            timeout=self._timeout,
            user_agent="supportmind/0.1.0",
        )
        self._known_banks: set[str] = set()

    async def ensure_bank(self, bank_id: str, name: str, mission: str) -> None:
        if bank_id in self._known_banks:
            return
        try:
            await asyncio.wait_for(
                self._client.acreate_bank(
                    bank_id=bank_id,
                    name=name,
                    reflect_mission=mission,
                    retain_mission=(
                        "Extract factual support events, integration details, error codes, "
                        "attempted fixes, outcomes (worked/failed), customer sentiment, "
                        "preferences, and agent promises."
                    ),
                ),
                timeout=self._timeout,
            )
            self._known_banks.add(bank_id)
        except Exception as exc:  # noqa: BLE001
            raise MemoryBackendError(f"Hindsight ensure_bank failed for {bank_id}: {exc}") from exc

    async def retain(
        self,
        bank_id: str,
        content: str,
        *,
        context: str | None = None,
        timestamp: str | None = None,
        metadata: dict[str, str] | None = None,
        tags: list[str] | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        safe_meta = {str(k): str(v) for k, v in (metadata or {}).items() if v is not None}
        try:
            resp = await asyncio.wait_for(
                self._client.aretain(
                    bank_id=bank_id,
                    content=content,
                    timestamp=timestamp,
                    context=context,
                    document_id=document_id,
                    metadata=safe_meta or None,
                    tags=tags,
                ),
                timeout=self._timeout,
            )
            return {
                "success": bool(resp.success),
                "bank_id": resp.bank_id,
                "items_count": resp.items_count,
            }
        except Exception as exc:  # noqa: BLE001
            raise MemoryBackendError(f"Hindsight retain failed for {bank_id}: {exc}") from exc

    async def recall(
        self,
        bank_id: str,
        query: str,
        *,
        max_tokens: int = 2048,
        budget: str = "mid",
        tags: list[str] | None = None,
        source: str = "personal",
    ) -> list[MemoryItem]:
        try:
            resp = await asyncio.wait_for(
                self._client.arecall(
                    bank_id=bank_id,
                    query=query,
                    max_tokens=max_tokens,
                    budget=budget,
                    tags=tags,
                ),
                timeout=self._timeout,
            )
            items: list[MemoryItem] = []
            for r in resp.results or []:
                score = float(r.scores.final) if (r.scores and r.scores.final is not None) else 0.0
                occurred_at = r.occurred_start or r.mentioned_at
                items.append(
                    MemoryItem(
                        id=r.id,
                        text=r.text,
                        memory_type=r.type or "experience",
                        source="global" if source == "global" else "personal",
                        score=round(score, 4),
                        occurred_at=occurred_at,
                        context=r.context,
                        metadata=dict(r.metadata or {}),
                        tags=list(r.tags or []),
                    )
                )
            return items
        except Exception as exc:  # noqa: BLE001
            raise MemoryBackendError(f"Hindsight recall failed for {bank_id}: {exc}") from exc

    async def reflect(
        self,
        bank_id: str,
        query: str,
        *,
        budget: str = "low",
        context: str | None = None,
    ) -> str:
        try:
            resp = await asyncio.wait_for(
                self._client.areflect(
                    bank_id=bank_id,
                    query=query,
                    budget=budget,
                    context=context,
                ),
                timeout=self._timeout,
            )
            return (resp.text or "").strip()
        except Exception as exc:  # noqa: BLE001
            raise MemoryBackendError(f"Hindsight reflect failed for {bank_id}: {exc}") from exc

    async def list_memories(self, bank_id: str, limit: int = 100) -> list[MemoryItem]:
        try:
            resp = await asyncio.wait_for(
                self._client.alist_memories(bank_id=bank_id, limit=limit),
                timeout=self._timeout,
            )
            items: list[MemoryItem] = []
            for unit in getattr(resp, "items", []) or []:
                occurred_at = (
                    getattr(unit, "occurred_start", None)
                    or getattr(unit, "mentioned_at", None)
                    or getattr(unit, "var_date", None)
                    or None
                )
                if occurred_at is not None and not isinstance(occurred_at, str):
                    occurred_at = str(occurred_at)
                raw_meta = getattr(unit, "metadata", None) or {}
                safe_meta = {str(k): str(v) for k, v in raw_meta.items() if v is not None}
                items.append(
                    MemoryItem(
                        id=str(getattr(unit, "id", uuid.uuid4())),
                        text=str(getattr(unit, "text", "") or ""),
                        memory_type=str(getattr(unit, "fact_type", None) or "experience"),
                        source="global" if "global" in bank_id else "personal",
                        score=1.0,
                        occurred_at=occurred_at,
                        context=getattr(unit, "context", None),
                        metadata=safe_meta,
                        tags=list(getattr(unit, "tags", None) or []),
                    )
                )
            return items
        except Exception as exc:  # noqa: BLE001
            raise MemoryBackendError(f"Hindsight list_memories failed for {bank_id}: {exc}") from exc

    async def close(self) -> None:
        await self._client.aclose()


_TOKEN_RE = re.compile(r"[a-z0-9_]{2,}")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


class LocalMemoryBackend:
    """Persistent JSON-backed local memory backend mirroring Hindsight's bank/retain/recall/reflect API.

    Used automatically when HINDSIGHT_API_KEY is not configured or in isolated unit tests,
    so the full application and persistence across server restarts can be verified locally.
    """

    mode = "local_fallback"

    def __init__(self, store_path: Path | None = None) -> None:
        self._store_path = store_path or (DATA_DIR / "local_memory_store.json")
        self._lock = asyncio.Lock()
        self._data: dict[str, dict[str, Any]] = {"banks": {}}
        self._load()

    def _load(self) -> None:
        if self._store_path.exists():
            try:
                self._data = json.loads(self._store_path.read_text(encoding="utf-8"))
                if "banks" not in self._data:
                    self._data = {"banks": {}}
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to load local memory store: %s", exc)
                self._data = {"banks": {}}

    def _save(self) -> None:
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._store_path.with_suffix(f"{self._store_path.suffix}.tmp")
        tmp_path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        os.replace(tmp_path, self._store_path)

    async def ensure_bank(self, bank_id: str, name: str, mission: str) -> None:
        async with self._lock:
            banks = self._data.setdefault("banks", {})
            if bank_id not in banks:
                banks[bank_id] = {"name": name, "mission": mission, "items": []}
                self._save()

    async def retain(
        self,
        bank_id: str,
        content: str,
        *,
        context: str | None = None,
        timestamp: str | None = None,
        metadata: dict[str, str] | None = None,
        tags: list[str] | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        async with self._lock:
            banks = self._data.setdefault("banks", {})
            bank = banks.setdefault(bank_id, {"name": bank_id, "mission": "", "items": []})
            ts = timestamp or datetime.now(UTC).isoformat()
            item_id = str(uuid.uuid4())
            entry = {
                "id": item_id,
                "text": content,
                "type": "experience",
                "occurred_at": ts,
                "context": context,
                "document_id": document_id,
                "metadata": {str(k): str(v) for k, v in (metadata or {}).items() if v is not None},
                "tags": list(tags or []),
            }
            # Avoid exact duplicate content inside the same bank
            if not any(existing.get("text") == content and existing.get("occurred_at") == ts for existing in bank["items"]):
                bank["items"].append(entry)
                self._save()
            return {"success": True, "bank_id": bank_id, "items_count": 1}

    async def recall(
        self,
        bank_id: str,
        query: str,
        *,
        max_tokens: int = 2048,
        budget: str = "mid",
        tags: list[str] | None = None,
        source: str = "personal",
    ) -> list[MemoryItem]:
        async with self._lock:
            bank = self._data.get("banks", {}).get(bank_id)
            if not bank:
                return []
            items = list(bank.get("items", []))

        query_tokens = _tokenize(query)
        scored: list[tuple[float, dict[str, Any]]] = []
        total = len(items)
        for idx, entry in enumerate(items):
            if tags:
                entry_tags = set(entry.get("tags", []))
                if not entry_tags.intersection(tags):
                    continue
            text_blob = " ".join(
                [
                    entry.get("text", ""),
                    entry.get("context") or "",
                    " ".join(entry.get("tags", [])),
                    " ".join(entry.get("metadata", {}).values()),
                ]
            )
            item_tokens = _tokenize(text_blob)
            overlap = len(query_tokens & item_tokens)
            union = max(1, len(query_tokens | item_tokens))
            jaccard = overlap / union
            coverage = overlap / max(1, len(query_tokens))
            recency_boost = 0.15 * ((idx + 1) / max(1, total))
            score = min(0.99, (0.55 * coverage) + (0.30 * jaccard) + recency_boost)
            if overlap == 0 and query_tokens:
                # Still keep very recent memories with low baseline score so context isn't lost
                score = round(0.12 * ((idx + 1) / max(1, total)), 4)
            scored.append((round(score, 4), entry))

        scored.sort(key=lambda pair: (pair[0], pair[1].get("occurred_at") or ""), reverse=True)
        limit = 5 if budget == "low" else (10 if budget == "mid" else 16)
        char_budget = max_tokens * 4
        used_chars = 0
        results: list[MemoryItem] = []
        for score, entry in scored[:limit]:
            text = entry.get("text", "")
            if used_chars + len(text) > char_budget and results:
                break
            used_chars += len(text)
            results.append(
                MemoryItem(
                    id=entry["id"],
                    text=text,
                    memory_type=entry.get("type", "experience"),
                    source="global" if source == "global" else "personal",
                    score=score,
                    occurred_at=entry.get("occurred_at"),
                    context=entry.get("context"),
                    metadata=dict(entry.get("metadata") or {}),
                    tags=list(entry.get("tags") or []),
                )
            )
        return results

    async def reflect(
        self,
        bank_id: str,
        query: str,
        *,
        budget: str = "low",
        context: str | None = None,
    ) -> str:
        items = await self.list_memories(bank_id, limit=50)
        if not items:
            return "No prior interaction memories recorded for this customer yet."
        integrations: list[str] = []
        failed: list[str] = []
        worked: list[str] = []
        prefs: list[str] = []
        sentiments: list[int] = []
        for item in items:
            meta = item.metadata
            if meta.get("integration") and meta["integration"] not in ("none", ""):
                integrations.append(meta["integration"])
            if meta.get("outcome") == "failed" and meta.get("fix_attempted"):
                failed.append(meta["fix_attempted"])
            if meta.get("outcome") == "worked" and meta.get("fix_attempted"):
                worked.append(meta["fix_attempted"])
            if meta.get("preferences"):
                prefs.extend([p.strip() for p in meta["preferences"].split(",") if p.strip()])
            if meta.get("sentiment_score"):
                try:
                    sentiments.append(int(meta["sentiment_score"]))
                except ValueError:
                    pass

        parts: list[str] = []
        if integrations:
            unique_ints = sorted(set(integrations))
            parts.append(f"Uses {', '.join(unique_ints)}")
        if prefs:
            parts.append(f"preferences: {', '.join(sorted(set(prefs)))}")
        if failed:
            parts.append(f"avoid repeating failed fixes ({'; '.join(dict.fromkeys(failed))})")
        if worked:
            parts.append(f"previously successful fixes ({'; '.join(dict.fromkeys(worked))})")
        if sentiments:
            avg = sum(sentiments) / len(sentiments)
            trend = "elevated frustration" if sentiments[-1] >= 4 else "moderate/calm"
            parts.append(f"sentiment avg {avg:.1f}/5 ({trend})")
        if not parts:
            latest = items[-1].text[:180]
            return f"Recent history: {latest}"
        return "; ".join(parts) + "."

    async def list_memories(self, bank_id: str, limit: int = 100) -> list[MemoryItem]:
        async with self._lock:
            bank = self._data.get("banks", {}).get(bank_id)
            if not bank:
                return []
            raw_items = list(bank.get("items", []))[-limit:]
        return [
            MemoryItem(
                id=entry["id"],
                text=entry.get("text", ""),
                memory_type=entry.get("type", "experience"),
                source="global" if "global" in bank_id else "personal",
                score=1.0,
                occurred_at=entry.get("occurred_at"),
                context=entry.get("context"),
                metadata=dict(entry.get("metadata") or {}),
                tags=list(entry.get("tags") or []),
            )
            for entry in raw_items
        ]

    async def close(self) -> None:
        return None


def create_memory_backend(settings: Settings | None = None) -> MemoryBackendProtocol:
    """Instantiate HindsightCloudBackend when API key is configured, else LocalMemoryBackend in non-prod."""
    cfg = settings or get_settings()
    if cfg.has_hindsight_credentials:
        logger.info("Using durable Hindsight Cloud backend at %s", cfg.hindsight_base_url)
        return HindsightCloudBackend(cfg)
    if cfg.is_production and not cfg.allow_local_memory_fallback:
        raise RuntimeError(
            "Refusing to start with ephemeral LocalMemoryBackend in production. "
            "Configure HINDSIGHT_API_KEY and HINDSIGHT_BASE_URL for durable persistence "
            "(or set ALLOW_LOCAL_MEMORY_FALLBACK=true only for non-critical testing)."
        )
    logger.warning(
        "HINDSIGHT_API_KEY not configured; using LocalMemoryBackend fallback at %s "
        "(env=%s, durable=false)",
        DATA_DIR / "local_memory_store.json",
        cfg.app_env,
    )
    return LocalMemoryBackend()
