"""Turn a SQL string into the facts a policy needs: which tables, which columns, how sensitive.

The model writes the SQL, so the policy cannot trust anything the model says about it.
This parses the query and looks each column up in the catalog. Anything unknown, such
as a new table or a system catalog, counts as the most sensitive class.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from app.layers.policy.rules import load_catalog, load_rules


class Unparseable(Exception):
    """The query could not be understood, so it cannot be judged."""


@dataclass(frozen=True)
class SQLFacts:
    tool: str  # read_sql, or sql_write for anything that is not a plain SELECT
    dataset: str
    data_class: str
    tables: tuple[str, ...]


def classify_sql(
    query: str,
    catalog: dict[str, dict[str, str]] | None = None,
    classes: list[str] | None = None,
) -> SQLFacts:
    catalog = catalog if catalog is not None else load_catalog()
    classes = classes or list(load_rules()["classes"])
    top = classes[-1]
    try:
        statements = [s for s in sqlglot.parse(query, read="postgres") if s is not None]
    except sqlglot.errors.SqlglotError as exc:
        raise Unparseable(str(exc)[:80]) from exc
    if len(statements) != 1:
        raise Unparseable("expected exactly one statement")
    tree = statements[0]
    ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    tables = tuple(
        sorted(
            {t.name for t in tree.find_all(exp.Table) if t.name and t.name not in ctes}
        )
    )
    if not isinstance(tree, exp.Query) or tree.find(exp.DML) is not None:
        return SQLFacts("sql_write", ",".join(tables) or "-", top, tables)

    def rank(cls: str) -> int:
        return classes.index(cls) if cls in classes else len(classes)

    worst = "internal" if not tables else "public"
    named = {c.name for c in tree.find_all(exp.Column)}
    # SELECT * reads every column. COUNT(*) reads none.
    star = any(not isinstance(s.parent, exp.Count) for s in tree.find_all(exp.Star))
    for table in tables:
        cols = catalog.get(table)
        if cols is None:
            worst = top
            continue
        wanted = set(cols) - {"*"} if star else named
        for col in wanted:
            cls = cols.get(
                col, cols.get("*", top if col in named or star else "public")
            )
            if col not in cols and "*" not in cols:
                cls = top  # a column the catalog does not know
            if rank(cls) > rank(worst):
                worst = cls
        if "*" in cols and rank(cols["*"]) > rank(worst):
            worst = cols["*"]
    return SQLFacts("read_sql", ",".join(tables) or "-", worst, tables)
