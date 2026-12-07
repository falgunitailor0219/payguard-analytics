select
    customer_id,
    segment,
    home_state,
    age_band,
    kyc_risk_tier,
    signup_date
from {{ source('raw', 'customers') }}
