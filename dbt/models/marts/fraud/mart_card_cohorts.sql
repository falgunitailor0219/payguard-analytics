{#- Risk and activity by card issuance cohort (quarter issued). -#}
with card_activity as (
    select
        c.card_id,
        c.issued_quarter,
        c.card_product,
        count(t.txn_id)                                   as txn_count,
        coalesce(sum(t.approved_amount), 0)               as approved_amount,
        count(t.txn_id) filter (where t.is_confirmed_fraud) as fraud_txn_count,
        bool_or(t.is_confirmed_fraud)                     as had_fraud,
        count(distinct date_trunc('month', t.txn_date))   as active_months
    from {{ ref('dim_card') }} c
    left join {{ ref('fct_transactions') }} t
        on t.card_id = c.card_id and t.is_label_mature
    group by 1, 2, 3
)

select
    issued_quarter,
    card_product,
    count(*)                                                    as cards,
    count(*) filter (where txn_count > 0)                       as active_cards,
    round(avg(txn_count), 2)                                    as avg_txns_per_card,
    round(avg(active_months), 2)                                as avg_active_months,
    sum(approved_amount)                                        as approved_amount,
    count(*) filter (where had_fraud)                           as cards_with_fraud,
    round({{ safe_divide('count(*) filter (where had_fraud)', 'count(*) filter (where txn_count > 0)') }}, 4) as card_fraud_incidence
from card_activity
group by 1, 2
