select
    customer_id,
    segment,
    home_state,
    age_band,
    kyc_risk_tier,
    signup_date,
    date_trunc('quarter', signup_date)::date as signup_quarter
from {{ ref('stg_customers') }}
