"""SQLite-backed persistent store for Smart Ticket Management and append-only audit logs."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR
from memory.schemas import Ticket, TicketEvent, TicketPriority, TicketStatus

# Allowed lifecycle transitions for ticket status updates
ALLOWED_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    "open": {"in_progress", "pending", "resolved", "closed"},
    "in_progress": {"open", "pending", "resolved", "closed"},
    "pending": {"open", "in_progress", "resolved", "closed"},
    "resolved": {"in_progress", "closed", "open"},
    "closed": {"open"},
}

# SLA resolution target hours by priority
SLA_TARGET_HOURS: dict[TicketPriority, int] = {
    "critical": 2,
    "high": 6,
    "medium": 24,
    "low": 72,
}

# Static support agent roster for assignment (demo/staging)
AGENT_ROSTER: list[dict[str, str]] = [
    {"id": "tier1-alex", "name": "Alex Nair (Tier-1)"},
    {"id": "tier2-maya", "name": "Maya Patel (Tier-2 Integrations)"},
    {"id": "tier2-dev", "name": "Dev Kulkarni (Tier-2 Billing)"},
    {"id": "eng-lead", "name": "Samira Rao (Engineering Lead)"},
]


class TicketConflictError(RuntimeError):
    """Raised when optimistic locking detects a concurrent ticket update."""


class InvalidTransitionError(ValueError):
    """Raised when an invalid ticket status transition is requested."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def compute_sla_due_at(created_at: datetime, priority: TicketPriority) -> str:
    hours = SLA_TARGET_HOURS.get(priority, 24)
    return _iso_utc(created_at + timedelta(hours=hours))


def _is_sla_breached(
    sla_due_at: str | None,
    status: str,
    now: datetime | None = None,
) -> bool:
    if not sla_due_at or status in {"resolved", "closed"}:
        return False
    ref = now or _utc_now()
    try:
        due = datetime.fromisoformat(sla_due_at.replace("Z", "+00:00"))
        if due.tzinfo is None:
            due = due.replace(tzinfo=UTC)
        return ref > due
    except ValueError:
        return False


class TicketStore:
    """Thread-safe SQLite ticket repository with WAL mode and immutable audit events."""

    def __init__(self, db_path: Path | str | None = None, seed_path: Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else (DATA_DIR / "supportmind_tickets.db")
        self.seed_path = seed_path or (DATA_DIR / "seed.json")
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self.seed_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    session_id TEXT,
                    subject TEXT NOT NULL,
                    description TEXT NOT NULL,
                    issue_category TEXT NOT NULL DEFAULT 'general_support',
                    product_area TEXT NOT NULL DEFAULT 'general',
                    integration TEXT NOT NULL DEFAULT 'none',
                    error_code TEXT,
                    status TEXT NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'in_progress', 'pending', 'resolved', 'closed')),
                    priority TEXT NOT NULL DEFAULT 'medium'
                        CHECK (priority IN ('low', 'medium', 'high', 'critical')),
                    outcome TEXT NOT NULL DEFAULT 'unknown'
                        CHECK (outcome IN ('worked', 'failed', 'unknown')),
                    sentiment_score INTEGER NOT NULL DEFAULT 3
                        CHECK (sentiment_score BETWEEN 1 AND 5),
                    assignee_id TEXT,
                    ai_summary TEXT,
                    fix_attempted TEXT NOT NULL DEFAULT '',
                    sla_due_at TEXT,
                    first_response_at TEXT,
                    resolved_at TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_tickets_customer_id
                    ON tickets(customer_id);
                CREATE INDEX IF NOT EXISTS idx_tickets_status_priority
                    ON tickets(status, priority);

                CREATE TABLE IF NOT EXISTS ticket_events (
                    event_id TEXT PRIMARY KEY,
                    ticket_id TEXT NOT NULL,
                    customer_id TEXT NOT NULL,
                    actor_type TEXT NOT NULL DEFAULT 'system'
                        CHECK (actor_type IN ('customer', 'agent', 'system')),
                    actor_id TEXT NOT NULL DEFAULT 'supportmind',
                    event_type TEXT NOT NULL,
                    old_value_json TEXT,
                    new_value_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_ticket_events_ticket_id
                    ON ticket_events(ticket_id);
                """
            )

    def _row_to_ticket(self, row: sqlite3.Row) -> Ticket:
        sla_due = row["sla_due_at"]
        status_val = row["status"]
        return Ticket(
            ticket_id=row["ticket_id"],
            customer_id=row["customer_id"],
            session_id=row["session_id"],
            subject=row["subject"],
            description=row["description"],
            issue_category=row["issue_category"],
            product_area=row["product_area"],
            integration=row["integration"],
            error_code=row["error_code"],
            status=status_val,
            priority=row["priority"],
            outcome=row["outcome"],
            sentiment_score=int(row["sentiment_score"]),
            assignee_id=row["assignee_id"],
            ai_summary=row["ai_summary"],
            fix_attempted=row["fix_attempted"] or "",
            sla_due_at=sla_due,
            sla_breached=_is_sla_breached(sla_due, status_val),
            first_response_at=row["first_response_at"],
            resolved_at=row["resolved_at"],
            version=int(row["version"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _row_to_event(self, row: sqlite3.Row) -> TicketEvent:
        return TicketEvent(
            event_id=row["event_id"],
            ticket_id=row["ticket_id"],
            customer_id=row["customer_id"],
            actor_type=row["actor_type"],
            actor_id=row["actor_id"],
            event_type=row["event_type"],
            old_value=json.loads(row["old_value_json"]) if row["old_value_json"] else None,
            new_value=json.loads(row["new_value_json"]) if row["new_value_json"] else None,
            created_at=row["created_at"],
        )

    def _insert_event(
        self,
        conn: sqlite3.Connection,
        *,
        ticket_id: str,
        customer_id: str,
        event_type: str,
        actor_type: str = "system",
        actor_id: str = "supportmind",
        old_value: dict[str, Any] | None = None,
        new_value: dict[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        ts = created_at or _iso_utc(_utc_now())
        conn.execute(
            """
            INSERT INTO ticket_events (
                event_id, ticket_id, customer_id, actor_type, actor_id,
                event_type, old_value_json, new_value_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"evt-{uuid.uuid4().hex[:10]}",
                ticket_id,
                customer_id,
                actor_type,
                actor_id,
                event_type,
                json.dumps(old_value) if old_value is not None else None,
                json.dumps(new_value) if new_value is not None else None,
                ts,
            ),
        )

    def seed_if_empty(self) -> int:
        """Seed initial historical tickets from data/seed.json only when the table is empty."""
        if not self.seed_path.exists():
            return 0
        with self._lock, self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            if count > 0:
                return 0
            payload = json.loads(self.seed_path.read_text(encoding="utf-8"))
            inserted = 0
            for entry in payload.get("customers", []):
                cid = entry["profile"]["customer_id"]
                for t in entry.get("tickets", []):
                    tid = t["ticket_id"]
                    ts_raw = t["timestamp"]
                    try:
                        created_dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                    except ValueError:
                        created_dt = _utc_now()
                    outcome = t.get("outcome", "unknown")
                    sentiment = int(t.get("sentiment_score", 3))
                    priority: TicketPriority = (
                        "critical"
                        if sentiment >= 5
                        else ("high" if sentiment == 4 else ("medium" if sentiment == 3 else "low"))
                    )
                    status_val: TicketStatus = "resolved" if outcome == "worked" else "open"
                    sla_due = compute_sla_due_at(created_dt, priority)
                    resolved_at = _iso_utc(created_dt + timedelta(hours=1)) if status_val == "resolved" else None
                    assignee = "tier2-maya" if priority in {"critical", "high"} else "tier1-alex"
                    summary = (
                        f"{t['integration']} ({t['error_code'] or t['product_area']}): "
                        f"{t['issue']}. Fix: {t['fix_attempted']} ({outcome})."
                    )
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO tickets (
                            ticket_id, customer_id, session_id, subject, description,
                            issue_category, product_area, integration, error_code,
                            status, priority, outcome, sentiment_score, assignee_id,
                            ai_summary, fix_attempted, sla_due_at, first_response_at,
                            resolved_at, version, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                        """,
                        (
                            tid,
                            cid,
                            None,
                            t["issue"][:160],
                            t.get("customer_message", t["issue"]),
                            f"{t['integration'].lower()}_{t['product_area']}",
                            t["product_area"],
                            t["integration"],
                            t.get("error_code"),
                            status_val,
                            priority,
                            outcome,
                            sentiment,
                            assignee,
                            summary,
                            t.get("fix_attempted", ""),
                            sla_due,
                            _iso_utc(created_dt + timedelta(minutes=10)),
                            resolved_at,
                            _iso_utc(created_dt),
                            _iso_utc(created_dt),
                        ),
                    )
                    self._insert_event(
                        conn,
                        ticket_id=tid,
                        customer_id=cid,
                        event_type="created",
                        actor_type="system",
                        actor_id="seed",
                        new_value={"status": status_val, "priority": priority, "assignee_id": assignee},
                        created_at=_iso_utc(created_dt),
                    )
                    inserted += 1
            return inserted

    def _next_ticket_id(self, conn: sqlite3.Connection) -> str:
        return f"CL-{uuid.uuid4().hex[:6].upper()}"

    def create_ticket(
        self,
        *,
        customer_id: str,
        subject: str,
        description: str,
        session_id: str | None = None,
        issue_category: str = "general_support",
        product_area: str = "general",
        integration: str = "none",
        error_code: str | None = None,
        priority: TicketPriority = "medium",
        sentiment_score: int = 3,
        assignee_id: str | None = None,
        ai_summary: str | None = None,
        fix_attempted: str = "",
    ) -> Ticket:
        now = _utc_now()
        now_iso = _iso_utc(now)
        sla_due = compute_sla_due_at(now, priority)
        with self._lock, self._connect() as conn:
            ticket_id = self._next_ticket_id(conn)
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, customer_id, session_id, subject, description,
                    issue_category, product_area, integration, error_code,
                    status, priority, outcome, sentiment_score, assignee_id,
                    ai_summary, fix_attempted, sla_due_at, first_response_at,
                    resolved_at, version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, 'unknown', ?, ?, ?, ?, ?, NULL, NULL, 1, ?, ?)
                """,
                (
                    ticket_id,
                    customer_id,
                    session_id,
                    subject.strip()[:200],
                    description.strip()[:4000],
                    issue_category,
                    product_area,
                    integration,
                    error_code,
                    priority,
                    max(1, min(5, int(sentiment_score))),
                    assignee_id,
                    ai_summary,
                    fix_attempted,
                    sla_due,
                    now_iso,
                    now_iso,
                ),
            )
            self._insert_event(
                conn,
                ticket_id=ticket_id,
                customer_id=customer_id,
                event_type="created",
                actor_type="customer",
                actor_id=customer_id,
                new_value={"status": "open", "priority": priority, "assignee_id": assignee_id},
                created_at=now_iso,
            )
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            return self._row_to_ticket(row)

    def get_ticket(self, ticket_id: str) -> Ticket | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            return self._row_to_ticket(row) if row else None

    def list_tickets(
        self,
        *,
        customer_id: str,
        status: str | None = None,
        priority: str | None = None,
        integration: str | None = None,
        outcome: str | None = None,
        assignee_id: str | None = None,
        search: str | None = None,
        sort: str = "newest",
    ) -> list[Ticket]:
        clauses = ["customer_id = ?"]
        params: list[Any] = [customer_id]

        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if priority and priority != "all":
            clauses.append("priority = ?")
            params.append(priority)
        if integration and integration != "all":
            clauses.append("LOWER(integration) = LOWER(?)")
            params.append(integration)
        if outcome and outcome != "all":
            clauses.append("outcome = ?")
            params.append(outcome)
        if assignee_id and assignee_id != "all":
            if assignee_id == "unassigned":
                clauses.append("(assignee_id IS NULL OR assignee_id = '')")
            else:
                clauses.append("assignee_id = ?")
                params.append(assignee_id)
        if search and search.strip():
            needle = f"%{search.strip().lower()}%"
            clauses.append(
                "(LOWER(ticket_id) LIKE ? OR LOWER(subject) LIKE ? OR LOWER(description) LIKE ? "
                "OR LOWER(COALESCE(error_code, '')) LIKE ? OR LOWER(integration) LIKE ? "
                "OR LOWER(fix_attempted) LIKE ?)"
            )
            params.extend([needle] * 6)

        order_map = {
            "newest": "created_at DESC",
            "oldest": "created_at ASC",
            "priority": (
                "CASE priority WHEN 'critical' THEN 1 WHEN 'high' THEN 2 "
                "WHEN 'medium' THEN 3 ELSE 4 END ASC, created_at DESC"
            ),
            "sla": "COALESCE(sla_due_at, '9999-12-31') ASC",
        }
        order_sql = order_map.get(sort, "created_at DESC")
        sql = f"SELECT * FROM tickets WHERE {' AND '.join(clauses)} ORDER BY {order_sql}"

        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_ticket(r) for r in rows]

    def update_ticket(
        self,
        *,
        ticket_id: str,
        updates: dict[str, Any],
        actor_id: str = "support_agent",
        expected_version: int | None = None,
    ) -> Ticket | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            if not row:
                return None

            current_version = int(row["version"])
            if expected_version is not None and current_version != expected_version:
                raise TicketConflictError(
                    f"Ticket {ticket_id} was modified concurrently "
                    f"(expected version {expected_version}, found {current_version})."
                )

            now = _utc_now()
            now_iso = _iso_utc(now)
            set_clauses: list[str] = ["updated_at = ?", "version = version + 1"]
            params: list[Any] = [now_iso]
            old_audit: dict[str, Any] = {}
            new_audit: dict[str, Any] = {}
            event_types: list[str] = []

            if "status" in updates and updates["status"] is not None:
                old_status = row["status"]
                new_status = updates["status"]
                if new_status != old_status:
                    if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
                        raise InvalidTransitionError(
                            f"Invalid status transition from '{old_status}' to '{new_status}'."
                        )
                    old_audit["status"] = old_status
                    new_audit["status"] = new_status
                    set_clauses.append("status = ?")
                    params.append(new_status)
                    event_types.append("status_changed")
                    if new_status in {"resolved", "closed"} and not row["resolved_at"]:
                        set_clauses.append("resolved_at = ?")
                        params.append(now_iso)
                    elif new_status == "open":
                        set_clauses.append("resolved_at = NULL")
                    if new_status in {"in_progress", "pending", "resolved"} and not row["first_response_at"]:
                        set_clauses.append("first_response_at = ?")
                        params.append(now_iso)

            if "priority" in updates and updates["priority"] is not None:
                old_pri = row["priority"]
                new_pri = updates["priority"]
                if new_pri != old_pri:
                    old_audit["priority"] = old_pri
                    new_audit["priority"] = new_pri
                    set_clauses.append("priority = ?")
                    params.append(new_pri)
                    try:
                        created_dt = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                    except ValueError:
                        created_dt = now
                    new_due = compute_sla_due_at(created_dt, new_pri)
                    set_clauses.append("sla_due_at = ?")
                    params.append(new_due)
                    event_types.append("priority_changed")

            for field in ("assignee_id", "fix_attempted", "outcome", "ai_summary"):
                if field in updates:
                    new_val = updates[field]
                    old_val = row[field]
                    if new_val != old_val:
                        old_audit[field] = old_val
                        new_audit[field] = new_val
                        set_clauses.append(f"{field} = ?")
                        params.append(new_val)
                        event_types.append(
                            "assigned"
                            if field == "assignee_id"
                            else ("summary_updated" if field == "ai_summary" else f"{field}_updated")
                        )

            if not new_audit:
                return self._row_to_ticket(row)

            params.append(ticket_id)
            params.append(current_version)
            cur = conn.execute(
                f"UPDATE tickets SET {', '.join(set_clauses)} WHERE ticket_id = ? AND version = ?",
                params,
            )
            if cur.rowcount == 0:
                raise TicketConflictError(f"Concurrent update conflict on ticket {ticket_id}.")

            self._insert_event(
                conn,
                ticket_id=ticket_id,
                customer_id=row["customer_id"],
                event_type=event_types[0] if len(event_types) == 1 else "updated",
                actor_type="agent",
                actor_id=actor_id,
                old_value=old_audit,
                new_value=new_audit,
                created_at=now_iso,
            )
            updated = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
            return self._row_to_ticket(updated)

    def list_events(self, ticket_id: str) -> list[TicketEvent]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ticket_events WHERE ticket_id = ? ORDER BY created_at ASC",
                (ticket_id,),
            ).fetchall()
            return [self._row_to_event(r) for r in rows]
