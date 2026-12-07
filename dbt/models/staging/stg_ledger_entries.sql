select
    entry_id,
    txn_id,
    posted_date,
    gl_account,
    amount as ledger_amount
from {{ source('raw', 'ledger_entries') }}
