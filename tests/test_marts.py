"""Integration tests against the built warehouse (skipped when Postgres is unavailable)."""

import pandas as pd
import pytest

from tests.conftest import requires_db

pytestmark = requires_db


@pytest.fixture(scope="module")
def eng():
    from payguard.db import engine
    return engine()


def test_fraud_loss_bps_recomputes(eng):
    df = pd.read_sql("""
        select sum(fraud_loss_amount) loss, sum(approved_amount) appr,
               (select 10000 * sum(fraud_loss_amount) / sum(approved_amount)
                  from marts.mart_fraud_daily where is_label_mature) as mart_bps
        from marts.fct_transactions where is_label_mature""", eng)
    assert float(df["mart_bps"][0]) == pytest.approx(1e4 * float(df["loss"][0]) / float(df["appr"][0]), rel=1e-6)


def test_in_transit_not_exception(eng):
    df = pd.read_sql("""select count(*) n from marts.fct_settlement_recon
                        where recon_status = 'in_transit' and is_exception""", eng)
    assert df["n"][0] == 0


def test_planted_breaks_found(eng):
    sql = "select distinct exception_type from marts.mart_settlement_exceptions"
    found = set(pd.read_sql(sql, eng)["exception_type"])
    assert {"duplicate_settlement", "amount_mismatch", "missing_in_processor", "missing_in_ledger"} <= found


def test_every_exception_has_action(eng):
    df = pd.read_sql("select count(*) n from marts.mart_settlement_exceptions where next_action is null", eng)
    assert df["n"][0] == 0
