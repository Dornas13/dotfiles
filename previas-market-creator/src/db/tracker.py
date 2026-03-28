"""Market deduplication, state tracking, and circuit breaker."""
from __future__ import annotations

import json
import logging
import unicodedata
import re
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import libsql_experimental as libsql

logger = logging.getLogger(__name__)

LOCK_TTL_MINUTES = 15


def normalize_pergunta(text: str) -> str:
    """Lowercase, strip accents and punctuation for comparison."""
    text = text.lower().strip()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_duplicate(conn: libsql.Connection, proposal_json: dict) -> bool:
    """Check whether this proposal is too similar to an already-submitted one.

    4-layer strategy:
    1. Polymarket ID exact match
    2. Normalized question exact match
    3. Fuzzy question match (SequenceMatcher >= 0.80)
    4. Same category AND date within ±7 days AND fuzzy >= 0.65
    """
    pergunta = proposal_json.get("pergunta", "")
    categoria = proposal_json.get("categoria", "")
    polymarket_id = (proposal_json.get("polymarket_data") or {}).get("polymarket_id")
    data_verificacao = proposal_json.get("data_verificacao", "")

    normalized = normalize_pergunta(pergunta)

    # Layer 1: Polymarket ID
    if polymarket_id:
        row = conn.execute(
            "SELECT 1 FROM proposals WHERE polymarket_id = ? AND status != 'skipped' LIMIT 1",
            (polymarket_id,),
        ).fetchone()
        if row:
            logger.info(f"Duplicate: Polymarket ID match {polymarket_id}")
            return True

    # Layer 2: Exact normalized question
    row = conn.execute(
        "SELECT 1 FROM proposals WHERE pergunta_normalized = ? AND status != 'skipped' LIMIT 1",
        (normalized,),
    ).fetchone()
    if row:
        logger.info(f"Duplicate: exact question match for '{pergunta[:60]}'")
        return True

    # Layers 3 & 4: fetch recent submitted proposals (last 90 days)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    rows = conn.execute(
        "SELECT pergunta_normalized, categoria, data_verificacao FROM proposals "
        "WHERE created_at > ? AND status != 'skipped'",
        (cutoff,),
    ).fetchall()

    for row_norm, row_cat, row_date in rows:
        ratio = SequenceMatcher(None, normalized, row_norm).ratio()

        # Layer 3: high fuzzy match alone
        if ratio >= 0.80:
            logger.info(f"Duplicate: fuzzy match {ratio:.2f} for '{pergunta[:60]}'")
            return True

        # Layer 4: moderate fuzzy + same category + date proximity
        if ratio >= 0.65 and row_cat == categoria:
            try:
                d1 = datetime.fromisoformat(data_verificacao)
                d2 = datetime.fromisoformat(row_date)
                if abs((d1 - d2).days) <= 7:
                    logger.info(
                        f"Duplicate: fuzzy+category+date match {ratio:.2f} for '{pergunta[:60]}'"
                    )
                    return True
            except ValueError:
                pass

    return False


def claim_next_pending(conn: libsql.Connection) -> dict | None:
    """Atomically claim the next pending proposal for submission.

    Returns the proposal dict or None if no proposals are pending.
    Also releases stale in_progress locks (TTL exceeded).
    """
    now = datetime.now(timezone.utc).isoformat()
    ttl_cutoff = (
        datetime.now(timezone.utc) - timedelta(minutes=LOCK_TTL_MINUTES)
    ).isoformat()

    # Release stale locks
    conn.execute(
        "UPDATE proposals SET status = 'pending', locked_at = NULL "
        "WHERE status = 'in_progress' AND locked_at < ?",
        (ttl_cutoff,),
    )

    # Atomic claim
    row = conn.execute(
        "UPDATE proposals SET status = 'in_progress', locked_at = ? "
        "WHERE id = (SELECT id FROM proposals WHERE status = 'pending' "
        "            ORDER BY created_at ASC LIMIT 1) "
        "RETURNING id, proposal_json",
        (now,),
    ).fetchone()

    if not row:
        return None

    proposal_id, proposal_json_str = row
    return {"id": proposal_id, **json.loads(proposal_json_str)}


def record_submission(
    conn: libsql.Connection,
    proposal_id: str,
    status: str,
    failure_reason: str | None = None,
) -> None:
    """Update proposal status after submission attempt."""
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE proposals SET status = ?, submitted_at = ?, failure_reason = ? WHERE id = ?",
        (status, now if status == "submitted" else None, failure_reason, proposal_id),
    )


def record_circuit_event(conn: libsql.Connection, event_type: str) -> None:
    """Record a submission event for circuit breaker tracking."""
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO circuit_events (event_type, occurred_at) VALUES (?, ?)",
        (event_type, now),
    )


def check_circuit_breaker(conn: libsql.Connection) -> bool:
    """Return True if circuit breaker should trip (abort submissions).

    Trips when the 3 most recent submission events are ALL dom_errors.
    A 'success' event in between resets the sequence.
    """
    rows = conn.execute(
        "SELECT event_type FROM circuit_events ORDER BY occurred_at DESC LIMIT 3"
    ).fetchall()
    return len(rows) == 3 and all(r[0] == "dom_error" for r in rows)


def save_proposals(conn: libsql.Connection, proposals: list[dict]) -> int:
    """Persist a list of new proposals with status='pending'. Returns count saved."""
    import uuid

    saved = 0
    now = datetime.now(timezone.utc).isoformat()
    for p in proposals:
        if is_duplicate(conn, p):
            continue
        proposal_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO proposals "
            "(id, pergunta, pergunta_normalized, categoria, source, polymarket_id, "
            " data_verificacao, proposal_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                proposal_id,
                p["pergunta"],
                normalize_pergunta(p["pergunta"]),
                p["categoria"],
                p.get("source_label", "unknown"),
                (p.get("polymarket_data") or {}).get("polymarket_id"),
                p.get("data_verificacao", ""),
                json.dumps(p, ensure_ascii=False),
                now,
            ),
        )
        saved += 1
    return saved


def get_pending_count(conn: libsql.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM proposals WHERE status = 'pending'").fetchone()
    return row[0] if row else 0


def log_run(
    conn: libsql.Connection,
    run_type: str,
    generated: int = 0,
    submitted: int = 0,
    failed: int = 0,
    started_at: str = "",
    error: str | None = None,
) -> None:
    finished_at = datetime.now(timezone.utc).isoformat()
    run_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO run_log "
        "(run_type, run_date, proposals_generated, proposals_submitted, proposals_failed, "
        " started_at, finished_at, error) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (run_type, run_date, generated, submitted, failed, started_at, finished_at, error),
    )
