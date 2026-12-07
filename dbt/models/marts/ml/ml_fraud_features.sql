{#- Model-ready feature table. Labels limited to mature transactions. -#}
select
    txn_id,
    txn_date,
    amount,
    is_card_not_present::int                as is_card_not_present,
    is_new_device::int                      as is_new_device,
    is_foreign::int                         as is_foreign,
    is_night::int                           as is_night,
    is_out_of_home_state::int               as is_out_of_home_state,
    is_fallback_entry::int                  as is_fallback_entry,
    card_txn_count_1h,
    card_txn_count_24h,
    card_amount_24h,
    card_small_cnp_count_1h,
    coalesce(minutes_since_prev_txn, 99999) as minutes_since_prev_txn,
    coalesce(amount_to_card_avg_30d, 1)     as amount_to_card_avg_30d,
    card_age_days,
    mcc_risk_group,
    merchant_category,
    card_product,
    kyc_risk_tier,
    rule_score,
    is_confirmed_fraud::int                 as label
from {{ ref('int_transactions_enriched') }}
where is_label_mature
