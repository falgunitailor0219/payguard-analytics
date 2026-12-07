-- Every approved authorization must land in the reconciliation with a status.
select t.txn_id
from {{ ref('stg_transactions') }} t
left join {{ ref('fct_settlement_recon') }} r using (txn_id)
where t.is_approved and r.txn_id is null
