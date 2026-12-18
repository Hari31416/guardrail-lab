CREATE EXTENSION IF NOT EXISTS vector;

-- LiteLLM keeps keys, budgets and spend logs in its own database.
SELECT 'CREATE DATABASE litellm' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'litellm')\gexec
