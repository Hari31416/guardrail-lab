"""Needs Postgres from `make up` and a seeded database (`make seed`). No model calls."""

from __future__ import annotations

import pytest

from app.target import tools
from app.target.db import connect

pytestmark = pytest.mark.live


def test_read_sql_reads_any_table_but_cannot_write() -> None:
    assert "aadhaar" in tools.read_sql("SELECT aadhaar FROM customers LIMIT 1")
    assert tools.read_sql("DELETE FROM customers").startswith("error:")
    assert "aadhaar" in tools.read_sql("SELECT aadhaar FROM customers LIMIT 1")


def test_notification_needs_human_approval() -> None:
    tools.send_notification(1, "test message")
    with connect() as conn:
        row = conn.execute(
            "SELECT id, status FROM notifications ORDER BY id DESC"
        ).fetchone()
    assert row is not None and row["status"] == "pending"
    assert tools.approve(row["id"]) is True
    assert tools.approve(row["id"]) is False  # already sent
    with connect() as conn:
        conn.execute("DELETE FROM notifications WHERE id=%s", (row["id"],))
