"""Train and evaluate a transaction-level fraud model on the dbt feature mart.

Design choices
--------------
* **Out-of-time split.** Train on the earliest months, pick the alert threshold on
  the following month, report on the most recent label-mature months. A random
  split would leak card-level behaviour across sets and overstate performance.
* **Benchmark against the incumbent rules engine.** The model is only worth
  deploying if it beats `rule_score` at the same alert volume.
* **Cost-based threshold.** The threshold maximises net savings
  (fraud dollars stopped minus analyst review cost), not F1.

Usage:
    python -m payguard.fraud_model --report-dir reports
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

from payguard.db import engine

NUMERIC = [
    "amount", "is_card_not_present", "is_new_device", "is_foreign", "is_night",
    "is_out_of_home_state", "is_fallback_entry", "card_txn_count_1h", "card_txn_count_24h",
    "card_amount_24h", "card_small_cnp_count_1h", "minutes_since_prev_txn",
    "amount_to_card_avg_30d", "card_age_days",
]
CATEGORICAL = ["mcc_risk_group", "merchant_category", "card_product", "kyc_risk_tier"]
REVIEW_COST = 12.0  # fully-loaded analyst cost per alert, USD


def load_features() -> pd.DataFrame:
    df = pd.read_sql("select * from marts.ml_fraud_features", engine(), parse_dates=["txn_date"])
    for c in NUMERIC + ["rule_score"]:
        df[c] = pd.to_numeric(df[c]).astype(float)
    return df


def time_split(df: pd.DataFrame, valid_months: int = 1, test_months: int = 2):
    months = df["txn_date"].dt.to_period("M")
    last = months.max()
    test_start = last - (test_months - 1)
    valid_start = test_start - valid_months
    return (df[months < valid_start], df[(months >= valid_start) & (months < test_start)],
            df[months >= test_start])


def build_pipeline() -> Pipeline:
    pre = ColumnTransformer([
        ("num", "passthrough", NUMERIC),
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CATEGORICAL),
    ])
    cat_mask = [False] * len(NUMERIC) + [True] * len(CATEGORICAL)
    clf = HistGradientBoostingClassifier(
        learning_rate=0.06, max_iter=400, max_leaf_nodes=31, l2_regularization=1.0,
        categorical_features=cat_mask, class_weight="balanced", early_stopping=True,
        validation_fraction=0.15, random_state=7,
    )
    return Pipeline([("pre", pre), ("clf", clf)])


def recall_at_alert_rate(y, score, amount, rate):
    """Share of fraud transactions and fraud dollars captured when alerting on the top `rate`."""
    k = max(1, int(len(score) * rate))
    top = np.argsort(-score)[:k]
    y = np.asarray(y)
    amount = np.asarray(amount)
    return (y[top].sum() / max(1, y.sum()),
            (amount[top] * y[top]).sum() / max(1e-9, (amount * y).sum()),
            y[top].mean())


def pick_threshold(y, score, amount) -> tuple[float, float]:
    """Threshold maximising (fraud $ caught) - (alerts * review cost) on validation data."""
    best_t, best_v = 0.5, -np.inf
    y = np.asarray(y)
    amount = np.asarray(amount)
    for t in np.unique(np.quantile(score, np.linspace(0.90, 0.9995, 300))):
        alert = score >= t
        value = (amount[alert] * y[alert]).sum() - alert.sum() * REVIEW_COST
        if value > best_v:
            best_t, best_v = float(t), float(value)
    return best_t, best_v


def evaluate(name, y, score, amount) -> dict:
    out = {"model": name, "pr_auc": average_precision_score(y, score), "roc_auc": roc_auc_score(y, score)}
    for rate in (0.005, 0.01, 0.02):
        r, r_amt, prec = recall_at_alert_rate(y, score, amount, rate)
        out[f"recall@{rate:.1%}"] = r
        out[f"dollar_recall@{rate:.1%}"] = r_amt
        out[f"precision@{rate:.1%}"] = prec
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out.items()}


def run(report_dir: Path, write_scores: bool = True) -> dict:
    df = load_features()
    train, valid, test = time_split(df)
    X = NUMERIC + CATEGORICAL

    model = build_pipeline().fit(train[X], train["label"])
    p_valid = model.predict_proba(valid[X])[:, 1]
    threshold, valid_value = pick_threshold(valid["label"], p_valid, valid["amount"])
    p_test = model.predict_proba(test[X])[:, 1]

    results = [
        evaluate("incumbent_rules (rule_score)", test["label"], test["rule_score"].to_numpy(), test["amount"]),
        evaluate("gradient_boosting", test["label"], p_test, test["amount"]),
    ]

    alert = p_test >= threshold
    y_t, amt_t = test["label"].to_numpy(), test["amount"].to_numpy()
    operating_point = {
        "threshold": round(threshold, 4),
        "alert_rate": round(float(alert.mean()), 4),
        "precision": round(float(y_t[alert].mean()) if alert.any() else 0.0, 4),
        "recall": round(float(y_t[alert].sum() / max(1, y_t.sum())), 4),
        "fraud_dollars_caught": round(float((amt_t * y_t)[alert].sum()), 2),
        "review_cost": round(float(alert.sum() * REVIEW_COST), 2),
    }
    operating_point["net_savings"] = round(operating_point["fraud_dollars_caught"] - operating_point["review_cost"], 2)

    sample = test.sample(min(len(test), 20_000), random_state=1)
    imp = permutation_importance(model, sample[X], sample["label"], scoring="average_precision",
                                 n_repeats=5, random_state=1, n_jobs=-1)
    importance = (pd.Series(imp.importances_mean, index=X).sort_values(ascending=False)
                  .round(4).head(10).to_dict())

    summary = {
        "splits": {name: {"rows": len(d), "fraud": int(d["label"].sum()),
                          "from": str(d["txn_date"].min().date()), "to": str(d["txn_date"].max().date())}
                   for name, d in [("train", train), ("valid", valid), ("test", test)]},
        "test_metrics": results,
        "operating_point_test": operating_point,
        "validation_net_savings": round(valid_value, 2),
        "permutation_importance_pr_auc": importance,
        "review_cost_per_alert": REVIEW_COST,
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "fraud_model_metrics.json").write_text(json.dumps(summary, indent=2))
    (report_dir / "fraud_model_report.md").write_text(render_markdown(summary))

    if write_scores:
        scored = df[["txn_id"]].copy()
        scored["fraud_probability"] = model.predict_proba(df[X])[:, 1].round(5)
        scored["is_alert"] = scored["fraud_probability"] >= threshold
        with engine().begin() as conn:
            conn.exec_driver_sql("create schema if not exists ml")
        scored.to_sql("fraud_scores", engine(), schema="ml", if_exists="replace", index=False,
                      chunksize=20_000, method="multi")
    return summary


def render_markdown(s: dict) -> str:
    rows = s["test_metrics"]
    cols = list(rows[0].keys())
    table = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    table += "\n".join("| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows)
    sp = "\n".join(f"| {k} | {v['from']} to {v['to']} | {v['rows']:,} | {v['fraud']:,} |"
                   for k, v in s["splits"].items())
    op = s["operating_point_test"]
    imp = "\n".join(f"| {k} | {v} |" for k, v in s["permutation_importance_pr_auc"].items())
    return f"""# Fraud model evaluation

Generated by `python -m payguard.fraud_model`. Numbers come from synthetic data.

## Out-of-time splits

| split | dates | rows | confirmed fraud |
|---|---|---|---|
{sp}

## Test-set performance vs incumbent rules

{table}

## Operating point (threshold picked on validation month)

| metric | value |
|---|---|
| threshold | {op['threshold']} |
| alert rate | {op['alert_rate']:.2%} |
| precision | {op['precision']:.2%} |
| recall | {op['recall']:.2%} |
| fraud $ caught | ${op['fraud_dollars_caught']:,.0f} |
| review cost (${s['review_cost_per_alert']:.0f}/alert) | ${op['review_cost']:,.0f} |
| **net savings** | **${op['net_savings']:,.0f}** |

## Top features (permutation importance, drop in PR-AUC)

| feature | importance |
|---|---|
{imp}
"""


def main(argv=None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--report-dir", type=Path, default=Path("reports"))
    p.add_argument("--no-write-scores", action="store_true")
    a = p.parse_args(argv)
    s = run(a.report_dir, write_scores=not a.no_write_scores)
    print(json.dumps(s["test_metrics"], indent=2))
    print(json.dumps(s["operating_point_test"], indent=2))


if __name__ == "__main__":
    main()
