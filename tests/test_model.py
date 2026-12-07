import numpy as np
import pandas as pd

from payguard.fraud_model import pick_threshold, recall_at_alert_rate, time_split


def test_time_split_is_out_of_time():
    df = pd.DataFrame({"txn_date": pd.date_range("2026-01-01", "2026-08-31", freq="D")})
    train, valid, test = time_split(df)
    assert train["txn_date"].max() < valid["txn_date"].min()
    assert valid["txn_date"].max() < test["txn_date"].min()
    assert test["txn_date"].dt.month.nunique() == 2


def test_recall_at_alert_rate():
    y = np.array([1, 0, 0, 0, 1, 0, 0, 0, 0, 0])
    score = np.array([.9, .8, .1, .1, .2, .1, .1, .1, .1, .1])
    amount = np.array([100, 5, 5, 5, 300, 5, 5, 5, 5, 5])
    recall, dollar_recall, precision = recall_at_alert_rate(y, score, amount, 0.2)
    assert recall == 0.5 and precision == 0.5 and dollar_recall == 0.25


def test_threshold_ignores_low_value_alerts():
    rng = np.random.default_rng(1)
    y = rng.random(5000) < 0.01
    score = np.where(y, rng.uniform(0.6, 1, 5000), rng.uniform(0, 0.7, 5000))
    amount = np.full(5000, 200.0)
    t, value = pick_threshold(y.astype(int), score, amount)
    assert 0.5 < t < 1 and value > 0
