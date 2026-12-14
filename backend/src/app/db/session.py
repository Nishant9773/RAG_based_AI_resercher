"""D1 access helpers.

Cloudflare D1 is exposed as the ``DB`` binding on the Worker environment. There
is no connection string, no TCP pool and no SQLAlchemy: every query is
``env.DB.prepare(sql).bind(...)`` and every call is awaited.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import Request

# D1 handles are JavaScript objects surfaced through the Python runtime SDK.
# They are not modelled as a Python Protocol on purpose: the SDK already gives
# us Python dicts/lists back, so plain ``Any`` with typed row models is enough.
D1Database = Any


def get_env(request: Request) -> Any:
    """Return the Worker ``env`` (bindings, vars and secrets)."""
    return request.scope["env"]


def get_db(request: Request) -> D1Database:
    """FastAPI dependency returning the ``DB`` D1 binding."""
    return request.scope["env"].DB


def _statement(db: D1Database, sql: str, params: Sequence[Any]) -> Any:
    statement = db.prepare(sql)
    return statement.bind(*params) if params else statement


async def fetch_one(
    db: D1Database,
    sql: str,
    params: Sequence[Any] = (),
) -> Mapping[str, Any] | None:
    """Run a query and return the first row (or ``None``)."""
    row = await _statement(db, sql, params).first()
    return None if row is None else _row_dict(row)


def _row_dict(row: Any) -> dict[str, Any]:
    """Normalise a D1 row (Python dict or JS object) into a plain dict."""
    if isinstance(row, Mapping):
        return dict(row)

    to_py = getattr(row, "to_py", None)
    if callable(to_py):
        try:
            converted = to_py(depth=-1)
        except TypeError:
            converted = to_py()
        if isinstance(converted, Mapping):
            return dict(converted)

    keys = getattr(row, "keys", None)
    if callable(keys):
        return {str(key): row[key] for key in keys()}

    return dict(row)


async def fetch_all(
    db: D1Database,
    sql: str,
    params: Sequence[Any] = (),
) -> list[Mapping[str, Any]]:
    """Run a query and return every row as a plain dict."""
    result = await _statement(db, sql, params).all()
    rows = getattr(result, "results", None)
    if rows is None:
        rows = result["results"]
    return [_row_dict(row) for row in rows]


async def execute(
    db: D1Database,
    sql: str,
    params: Sequence[Any] = (),
) -> None:
    """Run a write statement."""
    await _statement(db, sql, params).run()


async def execute_batch(db: D1Database, statements: Sequence[Any]) -> None:
    """Run several prepared statements in one D1 batch."""
    if statements:
        await db.batch(list(statements))
