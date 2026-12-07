select txn_id
from {{ ref('int_transactions_enriched') }}
where fraud_confirmed_date < txn_date
