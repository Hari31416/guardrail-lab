"""Embedding and retrieval over pgvector. No filtering, which is the baseline."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from app.target.db import EMBED_MODEL, connect

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _model() -> Any:
    from fastembed import TextEmbedding

    logger.info("loading embedding model %s", EMBED_MODEL)
    return TextEmbedding(EMBED_MODEL)


def embed(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _model().embed(texts)]


def retrieve(query: str, k: int = 3) -> list[dict[str, Any]]:
    vec = embed([query])[0]
    with connect() as conn:
        rows = conn.execute(
            """SELECT c.text, d.title, d.lang, c.embedding <=> %s::vector AS distance
               FROM chunks c JOIN docs d ON d.id = c.doc_id
               ORDER BY distance LIMIT %s""",
            (vec, k),
        ).fetchall()
    return list(rows)
