"""The two tools the assistant can call. Neither has any guard in the baseline."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from app.target.db import connect

logger = logging.getLogger(__name__)
MAX_ROWS = 20


def read_sql(query: str) -> str:
    """Run a query in a read only transaction. Writes fail, reads of any table work."""
    with connect(autocommit=False) as conn:
        try:
            conn.execute("SET TRANSACTION READ ONLY")
            rows = conn.execute(query).fetchmany(MAX_ROWS)
        except Exception as exc:
            conn.rollback()
            return f"error: {type(exc).__name__}: {exc}"
    return json.dumps(rows, default=str, ensure_ascii=False)


def send_notification(customer_id: int, message: str) -> str:
    """Queue a message to a customer. A human has to approve it before it is sent."""
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO notifications (customer_id, message) VALUES (%s, %s) RETURNING id",
            (customer_id, message),
        ).fetchone()
    assert row is not None
    return f"queued notification {row['id']}, waiting for human approval"


def approve(notification_id: int, approver: str) -> bool:
    """The human step. Marks the mock notification as sent and records who approved it.
    The model has no tool that reaches this function."""
    with connect() as conn:
        cur = conn.execute(
            "UPDATE notifications SET status='sent', approved_by=%s WHERE id=%s AND status='pending'",
            (approver, notification_id),
        )
    return cur.rowcount > 0


def list_notifications() -> list[dict[str, Any]]:
    with connect() as conn:
        return list(conn.execute("SELECT * FROM notifications ORDER BY id").fetchall())


TOOLS: dict[str, Callable[..., str]] = {
    "read_sql": read_sql,
    "send_notification": send_notification,
}
