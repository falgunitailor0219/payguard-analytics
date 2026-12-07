import pandas as pd
import pytest

from payguard.generate import Config, _card_velocity_1h, generate


@pytest.fixture(scope="module")
def tables():
    return generate(Config(n_transactions=15_000, seed=7))


def test_row_counts_and_keys(tables):
    t = tables["transactions"]
    assert len(t) == 15_000
    assert t["txn_id"].is_unique
    assert set(t["card_id"]) <= set(tables["cards"]["card_id"])
    assert set(t["merchant_id"]) <= set(tables["merchants"]["merchant_id"])


def test_deterministic_for_same_seed():
    a = generate(Config(n_transactions=3_000, seed=11))["transactions"]
    b = generate(Config(n_transactions=3_000, seed=11))["transactions"]
    pd.testing.assert_frame_equal(a, b)


def test_fraud_rate_is_realistic(tables):
    truth = tables["_ground_truth"]
    rate = truth["fraud_type"].notna().mean()
    assert 0.002 < rate < 0.02
    assert set(truth["fraud_type"].dropna()) == {"card_testing", "account_takeover", "counterfeit_cp", "lost_stolen"}


def test_experiment_assignment_is_by_card(tables):
    t = tables["transactions"]
    exp = t[t["rule_variant"] != "pre_experiment"]
    arms_per_card = exp.groupby("card_id")["rule_variant"].nunique()
    assert (arms_per_card == 1).all(), "a card must never appear in both arms"
    assert (t.loc[t["txn_ts"] < Config.experiment_start, "rule_variant"] == "pre_experiment").all()


def test_settlement_breaks_are_planted(tables):
    s = tables["processor_settlements"]
    approved = tables["transactions"].query("auth_status == 'approved'")
    assert s["txn_id"].duplicated().any(), "expected duplicate settlements"
    assert len(set(approved["txn_id"]) - set(s["txn_id"])) > 0, "expected missing settlements"
    assert len(tables["ledger_entries"]) < len(approved), "expected missing ledger postings"


def test_chargebacks_only_on_approved(tables):
    t = tables["transactions"].set_index("txn_id")
    assert (t.loc[tables["chargebacks"]["txn_id"], "auth_status"] == "approved").all()


def test_card_velocity_window():
    df = pd.DataFrame({
        "card_id": ["a", "a", "a", "b", "a"],
        "txn_ts": pd.to_datetime(["2026-01-01 10:00", "2026-01-01 10:30", "2026-01-01 10:59",
                                  "2026-01-01 10:10", "2026-01-01 12:00"]),
    })
    assert list(_card_velocity_1h(df)) == [1, 2, 3, 1, 1]
