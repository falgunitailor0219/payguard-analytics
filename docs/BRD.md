# Business Requirements Document: PayGuard

| | |
|---|---|
| **Project** | PayGuard: payments fraud & settlement analytics |
| **Business owner** | Head of Card Fraud & Payments Operations (fictional) |
| **Author** | Falguni Tailor, Business Systems Analyst |
| **Status** | Approved for build, v1.0 |

## 1. Background

The card issuing business reviews fraud and settlement performance in spreadsheets
assembled by hand from four systems: the authorization log, the chargeback system,
the general ledger and the acquiring processors' settlement files. Pain points raised
in discovery workshops:

* Fraud loss is reported 6 weeks late and is restated every month because chargebacks
  keep arriving after the report is published.
* Settlements operations spend about 2 hours per day matching processor files to the ledger
  in Excel; exceptions are found by whoever happens to look.
* The fraud strategy team wants to replace a rule but cannot show its impact with
  confidence. The last change was rolled back after customer complaints about declines.

## 2. Objectives and success measures

| # | Objective | KPI | Target |
|---|---|---|---|
| O1 | Single trusted source for fraud KPIs | Manual spreadsheet reports retired | 100% of the weekly pack |
| O2 | Faster settlement exception handling | Auto-match rate / exceptions aged > 7 days | ≥ 98% / < 10% |
| O3 | Measurable fraud strategy changes | Rule changes shipped with an experiment readout | 100% |
| O4 | Better fraud detection | Recall at 1% alert rate vs incumbent rules | +20 pp |

## 3. Scope

**In scope:** card authorizations, chargebacks, confirmed fraud cases, processor
settlements, GL postings to the settlement clearing account; daily batch refresh;
executive dashboard; settlement exception queue; fraud model scoring (offline);
champion/challenger experiment readout.

**Out of scope (phase 2):** real-time scoring in the authorization path, ACH/wires,
case management UI, automated acquirer inquiries.

## 4. Stakeholders

| Stakeholder | Interest | RACI |
|---|---|---|
| Head of Card Fraud | Loss bps, detection rate, rule decisions | A |
| Fraud strategy analysts | Typology trends, merchant risk, experiment results | R |
| Settlement operations | Daily exception queue, aging | R |
| Finance / controllership | GL ties to processor totals; month-end sign-off | C |
| Data engineering | Pipeline SLAs, data quality | C |
| Compliance / audit | Lineage and control evidence | I |

## 5. Business requirements

| ID | Requirement | Priority | Delivered by |
|---|---|---|---|
| BR-01 | Report fraud loss as basis points of approved volume, daily and by channel | Must | `mart_fraud_daily` |
| BR-02 | Exclude transactions younger than the chargeback maturity window from fraud rates, and show immature periods visibly | Must | `is_label_mature`, dashboard trend |
| BR-03 | Classify every approved transaction into exactly one reconciliation status | Must | `int_settlement_recon`, recon tests |
| BR-04 | Prioritise exceptions by money at risk and age, with a recommended next action | Must | `mart_settlement_exceptions` |
| BR-05 | Flag merchants that breach network chargeback-ratio thresholds or show card-testing behaviour | Must | `mart_merchant_risk`, Spark signals |
| BR-06 | Evaluate rule changes with a randomised test, including guardrail on false declines | Must | `fct_rule_experiment`, `experiment.py` |
| BR-07 | Provide a fraud model benchmarked against the current rules at equal alert volume | Should | `fraud_model.py` |
| BR-08 | Pipeline must stop publishing when data-quality checks fail | Must | dbt tests gate Airflow DAG |
| BR-09 | Restrict dashboard data by acquirer portfolio | Should | Power BI RLS |
| BR-10 | Ledger total must tie to approved authorizations (control total) | Must | `assert_ledger_ties_to_approved_auths` |

## 6. Non-functional requirements

* Daily refresh complete by 07:00 local; full rebuild < 15 minutes at 1M transactions.
* All transformations version-controlled and peer-reviewed; CI runs every test on each change.
* Metric definitions documented once (dbt YAML / data dictionary) and reused by every consumer.

## 7. Assumptions and constraints

* Chargebacks can arrive up to ~75 days after the transaction; a 45-day maturity window
  balances completeness against timeliness (see `label_maturity_days`).
* Settlement SLA from acquirers is T+3 calendar days (`settlement_sla_days`).
* An unconfirmed fraud-rule decline is treated as a false decline. This overstates false declines
  slightly because some real fraud is never confirmed.

## 8. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Label immaturity misread as improvement | Wrong strategy decisions | Maturity flag + visual separation on trends |
| Experiment contamination (card in both arms) | Biased readout | Card-level hash assignment, SRM test |
| Processor file format changes | Recon breaks silently | Typed DDL at load, volume anomaly tests |
