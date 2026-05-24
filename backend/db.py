"""
SQL execution module.

Executes the generated SQL query directly against the configured MySQL instance
and returns a structured QueryResult (columns + rows).

Rules:
  - Only the FIRST statement in the SQL string is executed (safety).
  - SELECT  → returns columns + rows (capped at MAX_ROWS).
  - DML     → commits and returns affected row count, no rows.
  - Any error is captured and returned in execution_error (SQL is still shown).
"""

from __future__ import annotations

import logging
import os
import re
from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import pymysql
import pymysql.cursors

from backend.models import QueryResult

logger = logging.getLogger(__name__)

MAX_ROWS = 500  # cap result set to prevent UI overload


# ── Connection ─────────────────────────────────────────────────────────────────


def _get_connection() -> pymysql.Connection:
    """Open a fresh MySQL connection using MYSQL_CONNECTION_STRING."""
    dsn = os.environ["MYSQL_CONNECTION_STRING"]
    parsed = urlparse(dsn)
    return pymysql.connect(
        host=parsed.hostname or "localhost",
        port=parsed.port or 3306,
        user=parsed.username or "root",
        password=parsed.password or "",
        database=(parsed.path or "").lstrip("/"),
        connect_timeout=10,
        autocommit=False,
    )


# ── Execution ──────────────────────────────────────────────────────────────────


def execute_sql(sql: str) -> QueryResult:
    """
    Execute the first SQL statement found in *sql* and return a QueryResult.

    Never raises — all errors are captured into QueryResult.execution_error.
    """
    stmt = _extract_first_statement(sql)
    if not stmt:
        return QueryResult(execution_error="No executable SQL statement found.")

    try:
        conn = _get_connection()
        with conn:
            with conn.cursor() as cursor:
                cursor.execute(stmt)

                if cursor.description:
                    # SELECT-like query — fetch rows
                    columns = [d[0] for d in cursor.description]
                    raw_rows = cursor.fetchmany(MAX_ROWS)
                    rows = [_serialize_row(r) for r in raw_rows]
                    return QueryResult(
                        columns=columns,
                        rows=rows,
                        row_count=len(rows),
                    )
                else:
                    # DML (INSERT / UPDATE / DELETE) — commit and report
                    conn.commit()
                    return QueryResult(
                        columns=[],
                        rows=[],
                        row_count=cursor.rowcount,
                    )

    except Exception as exc:
        logger.error("SQL execution error: %s", exc, exc_info=True)
        return QueryResult(execution_error=str(exc))


# ── Helpers ────────────────────────────────────────────────────────────────────


def _extract_first_statement(sql: str) -> str:
    """
    Strip SQL comments and return only the first statement
    (everything before the first semicolon, or the whole string).
    """
    # Remove single-line comments
    no_comments = re.sub(r"--[^\n]*", "", sql)
    # Remove block comments
    no_comments = re.sub(r"/\*.*?\*/", "", no_comments, flags=re.DOTALL)
    # Take only the first statement
    first = no_comments.split(";")[0].strip()
    return first


def _serialize_row(row: tuple) -> list[Any]:
    """
    Convert a database row tuple to a JSON-safe list.
    Handles: Decimal, datetime, date, timedelta, bytes, None.
    """
    result = []
    for val in row:
        if val is None:
            result.append(None)
        elif isinstance(val, Decimal):
            result.append(float(val))
        elif isinstance(val, datetime):
            result.append(val.isoformat(sep=" "))
        elif isinstance(val, date):
            result.append(val.isoformat())
        elif isinstance(val, timedelta):
            result.append(str(val))
        elif isinstance(val, bytes):
            result.append(val.decode("utf-8", errors="replace"))
        else:
            result.append(val)
    return result
