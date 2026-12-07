select
    txn_date,
    acquirer,
    count(*)                                                    as approved_txns,
    sum(ledger_amount)                                          as ledger_amount,
    sum(settled_amount_total)                                   as settled_amount,
    sum(interchange_fee)                                        as interchange_fees,
    sum(variance_amount)                                        as net_variance,
    count(*) filter (where recon_status = 'matched')            as matched_txns,
    count(*) filter (where is_exception)                        as exception_txns,
    round({{ safe_divide("count(*) filter (where recon_status = 'matched')", 'count(*)') }}, 4) as auto_match_rate
from {{ ref('fct_settlement_recon') }}
where txn_date is not null
group by 1, 2
