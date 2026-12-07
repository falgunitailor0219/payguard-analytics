{#-
    Exception work queue for the settlements operations team. Priority follows
    the triage runbook in docs/process_maps.md: money-at-risk first, then age.
-#}
with exceptions as (
    select
        r.*,
        {{ extract_as_of() }} - coalesce(r.txn_date, r.first_settlement_date) as age_days,
        abs(coalesce(r.variance_amount, 0))                                    as abs_variance,
        coalesce(r.ledger_amount, r.auth_amount, r.settled_amount_total)       as exposure_amount
    from {{ ref('fct_settlement_recon') }} r
    where r.is_exception
)

select
    txn_id,
    txn_date,
    acquirer,
    batch_id,
    recon_status                                  as exception_type,
    auth_amount,
    ledger_amount,
    settled_amount_total,
    variance_amount,
    exposure_amount,
    age_days,
    case
        when age_days <= 3  then '0-3d'
        when age_days <= 7  then '4-7d'
        when age_days <= 30 then '8-30d'
        else '30d+'
    end                                           as aging_bucket,
    case
        when recon_status in ('missing_in_processor', 'duplicate_settlement') and exposure_amount >= 500 then 'P1'
        when recon_status = 'amount_mismatch' and abs_variance >= 25                               then 'P1'
        when recon_status in ('missing_in_processor', 'missing_in_ledger', 'duplicate_settlement',
                              'amount_mismatch', 'orphan_settlement')                              then 'P2'
        else 'P3'
    end                                           as priority,
    case recon_status
        when 'missing_in_processor' then 'Raise missing-settlement inquiry with acquirer'
        when 'duplicate_settlement' then 'Request reversal of duplicate settlement'
        when 'amount_mismatch'      then 'Compare auth vs clearing amount; check FX / partial capture'
        when 'missing_in_ledger'    then 'Post manual GL entry after finance approval'
        when 'late_settlement'      then 'Log SLA breach against acquirer scorecard'
        when 'orphan_settlement'    then 'Investigate settlement without matching authorization'
    end                                           as next_action
from exceptions
