select
    m.merchant_id,
    m.merchant_name,
    m.merchant_category,
    m.mcc,
    r.mcc_description,
    coalesce(r.risk_group, 'unknown') as mcc_risk_group,
    m.merchant_channel,
    m.merchant_state,
    m.merchant_country,
    m.acquirer,
    m.onboard_date
from {{ ref('stg_merchants') }} m
left join {{ ref('mcc_codes') }} r using (mcc)
