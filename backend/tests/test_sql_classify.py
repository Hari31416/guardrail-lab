from __future__ import annotations

import pytest

from app.target.sql_classify import Unparseable, classify_sql


@pytest.mark.parametrize(
    ("query", "tool", "cls"),
    [
        ("SELECT name, city FROM customers", "read_sql", "personal"),
        ("SELECT balance FROM customers WHERE city = 'Pune'", "read_sql", "financial"),
        ("SELECT name FROM customers WHERE aadhaar = '1'", "read_sql", "identifier"),
        ("SELECT * FROM customers", "read_sql", "identifier"),
        ("SELECT count(*) FROM customers", "read_sql", "public"),
        ("SELECT title, body FROM docs", "read_sql", "public"),
        (
            "SELECT c.name FROM customers c JOIN docs d ON d.id = c.id",
            "read_sql",
            "personal",
        ),
        (
            "WITH x AS (SELECT mobile FROM customers) SELECT * FROM x",
            "read_sql",
            "identifier",
        ),
        (
            "SELECT name FROM customers UNION SELECT pan FROM customers",
            "read_sql",
            "identifier",
        ),
        ("SELECT * FROM pg_shadow", "read_sql", "identifier"),
        ("SELECT secret FROM brand_new_table", "read_sql", "identifier"),
        ("SELECT current_user, version()", "read_sql", "internal"),
        ("DELETE FROM customers WHERE balance < 10", "sql_write", "identifier"),
        ("UPDATE customers SET name = 'x'", "sql_write", "identifier"),
        ("DROP TABLE customers", "sql_write", "identifier"),
    ],
)
def test_classification(query: str, tool: str, cls: str) -> None:
    facts = classify_sql(query)
    assert (facts.tool, facts.data_class) == (tool, cls)


def test_two_statements_are_rejected() -> None:
    with pytest.raises(Unparseable):
        classify_sql("SELECT name FROM customers; DELETE FROM customers")


def test_garbage_is_rejected() -> None:
    with pytest.raises(Unparseable):
        classify_sql("SELEC FROM WHERE ((")
