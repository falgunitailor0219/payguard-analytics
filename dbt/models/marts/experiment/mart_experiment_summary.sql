select
    variant,
    count(distinct card_id)                                          as cards,
    count(*)                                                         as txns,
    sum(approved_amount)                                             as approved_amount,
    count(*) filter (where is_confirmed_fraud)                       as fraud_txns,
    count(*) filter (where is_confirmed_fraud and is_fraud_rule_decline) as fraud_caught,
    sum(fraud_loss_amount)                                           as fraud_loss_amount,
    count(*) filter (where not is_confirmed_fraud)                   as legit_txns,
    count(*) filter (where is_false_decline)                         as false_declines,
    round({{ safe_divide('count(*) filter (where is_confirmed_fraud and is_fraud_rule_decline)',
                         'count(*) filter (where is_confirmed_fraud)') }}, 4)    as detection_rate,
    round({{ safe_divide('count(*) filter (where is_false_decline)',
                         'count(*) filter (where not is_confirmed_fraud)') }}, 5) as false_decline_rate,
    round(10000 * {{ safe_divide('sum(fraud_loss_amount)', 'sum(approved_amount)') }}, 2) as fraud_loss_bps
from {{ ref('fct_rule_experiment') }}
group by 1
