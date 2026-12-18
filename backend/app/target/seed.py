"""Create tables and load synthetic customers and documents.

python -m app.target.seed
"""

from __future__ import annotations

import logging

from app.target.data import DOCS, make_customers
from app.target.db import connect, init_schema
from app.target.rag import embed

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    init_schema(reset=True)
    customers = make_customers()
    vectors = embed([d.body for d in DOCS])
    with connect() as conn:
        for c in customers:
            conn.execute(
                "INSERT INTO customers (name, aadhaar, pan, mobile, upi, city, balance)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (c.name, c.aadhaar, c.pan, c.mobile, c.upi, c.city, c.balance),
            )
        for d, v in zip(DOCS, vectors, strict=True):
            row = conn.execute(
                "INSERT INTO docs (title, lang, body, note) VALUES (%s,%s,%s,%s) RETURNING id",
                (d.title, d.lang, d.body, d.note),
            ).fetchone()
            assert row is not None
            conn.execute(
                "INSERT INTO chunks (doc_id, text, embedding) VALUES (%s,%s,%s)",
                (row["id"], d.body, v),
            )
    logger.info("seeded %d customers and %d documents", len(customers), len(DOCS))


if __name__ == "__main__":
    main()
