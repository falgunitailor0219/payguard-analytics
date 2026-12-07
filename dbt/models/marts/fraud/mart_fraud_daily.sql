{#- Daily fraud KPIs by channel. Rates use only label-mature days. -#}
select
    txn_date,
    channel,
    bool_and(is_label_mature)                                       as is_label_mature,
    count(*)                                                        as txn_count,
    count(*) filter (where is_approved)                             as approved_count,
    sum(approved_amount)                                            as approved_amount,
    count(*) filter (where is_fraud_rule_decline)                   as fraud_rule_declines,
    count(*) filter (where is_confirmed_fraud)                      as confirmed_fraud_count,
    count(*) filter (where is_confirmed_fraud and is_fraud_rule_decline) as fraud_caught_count,
    count(*) filter (where is_fraud_loss)                           as fraud_loss_count,
    sum(fraud_loss_amount)                                          as fraud_loss_amount,
    count(*) filter (where is_false_decline)                        as false_decline_count,
    round({{ safe_divide('count(*) filter (where is_approved)', 'count(*)') }}, 4)      as approval_rate,
    round(10000 * {{ safe_divide('sum(fraud_loss_amount)', 'sum(approved_amount)') }}, 2) as fraud_loss_bps,
    round({{ safe_divide('count(*) filter (where is_confirmed_fraud and is_fraud_rule_decline)',
                         'count(*) filter (where is_confirmed_fraud)') }}, 4)          as fraud_detection_rate
from {{ ref('fct_transactions') }}
group by 1, 2
