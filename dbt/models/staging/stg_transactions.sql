select
    txn_id,
    card_id,
    merchant_id,
    txn_ts,
    txn_ts::date                                as txn_date,
    amount,
    upper(currency)                             as currency,
    entry_mode,
    entry_mode in ('card_not_present', 'tokenized_wallet') as is_card_not_present,
    txn_state,
    txn_country,
    device_id,
    rule_score,
    rule_variant,
    auth_status,
    auth_status = 'approved'                    as is_approved,
    decline_reason
from {{ source('raw', 'transactions') }}
