{#-
    Three-way match between the authorization log (approved txns), the internal
    ledger and the processors' settlement files. Every approved transaction and
    every orphan settlement gets exactly one recon_status.
-#}
with approved as (
    select t.txn_id, t.txn_date, t.amount as auth_amount, m.acquirer
    from {{ ref('stg_transactions') }} t
    join {{ ref('stg_merchants') }} m using (merchant_id)
    where t.is_approved
),

ledger as (
    select txn_id, min(posted_date) as posted_date, sum(ledger_amount) as ledger_amount
    from {{ ref('stg_ledger_entries') }}
    group by txn_id
),

processor as (
    select
        txn_id,
        count(*)               as settlement_count,
        sum(settled_amount)    as settled_amount_total,
        max(settled_amount)    as settled_amount_single,
        min(settlement_date)   as first_settlement_date,
        sum(interchange_fee)   as interchange_fee,
        min(batch_id)          as batch_id
    from {{ ref('stg_processor_settlements') }}
    group by txn_id
),

joined as (
    select
        coalesce(a.txn_id, p.txn_id)                          as txn_id,
        a.txn_date,
        a.acquirer,
        a.auth_amount,
        l.ledger_amount,
        l.posted_date,
        p.settlement_count,
        p.settled_amount_total,
        p.settled_amount_single,
        p.first_settlement_date,
        p.interchange_fee,
        p.batch_id,
        p.first_settlement_date - a.txn_date                  as settlement_lag_days,
        {{ extract_as_of() }} - a.txn_date                    as days_since_txn
    from approved a
    full outer join processor p on p.txn_id = a.txn_id
    left join ledger l on l.txn_id = coalesce(a.txn_id, p.txn_id)
)

select
    *,
    case
        when auth_amount is null                                   then 'orphan_settlement'
        when ledger_amount is null and settlement_count is not null then 'missing_in_ledger'
        when settlement_count is null and days_since_txn > {{ var('settlement_sla_days') }}
                                                                   then 'missing_in_processor'
        when settlement_count is null                              then 'in_transit'
        when settlement_count > 1                                  then 'duplicate_settlement'
        when abs(settled_amount_single - ledger_amount) > {{ var('amount_tolerance') }}
                                                                   then 'amount_mismatch'
        when settlement_lag_days > {{ var('settlement_sla_days') }} then 'late_settlement'
        else 'matched'
    end as recon_status,
    coalesce(settled_amount_total, 0) - coalesce(ledger_amount, auth_amount, 0) as variance_amount
from joined
