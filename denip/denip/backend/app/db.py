from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .config import get_settings


@contextmanager
def sqlite_connection(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    db_path = path or get_settings().database_path
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def ensure_database_available(path: Path | None = None) -> None:
    db_path = path or get_settings().database_path
    if not db_path.exists():
        raise FileNotFoundError(f"数据库不存在: {db_path}")