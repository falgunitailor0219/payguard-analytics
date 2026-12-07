# PayGuard: Payments Fraud & Settlement Analytics

[![ci](https://github.com/falgunitailor0219/payguard-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/falgunitailor0219/payguard-analytics/actions/workflows/ci.yml)

An end-to-end analytics platform for a card issuer's fraud and payments operations teams.
It takes four messy source extracts (authorizations, chargebacks, processor settlement
files and GL postings) and turns them into a tested star schema, a daily settlement
exception queue, a fraud model benchmarked against the incumbent rules, a statistically
sound champion/challenger rule experiment, and an executive dashboard.

It is built the way the work happens on a real BFSI analytics team: requirements first
([BRD](docs/BRD.md), [user stories](docs/user_stories.md), [process maps](docs/process_maps.md)),
then version-controlled transformations with data-quality gates, then reporting, with
[UAT cases](docs/uat_test_cases.md) traced back to automated tests.

![Executive overview](docs/img/dashboard_overview.png)

## Highlights

| Area | What it shows |
|---|---|
| **Data modeling** | dbt star schema (`fct_transactions` + 4 dimensions) with staging, intermediate and mart layers on PostgreSQL |
| **Data quality** | 25 dbt models guarded by 81 data tests: keys, relationships, accepted values, volume guards, a ledger control total, SRM guard |
| **Reconciliation** | Three-way match of authorizations vs ledger vs processor files into 8 recon statuses, P1–P3 priority and next action |
| **Fraud analytics** | Label-maturity-aware loss bps, typology breakdown, merchant monitoring vs network chargeback thresholds, cohort incidence |
| **Machine learning** | Gradient boosting fraud model, out-of-time validation, cost-based threshold: **PR-AUC 0.57 vs 0.21** for the rules engine; **88% vs 38% recall at a 1% alert rate** |
| **Experimentation** | Card-level randomised rule test, SRM check, cluster-bootstrap CIs, guardrail metric, power analysis → *"extend test"* decision |
| **Big data** | PySpark job (runs locally or on Databricks) producing daily merchant anomaly signals with rolling z-scores and shared-device detection |
| **Orchestration & CI** | Airflow DAG where dbt tests gate downstream tasks; GitHub Actions runs the full pipeline on every push |
| **BI** | Streamlit dashboard plus a Power BI semantic model: DAX measures, time intelligence and row-level security |

## Architecture

```mermaid
flowchart LR
    subgraph Extract
        G[Synthetic source<br/>generator] --> R[(CSV extracts)]
    end
    R --> L[Typed COPY load<br/>raw schema]
    R --> SP[PySpark<br/>merchant signals]
    L --> STG[dbt staging<br/>views + tests]
    STG --> INT[dbt intermediate<br/>features · recon]
    INT --> MART[dbt marts<br/>star schema]
    MART --> ML[Fraud model<br/>scikit-learn]
    MART --> EXP[Experiment<br/>readout · scipy]
    MART --> BI[Streamlit<br/>Power BI]
    SP --> BI
    ML --> BI
    EXP --> BI
    AF{{Airflow DAG}} -.orchestrates.-> L & SP & STG & INT & MART & ML & EXP
```

### Data model

```mermaid
erDiagram
    dim_date      ||--o{ fct_transactions : date_key
    dim_card      ||--o{ fct_transactions : card_id
    dim_customer  ||--o{ dim_card         : customer_id
    dim_merchant  ||--o{ fct_transactions : merchant_id
    fct_transactions ||--o| fct_settlement_recon : txn_id
    fct_transactions ||--o{ fct_chargebacks      : txn_id
    fct_settlement_recon ||--o| mart_settlement_exceptions : txn_id
```

## Quick start

**Option A: Docker (one command).** Requires Docker Desktop.

```bash
docker compose up -d --build          # Postgres → full pipeline → dashboard
open http://localhost:8501
docker compose --profile airflow up -d airflow   # optional: Airflow UI on :8080 (admin/admin)
```

**Option B: local Python 3.10+ with any PostgreSQL 14+.**

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && export $(cat .env | xargs)   # point PG* vars at your database
docker compose up -d postgres                         # or use your own Postgres
make all          # generate → load → spark → dbt build → model → experiment → tests
make dashboard    # http://localhost:8501
make docs         # dbt docs + lineage graph on :8080
```

`make all N=1000000` runs the same pipeline at 1M transactions. PySpark needs Java 17+.

## What the pipeline finds (default 200k-transaction run)

**Fraud model vs incumbent rules** (out-of-time test months; [full report](reports/fraud_model_report.md))

| | PR-AUC | Recall @ 1% alerts | Precision @ 1% alerts |
|---|---|---|---|
| Incumbent rules engine | 0.21 | 38% | 16% |
| Gradient boosting model | **0.57** | **88%** | **36%** |

The strongest predictors are small card-not-present bursts, time since the previous transaction,
amount, merchant category and first-seen device. This matches the planted card-testing and
account-takeover typologies.

**Champion/challenger rule experiment** ([readout](reports/experiment_readout.md))

| | Champion | Challenger | 95% CI of difference |
|---|---|---|---|
| Fraud detection rate | 28.3% | 43.3% | −2.6 pp to +30.3 pp |
| False-decline rate | 0.59% | 0.66% | −0.08 pp to +0.21 pp |

Decision: **extend the test.** The challenger trends better, but with 97 fraud cases per arm the
test is underpowered (about 160 needed for 80% power). The card-level bootstrap is deliberately wider than a
naive per-transaction z-test, because transactions on the same card are correlated.

**Settlement reconciliation**: 98.7% auto-match. All four planted break types (missing, duplicate,
amount mismatch, missing in ledger) surface in a prioritised queue, with a control total that
fails the pipeline if the ledger does not tie to approved authorizations.

![Settlement recon](docs/img/dashboard_settlement.png)

## Design decisions worth calling out

* **Label maturity.** Chargebacks arrive up to ~75 days late, so fraud rates computed on recent
  days look artificially good. Every fraud KPI is filtered to `is_label_mature`, and immature weeks
  are drawn separately on the trend chart.
* **Point-in-time features.** All velocity and device features in `int_transactions_enriched` use
  backward-looking windows (`range between interval '1 hour' preceding and current row`), so the
  model never sees the future.
* **"In transit" is not an exception.** A settlement missing on day 1 is normal. It only becomes
  `missing_in_processor` after the T+3 SLA, which keeps the work queue free of noise.
* **Randomise by card, analyse by card.** Splitting by transaction would put the same customer in both
  arms; the bootstrap resamples cards to respect that.
* **Cost-based alert threshold.** The threshold maximises fraud dollars stopped minus $12 review cost
  per alert on a held-out month, rather than optimising F1.
* **Tests gate publishing.** In Airflow, marts, scoring and readouts only run after staging tests
  pass, so stakeholders never see numbers from a broken load.

## Repository layout

```
├── src/payguard/        generate.py (synthetic sources) · load.py (typed COPY) ·
│                        fraud_model.py · experiment.py · db.py
├── dbt/                 staging → intermediate → marts (core, fraud, finance, experiment, ml),
│                        seeds (MCC, chargeback reason codes), custom generic + singular tests
├── spark/               PySpark merchant risk signals
├── airflow/dags/        daily DAG with test-gated dependencies
├── dashboard/           Streamlit app (6 tabs)
├── powerbi/             DAX measures, model relationships, RLS roles
├── docs/                BRD · user stories · process maps · UAT cases · data dictionary
├── reports/             model evaluation and experiment readout from the latest run
├── tests/               pytest unit + warehouse integration tests
└── .github/workflows/   CI: lint → pipeline → dbt build → model → tests
```

## About the data

All data is synthetic, produced by `src/payguard/generate.py` with a fixed seed. The generator
plants realistic patterns so there is something real to find:

* **Fraud typologies:** card testing (sub-$5 bursts, then a cash-out), account takeover (new device,
  foreign IP, high-value goods), counterfeit card-present (magstripe/manual key), lost/stolen cards
  that look ordinary.
* **Legitimate look-alikes:** in-game micro-purchase bursts and travellers on new devices, so the
  problem isn't trivially separable.
* **Settlement breaks:** missing, late, duplicate and amount-mismatched settlements and missing GL postings.
* **Delayed labels:** chargebacks filed 5–75 days after the transaction, and only those filed before the
  extract date are visible.

## Roadmap

* Snowflake target via dbt adapter dispatch for the window-function macros
* Incremental models for `fct_transactions` at 10M+ rows
* Real-time scoring service behind the authorization path (FastAPI + feature store)
* Probability calibration and SHAP explanations for analyst-facing alert reasons

---
Built by **Falguni Tailor**, M.S. Information Technology Management, UT Dallas
