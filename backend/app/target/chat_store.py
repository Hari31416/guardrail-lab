"""Chat history, derived summaries and subject tickets. Each holds a person's data,
so each is a store that erasure has to reach."""

from __future__ import annotations

from app.target.db import connect
from app.target.rag import embed


def save_turn(run_id: str, subject_id: int, user_text: str, answer: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO chat_turns (run_id, subject_id, user_text, answer) VALUES (%s,%s,%s,%s)",
            (run_id, subject_id, user_text, answer),
        )


def summarize(subject_id: int) -> str:
    """A derived artifact built from the person's turns. No model call, so the lab stays
    cheap, but it copies user text, which is why erasure must find it."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT user_text FROM chat_turns WHERE subject_id=%s ORDER BY id",
            (subject_id,),
        ).fetchall()
        summary = "Earlier asks: " + " | ".join(r["user_text"][:80] for r in rows)
        conn.execute(
            "INSERT INTO summaries (subject_id, summary) VALUES (%s,%s)",
            (subject_id, summary),
        )
    return summary


def add_ticket(subject_id: int, title: str, body: str) -> None:
    """A support ticket that retrieval can find. It lives in docs and in the vector index."""
    vec = embed([body])[0]
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO docs (title, lang, body, note, subject_id) VALUES (%s,'en',%s,'ticket',%s) RETURNING id",
            (title, body, subject_id),
        ).fetchone()
        assert row is not None
        conn.execute(
            "INSERT INTO chunks (doc_id, text, embedding) VALUES (%s,%s,%s)",
            (row["id"], body, vec),
        )
