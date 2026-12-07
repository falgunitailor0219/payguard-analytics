select
    txn_id,
    txn_date,
    acquirer,
    batch_id,
    auth_amount,
    ledger_amount,
    settled_amount_total,
    settlement_count,
    first_settlement_date,
    settlement_lag_days,
    interchange_fee,
    recon_status,
    recon_status not in ('matched', 'in_transit') as is_exception,
    variance_amount
from {{ ref('int_settlement_recon') }}
