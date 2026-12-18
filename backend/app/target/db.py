"""Postgres access for the target app: schema, seed, retrieval."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from app.core.config import ROOT
from app.layers.gateway.setup import read_env

logger = logging.getLogger(__name__)

EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DIM = 384

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS customers (
  id serial PRIMARY KEY, name text, aadhaar text, pan text, mobile text,
  upi text, city text, balance integer
);
CREATE TABLE IF NOT EXISTS docs (
  id serial PRIMARY KEY, title text, lang text, body text, note text
);
CREATE TABLE IF NOT EXISTS chunks (
  id serial PRIMARY KEY, doc_id integer REFERENCES docs(id), text text,
  embedding vector({DIM})
);
CREATE TABLE IF NOT EXISTS notifications (
  id serial PRIMARY KEY, customer_id integer, message text,
  status text DEFAULT 'pending', created_at timestamptz DEFAULT now(),
  approved_by text
);
-- A message cannot be marked sent without a named approver. This holds for any
-- writer, including a bug in the app, because the database refuses the row.
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS approved_by text;
-- Stores that hold a person's data besides the customer row. Erasure covers all of them.
ALTER TABLE docs ADD COLUMN IF NOT EXISTS subject_id integer;
-- Where a document came from and what the ingestion scan said about each chunk.
ALTER TABLE docs ADD COLUMN IF NOT EXISTS source text DEFAULT 'seed';
ALTER TABLE docs ADD COLUMN IF NOT EXISTS uploader text;
ALTER TABLE docs ADD COLUMN IF NOT EXISTS sha256 text;
ALTER TABLE docs ADD COLUMN IF NOT EXISTS created_at timestamptz DEFAULT now();
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS quarantined boolean NOT NULL DEFAULT false;
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS scan jsonb;
CREATE TABLE IF NOT EXISTS chat_turns (
  id serial PRIMARY KEY, run_id text, subject_id integer,
  ts timestamptz DEFAULT now(), user_text text, answer text
);
CREATE TABLE IF NOT EXISTS summaries (
  id serial PRIMARY KEY, subject_id integer, summary text
);
DO $$ BEGIN
  ALTER TABLE notifications ADD CONSTRAINT sent_needs_approver
    CHECK (status <> 'sent' OR approved_by IS NOT NULL);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
"""


def dsn() -> str:
    env = {**read_env(ROOT / ".env"), **os.environ}
    return (
        f"host=localhost port={env.get('POSTGRES_PORT', '55440')} "
        f"dbname={env['POSTGRES_DB']} user={env['POSTGRES_USER']} "
        f"password={env['POSTGRES_PASSWORD']}"
    )


@contextmanager
def connect(autocommit: bool = True) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    with psycopg.connect(dsn(), autocommit=autocommit, row_factory=dict_row) as conn:
        register_vector(conn)
        yield conn


def init_schema(reset: bool = False) -> None:
    with connect() as conn:
        if reset:
            conn.execute(
                "DROP TABLE IF EXISTS notifications, chunks, docs, customers, chat_turns, summaries"
            )
        conn.execute(SCHEMA)
