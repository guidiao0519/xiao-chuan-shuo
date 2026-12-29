from __future__ import annotations

import os

import psycopg
from psycopg.rows import dict_row


def connect():
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("缺少 DATABASE_URL 环境变量")
    return psycopg.connect(
        database_url,
        connect_timeout=5,
        row_factory=dict_row,
    )
