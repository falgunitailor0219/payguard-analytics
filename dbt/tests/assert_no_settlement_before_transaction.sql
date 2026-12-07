select txn_id, txn_date, first_settlement_date
from {{ ref('fct_settlement_recon') }}
where first_settlement_date < txn_date
