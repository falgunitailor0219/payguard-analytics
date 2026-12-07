# Power BI semantic model

The Streamlit app in `dashboard/` is the zero-install view of PayGuard. This folder
holds the equivalent **Power BI** build for stakeholders who live in Microsoft 365.

## Connect

1. Run the pipeline (`make all`) so the `marts` schema exists in Postgres.
2. Power BI Desktop: **Get Data → PostgreSQL database**, server `localhost:5432`,
   database `payguard`, import mode.
3. Select `marts.fct_transactions`, `dim_date`, `dim_card`, `dim_customer`,
   `dim_merchant`, `mart_merchant_risk`, `fct_settlement_recon`,
   `mart_settlement_exceptions`.

## Model

Star schema, single-direction filters from dimensions to facts:

| from | to | cardinality |
|---|---|---|
| dim_date[date_key] | fct_transactions[date_key] | 1:* |
| dim_card[card_id] | fct_transactions[card_id] | 1:* |
| dim_customer[customer_id] | dim_card[customer_id] | 1:* |
| dim_merchant[merchant_id] | fct_transactions[merchant_id] | 1:* |

Mark `dim_date` as the date table (`calendar_date`). Paste the measures from
[`measures.dax`](measures.dax) into a dedicated `_Measures` table.

## Row-level security

Fraud operations analysts see only their assigned acquirer portfolio.

| role | table | DAX filter |
|---|---|---|
| Acquirer_FirstSettle | dim_merchant | `[acquirer] = "FirstSettle"` |
| Acquirer_Paynetics | dim_merchant | `[acquirer] = "Paynetics"` |
| Acquirer_CardBridge | dim_merchant | `[acquirer] = "CardBridge"` |

For a dynamic version, add a `security_user_acquirer` table (user email → acquirer)
and filter with `[acquirer] IN CALCULATETABLE(VALUES(security_user_acquirer[acquirer]),
security_user_acquirer[user_email] = USERPRINCIPALNAME())`.

## Report pages

1. **Executive overview:** approval rate, fraud loss bps, detection rate, auto-match rate cards; weekly trend
2. **Fraud trends:** loss by typology and channel, cohort incidence
3. **Merchant monitoring:** tiered merchant table with chargeback ratio vs network thresholds
4. **Settlement exceptions:** exposure by type/priority, aging, P1 work queue (drill-through to txn)
