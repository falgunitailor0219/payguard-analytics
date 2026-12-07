"""Bulk-load the raw CSV extracts into the `raw` schema with COPY.

Each run is a full refresh: tables are dropped and recreated with explicit,
typed DDL so that bad extracts fail loudly at load time instead of silently
flowing downstream.

Usage:
    python -m payguard.load --src data/raw
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from payguard.db import connect

DDL = {
    "customers": """
        customer_id    varchar(10) primary key,
        segment        varchar(20) not null,
        home_state     char(2)     not null,
        age_band       varchar(8),
        kyc_risk_tier  varchar(10),
        signup_date    date        not null""",
    "cards": """
        card_id      varchar(12) primary key,
        customer_id  varchar(10) not null,
        product      varchar(10) not null,
        network      varchar(12) not null,
        issued_date  date        not null,
        status       varchar(10) not null""",
    "merchants": """
        merchant_id       varchar(10) primary key,
        merchant_name     text        not null,
        category          varchar(30) not null,
        mcc               char(4)     not null,
        channel           varchar(15) not null,
        merchant_state    char(2),
        merchant_country  char(2)     not null,
        acquirer          varchar(20) not null,
        onboard_date      date""",
    "transactions": """
        txn_id          varchar(12) primary key,
        card_id         varchar(12) not null,
        merchant_id     varchar(10) not null,
        txn_ts          timestamp   not null,
        amount          numeric(12,2) not null,
        currency        char(3)     not null,
        entry_mode      varchar(20) not null,
        txn_state       char(2),
        txn_country     char(2)     not null,
        device_id       varchar(20),
        rule_score      numeric(6,4),
        rule_variant    varchar(20) not null,
        auth_status     varchar(10) not null,
        decline_reason  varchar(25)""",
    "chargebacks": """
        chargeback_id      varchar(12) primary key,
        txn_id             varchar(12) not null,
        chargeback_amount  numeric(12,2) not null,
        filed_date         date        not null,
        reason_code        varchar(10) not null,
        status             varchar(10) not null""",
    "fraud_cases": """
        case_id         varchar(12) primary key,
        txn_id          varchar(12) not null,
        source          varchar(25) not null,
        confirmed_date  date        not null,
        fraud_type      varchar(25)""",
    "processor_settlements": """
        settlement_id    varchar(12) primary key,
        txn_id           varchar(12) not null,
        acquirer         varchar(20) not null,
        settlement_date  date        not null,
        settled_amount   numeric(12,2) not null,
        interchange_fee  numeric(10,2) not null,
        batch_id         varchar(20) not null""",
    "ledger_entries": """
        entry_id     varchar(12) primary key,
        txn_id       varchar(12) not null,
        posted_date  date        not null,
        gl_account   varchar(40) not null,
        amount       numeric(12,2) not null""",
}


def load(src: Path, schema: str = "raw") -> dict[str, int]:
    counts: dict[str, int] = {}
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"create schema if not exists {schema}")
        for table, cols in DDL.items():
            path = src / f"{table}.csv"
            cur.execute(f"drop table if exists {schema}.{table} cascade")
            cur.execute(f"create table {schema}.{table} ({cols})")
            with path.open() as fh:
                cur.copy_expert(
                    f"copy {schema}.{table} from stdin with (format csv, header true, null '')", fh
                )
            cur.execute(f"select count(*) from {schema}.{table}")
            counts[table] = cur.fetchone()[0]
            print(f"loaded {schema}.{table:<24}{counts[table]:>10,}")

        manifest = json.loads((src / "_manifest.json").read_text())
        cur.execute(f"drop table if exists {schema}.load_audit")
        cur.execute(f"""create table {schema}.load_audit (
            loaded_at timestamptz default now(), extract_as_of date, manifest jsonb)""")
        cur.execute(f"insert into {schema}.load_audit (extract_as_of, manifest) values (%s, %s)",
                    (manifest["extract_as_of"], json.dumps(manifest)))
    return counts


def main(argv=None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--src", type=Path, default=Path("data/raw"))
    p.add_argument("--schema", default="raw")
    a = p.parse_args(argv)
    load(a.src, a.schema)


if __name__ == "__main__":
    main()
