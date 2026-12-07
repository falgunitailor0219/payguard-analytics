"""PayGuard executive dashboard (Streamlit).

    streamlit run dashboard/app.py

Reads only from the dbt marts, so every number here is covered by dbt tests.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from payguard.db import engine  # noqa: E402

st.set_page_config(page_title="PayGuard | Fraud & Settlement Analytics", layout="wide")


@st.cache_data(ttl=600)
def q(sql: str) -> pd.DataFrame:
    df = pd.read_sql(sql, engine())
    for c in df.columns:
        if df[c].dtype == object:
            try:
                df[c] = pd.to_numeric(df[c])
            except (ValueError, TypeError):
                pass
    return df


def money(v: float) -> str:
    return f"${v:,.0f}"


st.title("PayGuard: payments fraud & settlement analytics")
as_of = q("select max(extract_as_of) as d from raw.load_audit")["d"].iloc[0]
st.caption(f"Extract as of {as_of}. Synthetic data. Fraud rates use label-mature days only "
           "(chargebacks take up to ~75 days to arrive).")

overview, fraud, merchants, settlement, experiment, model = st.tabs(
    ["Executive overview", "Fraud trends", "Merchant risk", "Settlement recon", "Rule experiment", "Fraud model"])

# --------------------------------------------------------------------------- overview
with overview:
    daily = q("select * from marts.mart_fraud_daily")
    daily["txn_date"] = pd.to_datetime(daily["txn_date"])
    mature = daily[daily["is_label_mature"]]
    recon = q("select recon_status, count(*) n, sum(coalesce(ledger_amount, auth_amount, 0)) amt "
              "from marts.fct_settlement_recon group by 1")
    exc = recon[~recon["recon_status"].isin(["matched", "in_transit"])]

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Authorizations", f"{daily['txn_count'].sum():,}")
    c2.metric("Approval rate", f"{daily['approved_count'].sum() / daily['txn_count'].sum():.2%}")
    c3.metric("Fraud loss (mature)", money(mature["fraud_loss_amount"].sum()),
              f"{1e4 * mature['fraud_loss_amount'].sum() / mature['approved_amount'].sum():.1f} bps",
              delta_color="off")
    detection = mature["fraud_caught_count"].sum() / max(1, mature["confirmed_fraud_count"].sum())
    c4.metric("Fraud detection rate", f"{detection:.1%}")
    auto_match = recon.loc[recon.recon_status == "matched", "n"].sum() / recon["n"].sum()
    c5.metric("Settlement auto-match", f"{auto_match:.2%}", f"{exc['n'].sum():,} open exceptions",
              delta_color="off")

    weekly = (daily.assign(week=daily["txn_date"].dt.to_period("W").dt.start_time)
              .groupby("week", as_index=False)
              .agg(approved_amount=("approved_amount", "sum"), fraud_loss_amount=("fraud_loss_amount", "sum"),
                   mature=("is_label_mature", "all")))
    weekly["fraud_loss_bps"] = 1e4 * weekly["fraud_loss_amount"] / weekly["approved_amount"]
    weekly["label status"] = weekly["mature"].map({True: "mature", False: "immature (incomplete)"})
    left, right = st.columns(2)
    left.plotly_chart(px.bar(weekly, x="week", y="approved_amount", title="Approved volume per week"),
                      width="stretch")
    right.plotly_chart(px.line(weekly, x="week", y="fraud_loss_bps", color="label status", markers=True,
                               title="Fraud loss (basis points of approved volume)"),
                       width="stretch")

# --------------------------------------------------------------------------- fraud
with fraud:
    by_type = q("""select fraud_type, count(*) as fraud_txns,
                          sum(fraud_loss_amount) as loss, avg(is_fraud_rule_decline::int) as caught_rate
                   from marts.fct_transactions where is_confirmed_fraud group by 1 order by 2 desc""")
    left, right = st.columns(2)
    left.plotly_chart(px.bar(by_type, x="fraud_type", y="loss", title="Fraud loss by typology"),
                      width="stretch")
    right.plotly_chart(px.bar(by_type, x="fraud_type", y="caught_rate", title="Share caught by rules engine",
                              range_y=[0, 1]), width="stretch")

    ch = (mature.groupby("channel", as_index=False)
          .agg(approved_amount=("approved_amount", "sum"), fraud_loss_amount=("fraud_loss_amount", "sum"),
               false_declines=("false_decline_count", "sum"), txns=("txn_count", "sum")))
    ch["fraud_loss_bps"] = (1e4 * ch["fraud_loss_amount"] / ch["approved_amount"]).round(1)
    ch["false_decline_rate"] = (ch["false_declines"] / ch["txns"]).round(4)
    st.subheader("Channel view (mature labels)")
    st.dataframe(ch, width="stretch", hide_index=True)

    cohorts = q("select * from marts.mart_card_cohorts where issued_quarter >= '2022-01-01' order by 1")
    st.plotly_chart(px.line(cohorts, x="issued_quarter", y="card_fraud_incidence", color="card_product",
                            markers=True, title="Fraud incidence by card issuance cohort"),
                    width="stretch")

# --------------------------------------------------------------------------- merchants
with merchants:
    mr = q("select * from marts.mart_merchant_risk order by card_testing_pattern_txns desc, chargeback_ratio desc")
    tier = st.multiselect("Monitoring tier", ["critical", "watch", "normal"], default=["critical", "watch"])
    st.dataframe(mr[mr["monitoring_tier"].isin(tier)][[
        "merchant_id", "merchant_name", "merchant_category", "monitoring_tier", "approved_count",
        "chargeback_ratio", "card_testing_pattern_txns", "confirmed_fraud_count", "fraud_loss_amount"]],
        width="stretch", hide_index=True)
    try:
        sig = q("select * from ml.merchant_daily_signals where is_anomaly")
        sig["txn_date"] = pd.to_datetime(sig["txn_date"])
        st.plotly_chart(px.histogram(sig, x="txn_date", nbins=40,
                                     title="Spark anomaly alerts per day (card-testing / shared devices)"),
                        width="stretch")
    except Exception:  # spark job is optional
        st.info("Run `make spark` to add the Spark merchant anomaly signals.")

# --------------------------------------------------------------------------- settlement
with settlement:
    ex = q("select * from marts.mart_settlement_exceptions")
    c1, c2, c3 = st.columns(3)
    c1.metric("Open exceptions", f"{len(ex):,}")
    c2.metric("P1 exceptions", f"{(ex['priority'] == 'P1').sum():,}")
    c3.metric("Exposure", money(ex["exposure_amount"].sum()))
    left, right = st.columns(2)
    left.plotly_chart(px.bar(ex.groupby(["exception_type", "priority"], as_index=False)["exposure_amount"].sum(),
                             x="exception_type", y="exposure_amount", color="priority",
                             title="Exposure by exception type"), width="stretch")
    order = ["0-3d", "4-7d", "8-30d", "30d+"]
    right.plotly_chart(px.histogram(ex, x="aging_bucket", color="exception_type",
                                    category_orders={"aging_bucket": order}, title="Exception aging"),
                       width="stretch")
    acq = q("""select acquirer, sum(approved_txns) txns, sum(exception_txns) exceptions,
                      round(sum(matched_txns)::numeric / sum(approved_txns), 4) auto_match_rate,
                      sum(interchange_fees) fees
               from marts.mart_settlement_daily group by 1 order by 1""")
    st.subheader("Acquirer scorecard")
    st.dataframe(acq, width="stretch", hide_index=True)
    st.subheader("P1 work queue")
    st.dataframe(ex[ex["priority"] == "P1"].sort_values("exposure_amount", ascending=False),
                 width="stretch", hide_index=True)

# --------------------------------------------------------------------------- experiment
with experiment:
    path = ROOT / "reports" / "experiment_readout.md"
    st.dataframe(q("select * from marts.mart_experiment_summary"), width="stretch", hide_index=True)
    if path.exists():
        st.markdown(path.read_text())
    else:
        st.info("Run `make experiment` to generate the statistical readout.")

# --------------------------------------------------------------------------- model
with model:
    path = ROOT / "reports" / "fraud_model_metrics.json"
    if path.exists():
        m = json.loads(path.read_text())
        st.dataframe(pd.DataFrame(m["test_metrics"]).set_index("model").T, width="stretch")
        op = m["operating_point_test"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Alert rate", f"{op['alert_rate']:.2%}")
        c2.metric("Precision", f"{op['precision']:.1%}")
        c3.metric("Recall", f"{op['recall']:.1%}")
        c4.metric("Net savings (test window)", money(op["net_savings"]))
        imp = pd.Series(m["permutation_importance_pr_auc"]).sort_values()
        st.plotly_chart(px.bar(imp, orientation="h", title="Permutation importance (drop in PR-AUC)"),
                        width="stretch")
    else:
        st.info("Run `make model` to train and evaluate the fraud model.")
