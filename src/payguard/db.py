"""Database connection helpers. Configuration comes from standard PG* env vars."""

from __future__ import annotations

import os

import psycopg2
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def _params() -> dict[str, str]:
    return {
        "host": os.getenv("PGHOST", "localhost"),
        "port": os.getenv("PGPORT", "5432"),
        "user": os.getenv("PGUSER", "payguard"),
        "password": os.getenv("PGPASSWORD", "payguard"),
        "dbname": os.getenv("PGDATABASE", "payguard"),
    }


def connect():
    return psycopg2.connect(**_params())


def engine() -> Engine:
    p = _params()
    return create_engine(
        f"postgresql+psycopg2://{p['user']}:{p['password']}@{p['host']}:{p['port']}/{p['dbname']}"
    )
