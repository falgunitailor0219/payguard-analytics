select
    chargeback_id,
    txn_id,
    chargeback_amount,
    filed_date,
    reason_code,
    status as chargeback_status
from {{ source('raw', 'chargebacks') }}
