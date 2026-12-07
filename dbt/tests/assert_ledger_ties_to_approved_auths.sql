-- Control total: ledger postings + missing-in-ledger exceptions must equal approved auth volume.
with auth as (
    select sum(amount) as total from {{ ref('stg_transactions') }} where is_approved
),
ledger as (
    select sum(ledger_amount) as total from {{ ref('stg_ledger_entries') }}
),
missing as (
    select coalesce(sum(auth_amount), 0) as total
    from {{ ref('fct_settlement_recon') }}
    where ledger_amount is null and auth_amount is not null
)
select auth.total as auth_total, ledger.total as ledger_total, missing.total as missing_total
from auth, ledger, missing
where abs(auth.total - (ledger.total + missing.total)) > 0.01
