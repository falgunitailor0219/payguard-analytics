{#-
    One row per authorization with the behavioural features used by both the
    fraud dashboards and the ML model. All window features only look backwards
    in time, so they are safe to use for training without leakage.
-#}
with txns as (
    select * from {{ ref('stg_transactions') }}
),

cards as (
    select c.card_id, c.customer_id, c.issued_date, c.card_product, c.card_network,
           cu.home_state, cu.segment, cu.kyc_risk_tier
    from {{ ref('stg_cards') }} c
    join {{ ref('stg_customers') }} cu using (customer_id)
),

merchants as (
    select m.*, coalesce(r.risk_group, 'unknown') as mcc_risk_group
    from {{ ref('stg_merchants') }} m
    left join {{ ref('mcc_codes') }} r using (mcc)
),

labels as (
    select txn_id, true as is_confirmed_fraud, fraud_type, confirmed_date as fraud_confirmed_date
    from {{ ref('stg_fraud_cases') }}
),

chargebacks as (
    select txn_id,
           bool_or(r.is_fraud_reason) as has_fraud_chargeback,
           count(*)                   as chargeback_count
    from {{ ref('stg_chargebacks') }} cb
    join {{ ref('chargeback_reason_codes') }} r using (reason_code)
    group by txn_id
),

windowed as (
    select
        t.*,
        count(*) over w_1h                                   as card_txn_count_1h,
        count(*) over w_24h                                  as card_txn_count_24h,
        sum(t.amount) over w_24h                             as card_amount_24h,
        avg(t.amount) over w_30d_prior                       as card_avg_amount_30d,
        count(*) filter (where t.amount < 5 and t.is_card_not_present) over w_1h
                                                             as card_small_cnp_count_1h,
        extract(epoch from t.txn_ts - lag(t.txn_ts) over (partition by t.card_id order by t.txn_ts)) / 60.0
                                                             as minutes_since_prev_txn,
        case when t.device_id is null then false
             else row_number() over (partition by t.card_id, t.device_id order by t.txn_ts) = 1
                  and count(t.device_id) over (partition by t.card_id order by t.txn_ts
                                               rows between unbounded preceding and 1 preceding) > 0
        end                                                  as is_new_device
    from txns t
    window
        w_1h        as (partition by t.card_id order by t.txn_ts range between interval '1 hour' preceding and current row),
        w_24h       as (partition by t.card_id order by t.txn_ts range between interval '24 hours' preceding and current row),
        w_30d_prior as (partition by t.card_id order by t.txn_ts range between interval '30 days' preceding and interval '1 second' preceding)
)

select
    w.txn_id,
    w.txn_ts,
    w.txn_date,
    w.card_id,
    c.customer_id,
    w.merchant_id,
    w.amount,
    w.entry_mode,
    w.is_card_not_present,
    w.txn_state,
    w.txn_country,
    w.device_id,
    w.rule_score,
    w.rule_variant,
    w.auth_status,
    w.is_approved,
    w.decline_reason,

    -- reference attributes
    c.card_product,
    c.card_network,
    c.segment                                   as customer_segment,
    c.kyc_risk_tier,
    m.merchant_category,
    m.mcc,
    m.mcc_risk_group,
    m.merchant_channel,
    m.acquirer,

    -- behavioural features
    w.card_txn_count_1h,
    w.card_txn_count_24h,
    w.card_amount_24h,
    w.card_small_cnp_count_1h,
    w.minutes_since_prev_txn,
    round({{ safe_divide('w.amount', 'w.card_avg_amount_30d') }}, 3) as amount_to_card_avg_30d,
    w.is_new_device,
    w.txn_country <> 'US'                                   as is_foreign,
    extract(hour from w.txn_ts) between 0 and 4             as is_night,
    (not w.is_card_not_present and w.txn_state <> c.home_state) as is_out_of_home_state,
    w.entry_mode in ('magstripe', 'manual_key')             as is_fallback_entry,
    (w.txn_date - c.issued_date)                            as card_age_days,

    -- outcomes / labels
    coalesce(l.is_confirmed_fraud, false)       as is_confirmed_fraud,
    l.fraud_type,
    l.fraud_confirmed_date,
    coalesce(cb.chargeback_count, 0) > 0        as has_chargeback,
    coalesce(cb.has_fraud_chargeback, false)    as has_fraud_chargeback,
    -- chargebacks can arrive up to ~75 days later; recent labels are incomplete
    w.txn_date <= {{ extract_as_of() }} - {{ var('label_maturity_days') }} as is_label_mature
from windowed w
join cards c       on c.card_id = w.card_id
join merchants m   on m.merchant_id = w.merchant_id
left join labels l on l.txn_id = w.txn_id
left join chargebacks cb on cb.txn_id = w.txn_id
