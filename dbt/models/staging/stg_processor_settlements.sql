select
    settlement_id,
    txn_id,
    acquirer,
    batch_id,
    settlement_date,
    settled_amount,
    interchange_fee
from {{ source('raw', 'processor_settlements') }}
