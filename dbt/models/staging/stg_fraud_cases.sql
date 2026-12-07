select
    case_id,
    txn_id,
    source        as case_source,
    confirmed_date,
    fraud_type
from {{ source('raw', 'fraud_cases') }}
