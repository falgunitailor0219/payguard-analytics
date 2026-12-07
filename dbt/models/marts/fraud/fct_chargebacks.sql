select
    cb.chargeback_id,
    cb.txn_id,
    t.card_id,
    t.merchant_id,
    t.txn_date,
    cb.filed_date,
    cb.filed_date - t.txn_date     as days_to_chargeback,
    cb.chargeback_amount,
    cb.reason_code,
    r.reason_description,
    r.is_fraud_reason,
    cb.chargeback_status
from {{ ref('stg_chargebacks') }} cb
join {{ ref('stg_transactions') }} t using (txn_id)
join {{ ref('chargeback_reason_codes') }} r using (reason_code)
