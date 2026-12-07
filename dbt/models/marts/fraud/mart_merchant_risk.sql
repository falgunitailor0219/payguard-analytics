{#-
    Merchant risk scorecard. Chargeback ratio follows the card-network monitoring
    convention (chargebacks / approved sales count). Card-testing signal = share
    of the merchant's CNP traffic that is sub-$5 and part of a same-card burst.
-#}
with txn as (
    select
        e.merchant_id,
        count(*)                                                              as txn_count,
        count(*) filter (where e.is_approved)                                 as approved_count,
        sum(case when e.is_approved then e.amount else 0 end)                 as approved_amount,
        count(distinct e.card_id)                                             as distinct_cards,
        count(*) filter (where e.amount < 5 and e.is_card_not_present
                         and e.card_small_cnp_count_1h >= 3)                  as card_testing_pattern_txns,
        count(*) filter (where e.is_confirmed_fraud)                          as confirmed_fraud_count,
        sum(case when e.is_confirmed_fraud and e.is_approved then e.amount else 0 end) as fraud_loss_amount
    from {{ ref('int_transactions_enriched') }} e
    group by 1
),

cb as (
    select merchant_id, count(*) as chargeback_count
    from {{ ref('fct_chargebacks') }}
    group by 1
)

select
    m.merchant_id,
    m.merchant_name,
    m.merchant_category,
    m.mcc_risk_group,
    m.merchant_channel,
    m.acquirer,
    t.txn_count,
    t.approved_count,
    t.approved_amount,
    t.distinct_cards,
    t.card_testing_pattern_txns,
    t.confirmed_fraud_count,
    t.fraud_loss_amount,
    coalesce(cb.chargeback_count, 0)                                          as chargeback_count,
    round({{ safe_divide('coalesce(cb.chargeback_count, 0)', 't.approved_count') }}, 4) as chargeback_ratio,
    round({{ safe_divide('t.confirmed_fraud_count', 't.txn_count') }}, 4)    as fraud_rate,
    case
        -- network monitoring programs only apply ratio thresholds above a minimum volume
        when t.card_testing_pattern_txns >= 10
          or (t.approved_count >= {{ var('min_monitoring_volume') }}
              and {{ safe_divide('coalesce(cb.chargeback_count, 0)', 't.approved_count') }} >= 0.009) then 'critical'
        when t.card_testing_pattern_txns >= 3
          or (t.approved_count >= {{ var('min_monitoring_volume') }}
              and {{ safe_divide('coalesce(cb.chargeback_count, 0)', 't.approved_count') }} >= 0.0065) then 'watch'
        else 'normal'
    end                                                                       as monitoring_tier
from {{ ref('dim_merchant') }} m
join txn t using (merchant_id)
left join cb using (merchant_id)
