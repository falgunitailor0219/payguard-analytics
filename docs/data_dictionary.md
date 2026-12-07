# Data dictionary (key marts)

Full column-level docs and lineage: `cd dbt && dbt docs generate && dbt docs serve`.

## fct_transactions (grain: one authorization)

| column | description |
|---|---|
| txn_id | Authorization identifier (PK) |
| date_key | FK to `dim_date` (YYYYMMDD) |
| card_id / customer_id / merchant_id | FKs to dimensions |
| amount | Authorization amount, USD |
| approved_amount | `amount` if approved else 0 |
| channel | `card_present` / `card_not_present` |
| rule_score | Incumbent rules-engine score (0–1) |
| rule_variant | `pre_experiment`, `champion`, `challenger` |
| is_fraud_rule_decline | Declined by the fraud rules engine |
| is_confirmed_fraud | Confirmed via fraud chargeback or customer confirmation |
| fraud_type | card_testing, account_takeover, counterfeit_cp, lost_stolen |
| fraud_loss_amount | Approved amount of confirmed fraud (the loss) |
| is_false_decline | Fraud-rule decline with no fraud confirmation |
| is_label_mature | Older than `label_maturity_days` (45) at extract date |

## fct_settlement_recon (grain: one approved txn or orphan settlement)

| column | description |
|---|---|
| recon_status | matched, in_transit, late_settlement, amount_mismatch, duplicate_settlement, missing_in_processor, missing_in_ledger, orphan_settlement |
| is_exception | Status not in (matched, in_transit) |
| variance_amount | Σ settled − ledger (or auth) amount |
| settlement_lag_days | First settlement date − txn date |

## mart_settlement_exceptions

| column | description |
|---|---|
| exception_type | recon_status of the exception |
| exposure_amount | Ledger/auth amount at risk |
| aging_bucket | 0-3d, 4-7d, 8-30d, 30d+ |
| priority | P1 / P2 / P3 per triage rules |
| next_action | Runbook step for the analyst |

## KPI definitions

| KPI | Formula |
|---|---|
| Approval rate | approved txns ÷ all authorization attempts |
| Fraud loss bps | Σ fraud_loss_amount ÷ Σ approved_amount × 10,000 (mature only) |
| Fraud detection rate | confirmed fraud declined by rules ÷ all confirmed fraud |
| False decline rate | fraud-rule declines not confirmed as fraud ÷ non-fraud txns |
| Chargeback ratio | chargebacks ÷ approved txns (merchant level) |
| Auto-match rate | matched ÷ all reconciled txns |
