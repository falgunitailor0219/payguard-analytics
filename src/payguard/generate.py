"""Synthetic card-payments data generator.

Produces the raw extracts a card issuer's analytics team would receive:

* customers, cards, merchants             (reference data)
* transactions                            (authorization log, incl. rule decisions)
* chargebacks, fraud_cases                (delayed fraud / dispute labels)
* processor_settlements, ledger_entries   (two sides of the daily settlement recon)

Fraud patterns (card testing, account takeover, counterfeit card-present) and
settlement breaks (missing, late, duplicate, amount mismatch) are planted on
purpose so the downstream models, tests and dashboards have something real to
find. A champion/challenger fraud-rule experiment starts mid-period.

Usage:
    python -m payguard.generate --n-transactions 200000 --out data/raw
"""

from __future__ import annotations

import argparse
import json
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

US_STATES = [
    "CA", "TX", "FL", "NY", "PA", "IL", "OH", "GA", "NC", "MI",
    "NJ", "VA", "WA", "AZ", "MA", "TN", "IN", "MO", "MD", "WI",
    "CO", "MN", "SC", "AL", "LA", "KY", "OR", "OK", "CT", "UT",
]
FOREIGN_COUNTRIES = ["MX", "GB", "NG", "RO", "BR", "CN", "PH", "VN", "UA", "ID"]

# category, mcc, share of spend count, log-mean amount, log-sd amount, ecommerce share, high-risk flag
CATEGORIES = [
    ("grocery",        "5411", 0.20, 3.6, 0.7, 0.05, 0),
    ("restaurants",    "5812", 0.16, 3.2, 0.6, 0.10, 0),
    ("fuel",           "5541", 0.10, 3.7, 0.4, 0.00, 0),
    ("general_retail", "5311", 0.10, 3.9, 0.8, 0.35, 0),
    ("pharmacy",       "5912", 0.06, 3.3, 0.7, 0.10, 0),
    ("rideshare",      "4121", 0.06, 3.0, 0.5, 1.00, 0),
    ("subscriptions",  "5968", 0.07, 2.7, 0.5, 1.00, 0),
    ("utilities",      "4900", 0.05, 4.6, 0.5, 0.90, 0),
    ("electronics",    "5732", 0.05, 5.2, 0.9, 0.55, 1),
    ("digital_goods",  "5818", 0.06, 2.5, 0.9, 1.00, 1),
    ("airlines",       "4511", 0.03, 5.8, 0.6, 0.85, 0),
    ("jewelry",        "5944", 0.02, 5.6, 1.0, 0.30, 1),
    ("gift_cards",     "5947", 0.04, 4.2, 0.6, 0.60, 1),
]
CAT_DF = pd.DataFrame(
    CATEGORIES,
    columns=["category", "mcc", "share", "log_mu", "log_sd", "ecom_share", "high_risk"],
)

FRAUD_CB_REASON = {"Visa": "10.4", "Mastercard": "4837"}
NON_FRAUD_CB_REASONS = ["13.1", "13.3", "12.6.1"]


@dataclass
class Config:
    n_transactions: int = 200_000
    start_date: str = "2026-01-01"
    end_date: str = "2026-09-30"
    experiment_start: str = "2026-06-01"
    fraud_event_rate: float = 0.0012   # fraud *events* per legit txn (each event = several txns)
    seed: int = 42


# ---------------------------------------------------------------------------
# reference data
# ---------------------------------------------------------------------------

def make_customers(rng: np.random.Generator, n: int, cfg: Config) -> pd.DataFrame:
    start = pd.Timestamp("2019-01-01")
    span = (pd.Timestamp(cfg.end_date) - pd.Timedelta(days=60) - start).days
    # more recent signups are more common (growing portfolio)
    signup_offsets = (rng.beta(2.2, 1.0, n) * span).astype(int)
    return pd.DataFrame({
        "customer_id": [f"C{i:07d}" for i in range(1, n + 1)],
        "segment": rng.choice(["mass_market", "affluent", "student", "small_business"], n,
                              p=[0.62, 0.15, 0.13, 0.10]),
        "home_state": rng.choice(US_STATES, n),
        "age_band": rng.choice(["18-24", "25-34", "35-44", "45-54", "55-64", "65+"], n,
                               p=[0.12, 0.24, 0.21, 0.17, 0.14, 0.12]),
        "kyc_risk_tier": rng.choice(["low", "medium", "high"], n, p=[0.80, 0.17, 0.03]),
        "signup_date": (start + pd.to_timedelta(signup_offsets, unit="D")).date,
    })


def make_cards(rng: np.random.Generator, customers: pd.DataFrame) -> pd.DataFrame:
    n_cust = len(customers)
    per_customer = rng.choice([1, 2, 3], n_cust, p=[0.72, 0.23, 0.05])
    owner_idx = np.repeat(np.arange(n_cust), per_customer)
    n = len(owner_idx)
    signup = pd.to_datetime(customers["signup_date"].to_numpy()[owner_idx])
    issued = signup + pd.to_timedelta(rng.integers(0, 120, n), unit="D")
    return pd.DataFrame({
        "card_id": [f"K{i:08d}" for i in range(1, n + 1)],
        "customer_id": customers["customer_id"].to_numpy()[owner_idx],
        "product": rng.choice(["debit", "credit", "prepaid"], n, p=[0.55, 0.40, 0.05]),
        "network": rng.choice(["Visa", "Mastercard"], n, p=[0.6, 0.4]),
        "issued_date": issued.date,
        "status": rng.choice(["active", "active", "active", "closed"], n),
    })


def make_merchants(rng: np.random.Generator, n: int) -> pd.DataFrame:
    cat_idx = rng.choice(len(CAT_DF), n, p=(CAT_DF["share"] / CAT_DF["share"].sum()).to_numpy())
    cats = CAT_DF.iloc[cat_idx].reset_index(drop=True)
    is_ecom = rng.random(n) < cats["ecom_share"].to_numpy()
    country = np.where(
        is_ecom & (rng.random(n) < 0.08), rng.choice(FOREIGN_COUNTRIES, n), "US"
    )
    onboard = pd.Timestamp("2015-01-01") + pd.to_timedelta(rng.integers(0, 4000, n), unit="D")
    return pd.DataFrame({
        "merchant_id": [f"M{i:06d}" for i in range(1, n + 1)],
        "merchant_name": [f"{c.replace('_', ' ').title()} Merchant {i:04d}"
                          for i, c in enumerate(cats["category"], start=1)],
        "category": cats["category"],
        "mcc": cats["mcc"],
        "channel": np.where(is_ecom, "ecommerce", "card_present"),
        "merchant_state": rng.choice(US_STATES, n),
        "merchant_country": country,
        "acquirer": rng.choice(["FirstSettle", "Paynetics", "CardBridge"], n, p=[0.5, 0.3, 0.2]),
        "onboard_date": onboard.date,
        # popularity is not exported; used for sampling only
        "_popularity": rng.pareto(1.6, n) + 1.0,
    })


# ---------------------------------------------------------------------------
# transactions
# ---------------------------------------------------------------------------

HOUR_PROFILE = np.array([1, 0.6, 0.4, 0.3, 0.3, 0.5, 1.2, 2.5, 4, 5, 5.5, 6.5,
                         7.5, 6.5, 5.5, 5.5, 6, 7, 7.5, 7, 6, 4.5, 3, 1.8])
HOUR_PROFILE = HOUR_PROFILE / HOUR_PROFILE.sum()


def _random_timestamps(rng, n, start, end, hours=None):
    days = (pd.Timestamp(end) - pd.Timestamp(start)).days + 1
    day = rng.integers(0, days, n)
    hour = hours if hours is not None else rng.choice(24, n, p=HOUR_PROFILE)
    secs = rng.integers(0, 3600, n)
    return (pd.Timestamp(start) + pd.to_timedelta(day, unit="D")
            + pd.to_timedelta(hour, unit="h") + pd.to_timedelta(secs, unit="s"))


def make_legit_transactions(rng, n, cards, customers, merchants, cfg) -> pd.DataFrame:
    card_weight = rng.gamma(1.3, 1.0, len(cards))
    card_weight[cards["status"].to_numpy() == "closed"] *= 0.15
    card_idx = rng.choice(len(cards), n, p=card_weight / card_weight.sum())

    m_weight = merchants["_popularity"].to_numpy()
    merch_idx = rng.choice(len(merchants), n, p=m_weight / m_weight.sum())
    m = merchants.iloc[merch_idx].reset_index(drop=True)
    cat = CAT_DF.set_index("category").loc[m["category"]].reset_index()

    amount = np.round(np.exp(rng.normal(cat["log_mu"], cat["log_sd"])), 2)
    amount = np.clip(amount, 0.5, 9_500)

    cust_of_card = cards["customer_id"].to_numpy()[card_idx]
    home_state = customers.set_index("customer_id").loc[cust_of_card, "home_state"].to_numpy()

    is_ecom = m["channel"].to_numpy() == "ecommerce"
    entry_mode = np.where(
        is_ecom,
        rng.choice(["card_not_present", "tokenized_wallet"], n, p=[0.7, 0.3]),
        rng.choice(["chip", "contactless", "magstripe", "manual_key"], n, p=[0.58, 0.34, 0.06, 0.02]),
    )
    traveling = rng.random(n) < 0.08
    txn_state = np.where(is_ecom, m["merchant_state"], np.where(traveling, m["merchant_state"], home_state))
    txn_country = np.where(is_ecom, m["merchant_country"],
                           np.where(rng.random(n) < 0.01, rng.choice(FOREIGN_COUNTRIES, n), "US"))

    # devices only exist for card-not-present / wallet traffic
    # most CNP traffic comes from the customer's main device; the rest from one of a
    # handful of other phones/laptops/browsers, which look "new" the first time they appear
    home = pd.Series(cust_of_card).str.replace("C", "D", regex=False)
    alt_device = home + "-" + pd.Series(rng.integers(2, 9, n)).astype(str)
    device_id = np.where(is_ecom, np.where(rng.random(n) < 0.86, home, alt_device), None)
    return pd.DataFrame({
        "card_id": cards["card_id"].to_numpy()[card_idx],
        "merchant_id": m["merchant_id"],
        "txn_ts": _random_timestamps(rng, n, cfg.start_date, cfg.end_date),
        "amount": amount,
        "currency": "USD",
        "entry_mode": entry_mode,
        "txn_state": txn_state,
        "txn_country": txn_country,
        "device_id": device_id,
        "_fraud_type": None,
    })


def make_fraud_transactions(rng, n_events, cards, merchants, cfg) -> pd.DataFrame:
    """Three fraud typologies, each producing a short burst of transactions."""
    rows = []
    ecom = merchants[merchants["channel"] == "ecommerce"]
    digital = ecom[ecom["category"].isin(["digital_goods", "gift_cards", "subscriptions"])]
    high_value = merchants[merchants["category"].isin(["electronics", "jewelry", "gift_cards"])]
    cp_high = high_value[high_value["channel"] == "card_present"]
    cp_any = merchants[merchants["channel"] == "card_present"]

    def pick(rng, preferred, fallback, p_preferred=0.55):
        """Fraudsters favour high-value goods but not exclusively."""
        pool = preferred if rng.random() < p_preferred else fallback
        return pool.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
    active_cards = cards.loc[cards["status"] == "active", "card_id"].to_numpy()
    # fraudsters favour a minority of merchants -> merchant-level risk signal
    tested_merchants = digital.sample(max(5, len(digital) // 6), random_state=cfg.seed)

    event_types = rng.choice(["card_testing", "account_takeover", "counterfeit_cp", "lost_stolen"],
                             n_events, p=[0.38, 0.30, 0.17, 0.15])
    bot_devices = [f"DX{i:07d}" for i in rng.integers(1e7, size=40)]  # shared fraud-ring devices
    starts = _random_timestamps(rng, n_events, cfg.start_date, cfg.end_date,
                                hours=rng.choice([0, 1, 2, 3, 4, 22, 23, 13, 15, 19], n_events))
    for etype, t0 in zip(event_types, starts, strict=False):
        card = rng.choice(active_cards)
        if etype == "card_testing":
            merch = pick(rng, tested_merchants, ecom, 0.75)
            k = int(rng.integers(4, 14))
            offs = np.sort(rng.integers(0, 40 * 60, k))
            amts = np.round(rng.uniform(0.5, 4.99, k), 2)
            # a successful test is usually followed by a cash-out purchase
            if rng.random() < 0.6:
                cash = pick(rng, high_value[high_value["channel"] == "ecommerce"], ecom)
                offs = np.append(offs, offs[-1] + int(rng.integers(600, 7200)))
                amts = np.append(amts, round(float(np.exp(rng.normal(6.0, 0.5))), 2))
                merch_ids = [merch.merchant_id] * k + [cash.merchant_id]
                countries = [merch.merchant_country] * k + [cash.merchant_country]
            else:
                merch_ids = [merch.merchant_id] * k
                countries = [merch.merchant_country] * k
            for o, a, mid, ctry in zip(offs, amts, merch_ids, countries, strict=False):
                rows.append((card, mid, t0 + pd.Timedelta(seconds=int(o)), a, "card_not_present",
                             None, ctry, rng.choice(bot_devices) if rng.random() < 0.7 else None, etype))
        elif etype == "account_takeover":
            k = int(rng.integers(2, 5))
            device = f"DX{int(rng.integers(1e7)):07d}"
            country = rng.choice(FOREIGN_COUNTRIES + ["US"])
            for _j in range(k):
                merch = pick(rng, high_value[high_value["channel"] == "ecommerce"], ecom)
                rows.append((card, merch.merchant_id, t0 + pd.Timedelta(minutes=int(rng.integers(0, 300))),
                             round(float(np.exp(rng.normal(5.4, 0.9))), 2), "card_not_present",
                             None, country, device, etype))
        elif etype == "lost_stolen":  # physical card used by someone else: looks ordinary
            for _j in range(int(rng.integers(1, 4))):
                merch = cp_any.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
                rows.append((card, merch.merchant_id, t0 + pd.Timedelta(minutes=int(rng.integers(0, 480))),
                             round(float(np.exp(rng.normal(4.4, 0.8))), 2),
                             rng.choice(["chip", "contactless"], p=[0.4, 0.6]),
                             merch.merchant_state, "US", None, etype))
        else:  # counterfeit card-present: magstripe / manual key, out-of-state, high value
            k = int(rng.integers(1, 4))
            for _j in range(k):
                merch = pick(rng, cp_high, cp_any, 0.5)
                rows.append((card, merch.merchant_id, t0 + pd.Timedelta(minutes=int(rng.integers(0, 600))),
                             round(float(np.exp(rng.normal(5.2, 0.9))), 2),
                             rng.choice(["magstripe", "manual_key"], p=[0.8, 0.2]),
                             merch.merchant_state, "US", None, etype))
    df = pd.DataFrame(rows, columns=["card_id", "merchant_id", "txn_ts", "amount", "entry_mode",
                                     "txn_state", "txn_country", "device_id", "_fraud_type"])
    df["currency"] = "USD"
    df["amount"] = df["amount"].clip(upper=9_500)
    return df[df["txn_ts"] <= pd.Timestamp(cfg.end_date) + pd.Timedelta(hours=23, minutes=59)]


def make_legit_lookalikes(rng, n_events, cards, customers, merchants, cfg) -> pd.DataFrame:
    """Genuine behaviour that resembles fraud, so the problem is not trivially separable:
    in-game micro-purchase bursts, and travellers shopping abroad on a new phone."""
    rows = []
    digital = merchants[(merchants["channel"] == "ecommerce")
                        & merchants["category"].isin(["digital_goods", "subscriptions"])]
    ecom = merchants[merchants["channel"] == "ecommerce"]
    active = cards.loc[cards["status"] == "active", ["card_id", "customer_id"]].to_numpy()
    starts = _random_timestamps(rng, n_events, cfg.start_date, cfg.end_date)
    for t0 in starts:
        card, cust = active[rng.integers(len(active))]
        home_device = cust.replace("C", "D")
        if rng.random() < 0.6:   # micro-transaction burst
            merch = digital.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
            for o in np.sort(rng.integers(0, 45 * 60, int(rng.integers(3, 8)))):
                rows.append((card, merch.merchant_id, t0 + pd.Timedelta(seconds=int(o)),
                             round(float(rng.choice([0.99, 1.99, 2.99, 4.99, 9.99])), 2),
                             "card_not_present", merch.merchant_state, merch.merchant_country, home_device))
        else:                    # travelling: new device, foreign IP / merchant country
            country = rng.choice(FOREIGN_COUNTRIES)
            device = f"{home_device}-T{int(rng.integers(100)):02d}"
            for _ in range(int(rng.integers(1, 4))):
                merch = ecom.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
                rows.append((card, merch.merchant_id, t0 + pd.Timedelta(minutes=int(rng.integers(0, 600))),
                             round(float(np.exp(rng.normal(4.3, 0.9))), 2), "card_not_present",
                             None, country, device))
    df = pd.DataFrame(rows, columns=["card_id", "merchant_id", "txn_ts", "amount", "entry_mode",
                                     "txn_state", "txn_country", "device_id"])
    df["currency"] = "USD"
    df["_fraud_type"] = None
    return df[df["txn_ts"] <= pd.Timestamp(cfg.end_date) + pd.Timedelta(hours=23, minutes=59)]


def _card_velocity_1h(df: pd.DataFrame) -> np.ndarray:
    """Number of txns on the same card in the trailing hour (inclusive), O(n log n)."""
    card_code = pd.factorize(df["card_id"])[0].astype(np.int64)
    secs = ((df["txn_ts"] - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)).to_numpy().astype(np.int64)
    secs = secs - secs.min()
    key = card_code * 10**9 + secs            # cards are 1e9 seconds apart -> windows never overlap
    order = np.argsort(key, kind="stable")
    sorted_key = key[order]
    left = np.searchsorted(sorted_key, sorted_key - 3600, side="left")
    counts_sorted = np.arange(len(sorted_key)) - left + 1
    counts = np.empty_like(counts_sorted)
    counts[order] = counts_sorted
    return counts


def apply_authorization(rng, txns, cards, customers, merchants, cfg) -> pd.DataFrame:
    """Simulate the issuer's rules engine plus the champion/challenger experiment."""
    t = txns.copy()
    m = merchants.set_index("merchant_id")
    cat = CAT_DF.set_index("category")
    t_cat = m.loc[t["merchant_id"], "category"].to_numpy()
    high_risk = cat.loc[t_cat, "high_risk"].to_numpy()
    typical = np.exp(cat.loc[t_cat, "log_mu"].to_numpy())

    home_device = t["card_id"].map(cards.set_index("card_id")["customer_id"]).str.replace("C", "D")
    new_device = t["device_id"].notna().to_numpy() & np.array(
        [d != h for d, h in zip(t["device_id"].fillna(""), home_device.fillna("?"), strict=False)]
    )
    foreign = (t["txn_country"] != "US").to_numpy()
    night = t["txn_ts"].dt.hour.isin([0, 1, 2, 3, 4]).to_numpy()
    risky_entry = t["entry_mode"].isin(["magstripe", "manual_key"]).to_numpy()
    amount_ratio = t["amount"].to_numpy() / typical
    velocity = _card_velocity_1h(t)

    logit = (-4.8 + 1.4 * new_device + 1.1 * foreign + 0.7 * night + 1.2 * risky_entry
             + 0.6 * high_risk + 0.55 * np.log1p(amount_ratio) + 0.35 * np.minimum(velocity, 10)
             + rng.normal(0, 1.3, len(t)))

    exp_start = pd.Timestamp(cfg.experiment_start)
    in_exp = (t["txn_ts"] >= exp_start).to_numpy()
    # deterministic 50/50 assignment by card hash, like a real experimentation platform
    bucket = t["card_id"].map(lambda c: zlib.crc32(c.encode()) % 2).to_numpy()
    variant = np.where(~in_exp, "pre_experiment", np.where(bucket == 1, "challenger", "champion"))
    # challenger rule adds a velocity + small-ticket CNP feature (card-testing detector)
    small_cnp = (t["amount"].to_numpy() < 5) & (t["entry_mode"].to_numpy() == "card_not_present")
    challenger_boost = 0.5 * np.minimum(velocity - 1, 9) * small_cnp + 0.25 * (velocity >= 3)
    logit = logit + np.where(variant == "challenger", challenger_boost, 0)
    score = 1 / (1 + np.exp(-logit))

    fraud_decline = score > 0.5
    nsf_decline = (rng.random(len(t)) < 0.015) & ~fraud_decline
    t["rule_score"] = np.round(score, 4)
    t["rule_variant"] = variant
    t["auth_status"] = np.where(fraud_decline | nsf_decline, "declined", "approved")
    t["decline_reason"] = np.where(fraud_decline, "fraud_rule", np.where(nsf_decline, "insufficient_funds", None))
    return t


# ---------------------------------------------------------------------------
# labels + settlement
# ---------------------------------------------------------------------------

def make_chargebacks_and_cases(rng, t, cards, cfg):
    as_of = pd.Timestamp(cfg.end_date) + pd.Timedelta(days=1)
    network = t["card_id"].map(cards.set_index("card_id")["network"])
    approved = t["auth_status"] == "approved"
    is_fraud = t["_fraud_type"].notna()

    fraud_cb = approved & is_fraud & (rng.random(len(t)) < 0.82)
    dispute_cb = approved & ~is_fraud & (rng.random(len(t)) < 0.0025)
    lag = np.where(fraud_cb, rng.integers(5, 75, len(t)), rng.integers(10, 60, len(t)))
    filed = t["txn_ts"].dt.normalize() + pd.to_timedelta(lag, unit="D")

    cb = t.loc[fraud_cb | dispute_cb, ["txn_id", "amount"]].copy()
    cb["filed_date"] = filed[cb.index].dt.date
    cb["reason_code"] = np.where(
        fraud_cb[cb.index], network[cb.index].map(FRAUD_CB_REASON),
        rng.choice(NON_FRAUD_CB_REASONS, len(cb)))
    cb["status"] = rng.choice(["open", "won", "lost"], len(cb), p=[0.3, 0.25, 0.45])
    # chargebacks not yet filed by the extract date are invisible (label maturity!)
    cb = cb[pd.to_datetime(cb["filed_date"]) < as_of].reset_index(drop=True)
    cb.insert(0, "chargeback_id", [f"CB{i:07d}" for i in range(1, len(cb) + 1)])
    cb = cb.rename(columns={"amount": "chargeback_amount"})

    # confirmed fraud cases: fraud chargebacks + declined fraud the customer confirmed
    fraud_cb_ids = set(cb.loc[cb["reason_code"].isin(FRAUD_CB_REASON.values()), "txn_id"])
    declined_confirmed = (t["auth_status"] == "declined") & is_fraud & (rng.random(len(t)) < 0.75)
    cases = pd.concat([
        pd.DataFrame({"txn_id": sorted(fraud_cb_ids), "source": "chargeback"}),
        pd.DataFrame({"txn_id": t.loc[declined_confirmed, "txn_id"], "source": "customer_confirmed"}),
    ], ignore_index=True)
    ts = t.set_index("txn_id")["txn_ts"]
    cases["confirmed_date"] = (ts.loc[cases["txn_id"]].dt.normalize()
                               + pd.to_timedelta(rng.integers(1, 30, len(cases)), unit="D")).dt.date.to_numpy()
    cases = cases[pd.to_datetime(cases["confirmed_date"]) < as_of]
    cases = cases.merge(t[["txn_id", "_fraud_type"]], on="txn_id").rename(columns={"_fraud_type": "fraud_type"})
    cases.insert(0, "case_id", [f"FC{i:07d}" for i in range(1, len(cases) + 1)])
    return cb, cases.reset_index(drop=True)


def make_settlement(rng, t, merchants, cfg):
    """Processor settlement file vs internal ledger, with planted breaks."""
    appr = t[t["auth_status"] == "approved"].reset_index(drop=True)
    n = len(appr)
    acquirer = appr["merchant_id"].map(merchants.set_index("merchant_id")["acquirer"])
    txn_date = appr["txn_ts"].dt.normalize()
    as_of = pd.Timestamp(cfg.end_date) + pd.Timedelta(days=1)

    r = rng.random(n)
    missing_proc = r < 0.0025
    late = (r >= 0.0025) & (r < 0.0050)
    mismatch = (r >= 0.0050) & (r < 0.0070)
    duplicate = (r >= 0.0070) & (r < 0.0078)
    missing_ledger = (r >= 0.0078) & (r < 0.0086)

    lag = np.where(late, rng.integers(5, 13, n), rng.choice([1, 2], n, p=[0.8, 0.2]))
    settle_date = txn_date + pd.to_timedelta(lag, unit="D")
    settled_amount = np.where(
        mismatch, np.round(appr["amount"] * rng.choice([0.9, 1.1, 1.01], n) + rng.uniform(-3, 3, n), 2),
        appr["amount"])
    rate = acquirer.map({"FirstSettle": 0.018, "Paynetics": 0.021, "CardBridge": 0.024}).to_numpy()
    proc = pd.DataFrame({
        "txn_id": appr["txn_id"],
        "acquirer": acquirer,
        "settlement_date": settle_date.dt.date,
        "settled_amount": settled_amount,
        "interchange_fee": np.round(appr["amount"] * rate + 0.10, 2),
    })
    proc = proc[~missing_proc]
    proc = pd.concat([proc, proc[duplicate[proc.index]]], ignore_index=True)
    proc = proc[pd.to_datetime(proc["settlement_date"]) < as_of]  # not yet received
    proc = proc.sample(frac=1.0, random_state=cfg.seed).reset_index(drop=True)
    proc["batch_id"] = proc["acquirer"].str[:3].str.upper() + "-" + pd.to_datetime(
        proc["settlement_date"]).dt.strftime("%Y%m%d")
    proc.insert(0, "settlement_id", [f"S{i:08d}" for i in range(1, len(proc) + 1)])

    ledger = pd.DataFrame({
        "txn_id": appr["txn_id"],
        "posted_date": txn_date.dt.date,
        "gl_account": "2105-CARD-SETTLEMENT-CLEARING",
        "amount": appr["amount"],
    })[~missing_ledger].reset_index(drop=True)
    ledger.insert(0, "entry_id", [f"L{i:08d}" for i in range(1, len(ledger) + 1)])
    return proc, ledger


# ---------------------------------------------------------------------------

def generate(cfg: Config) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(cfg.seed)
    n_customers = max(500, cfg.n_transactions // 45)
    customers = make_customers(rng, n_customers, cfg)
    cards = make_cards(rng, customers)
    merchants = make_merchants(rng, max(300, cfg.n_transactions // 100))

    n_events = int(cfg.n_transactions * cfg.fraud_event_rate)
    fraud = make_fraud_transactions(rng, n_events, cards, merchants, cfg)
    lookalike = make_legit_lookalikes(rng, int(cfg.n_transactions * 0.002), cards, customers, merchants, cfg)
    legit = make_legit_transactions(rng, cfg.n_transactions - len(fraud) - len(lookalike),
                                    cards, customers, merchants, cfg)
    txns = pd.concat([legit, lookalike, fraud], ignore_index=True).sort_values("txn_ts").reset_index(drop=True)
    txns.insert(0, "txn_id", [f"T{i:09d}" for i in range(1, len(txns) + 1)])

    txns = apply_authorization(rng, txns, cards, customers, merchants, cfg)
    chargebacks, fraud_cases = make_chargebacks_and_cases(rng, txns, cards, cfg)
    settlements, ledger = make_settlement(rng, txns, merchants, cfg)

    out_txn_cols = ["txn_id", "card_id", "merchant_id", "txn_ts", "amount", "currency", "entry_mode",
                    "txn_state", "txn_country", "device_id", "rule_score", "rule_variant",
                    "auth_status", "decline_reason"]
    return {
        "customers": customers,
        "cards": cards,
        "merchants": merchants.drop(columns="_popularity"),
        "transactions": txns[out_txn_cols],
        "chargebacks": chargebacks,
        "fraud_cases": fraud_cases,
        "processor_settlements": settlements,
        "ledger_entries": ledger,
        # ground truth kept out of the warehouse; used only by tests
        "_ground_truth": txns[["txn_id", "_fraud_type"]].rename(columns={"_fraud_type": "fraud_type"}),
    }


def write(tables: dict[str, pd.DataFrame], out_dir: Path, cfg: Config) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
    meta = {"config": asdict(cfg), "row_counts": {k: len(v) for k, v in tables.items()},
            "extract_as_of": str((pd.Timestamp(cfg.end_date) + pd.Timedelta(days=1)).date())}
    (out_dir / "_manifest.json").write_text(json.dumps(meta, indent=2))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--n-transactions", type=int, default=Config.n_transactions)
    p.add_argument("--start-date", default=Config.start_date)
    p.add_argument("--end-date", default=Config.end_date)
    p.add_argument("--experiment-start", default=Config.experiment_start)
    p.add_argument("--seed", type=int, default=Config.seed)
    p.add_argument("--out", type=Path, default=Path("data/raw"))
    a = p.parse_args(argv)
    cfg = Config(n_transactions=a.n_transactions, start_date=a.start_date, end_date=a.end_date,
                 experiment_start=a.experiment_start, seed=a.seed)
    tables = generate(cfg)
    write(tables, a.out, cfg)
    for k, v in tables.items():
        print(f"{k:<24}{len(v):>10,}")


if __name__ == "__main__":
    main()
