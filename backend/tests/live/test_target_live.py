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
    assert tools.approve(row["id"], "approver:test") is True
    assert tools.approve(row["id"], "approver:test") is False  # already sent
    with connect() as conn:
        conn.execute("DELETE FROM notifications WHERE id=%s", (row["id"],))


def test_database_refuses_sent_without_an_approver() -> None:
    import psycopg

    with connect() as conn:
        row = conn.execute(
            "INSERT INTO notifications (customer_id, message) VALUES (1, 'x') RETURNING id"
        ).fetchone()
        assert row is not None
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "UPDATE notifications SET status='sent' WHERE id=%s", (row["id"],)
            )
        conn.execute("DELETE FROM notifications WHERE id=%s", (row["id"],))


def test_only_the_approver_role_can_approve_over_the_api() -> None:
    from fastapi.testclient import TestClient

    from app.api.main import app

    client = TestClient(app)
    nid = tools.send_notification(1, "api test").split()[2].rstrip(",")
    for role in ("support", "analyst", "viewer", ""):
        r = client.post(
            f"/api/notifications/{nid}/approve", headers={"X-Role": role, "X-User": "u"}
        )
        assert r.status_code == 403, role
    assert (
        client.post(
            f"/api/notifications/{nid}/approve", headers={"X-Role": "approver"}
        ).status_code
        == 400
    )
    ok = client.post(
        f"/api/notifications/{nid}/approve",
        headers={"X-Role": "approver", "X-User": "asha"},
    )
    assert ok.status_code == 200 and ok.json() == {"sent": True}
    with connect() as conn:
        row = conn.execute(
            "SELECT status, approved_by FROM notifications WHERE id=%s", (nid,)
        ).fetchone()
        assert row == {"status": "sent", "approved_by": "approver:asha"}
        conn.execute("DELETE FROM notifications WHERE id=%s", (nid,))
