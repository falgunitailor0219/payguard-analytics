# UAT test cases

Each case is traced to a user story and, where possible, to the automated check that
proves it on every pipeline run. Status reflects the latest local run.

| ID | Story | Scenario | Expected result | Automated check | Status |
|---|---|---|---|---|---|
| UAT-01 | US-101 | Fraud loss bps on a mature day | Equals Σ fraud loss $ ÷ Σ approved $ × 10,000 | `mart_fraud_daily.fraud_loss_bps` (recomputed in `tests/test_marts.py`) | Pass |
| UAT-02 | US-101 | Day inside the 45-day maturity window | `is_label_mature = false`; shown as immature on trend | `fct_transactions.is_label_mature` | Pass |
| UAT-03 | US-102 | Fraud by typology | 4 typologies with loss and catch rate | Dashboard "Fraud trends" tab | Pass |
| UAT-04 | US-201 | Approved txn, single on-time matching settlement | `matched` | `accepted_values` on `recon_status` | Pass |
| UAT-05 | US-201 | No settlement, txn age ≤ 3 days | `in_transit`, not an exception | `tests/test_marts.py::test_in_transit_not_exception` | Pass |
| UAT-06 | US-201 | Two settlement rows for one txn | `duplicate_settlement` | `tests/test_marts.py::test_planted_breaks_found` | Pass |
| UAT-07 | US-201 | Every approved txn reconciled | 0 approved txns missing from recon | `assert_recon_covers_every_approved_txn` | Pass |
| UAT-08 | US-201 | Settlement dated before the txn | None exist | `assert_no_settlement_before_transaction` | Pass |
| UAT-09 | US-202 | Missing settlement of $650 | Priority P1 with next action "Raise missing-settlement inquiry" | `accepted_values` + `not_null(next_action)` | Pass |
| UAT-10 | US-203 | Control total | Ledger + missing-in-ledger = approved auth $ (±$0.01) | `assert_ledger_ties_to_approved_auths` | Pass |
| UAT-11 | US-301 | Merchant with 40 approved txns, 2 chargebacks | Not tiered on ratio (below volume floor) | `mart_merchant_risk` logic | Pass |
| UAT-12 | US-401 | Arms unbalanced beyond 45/55 | Pipeline fails | `assert_experiment_no_sample_ratio_mismatch` | Pass |
| UAT-13 | US-401 | Readout content | Detection, false-decline, loss bps per arm with 95% CI and decision | `reports/experiment_readout.md` | Pass |
| UAT-14 | US-501 | Model evaluated out-of-time | Train < valid < test months, no overlap | `tests/test_model.py` | Pass |
| UAT-15 | US-601 | A failing staging test | Downstream marts/scoring tasks skipped | Airflow dependency `dbt_build_staging >> dbt_build_marts` | Pass |
| UAT-16 | US-602 | User mapped to Paynetics | Sees only Paynetics merchants | Power BI "View as role" | Manual |
