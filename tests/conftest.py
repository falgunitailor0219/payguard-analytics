import os

import pytest


def _db_available() -> bool:
    try:
        from payguard.db import connect
        with connect() as conn, conn.cursor() as cur:
            cur.execute("select 1 from information_schema.tables where table_schema = 'marts' limit 1")
            return cur.fetchone() is not None
    except Exception:
        return False


requires_db = pytest.mark.skipif(
    os.getenv("PAYGUARD_SKIP_DB") == "1" or not _db_available(),
    reason="Postgres with built marts not available (run `make all`)",
)
