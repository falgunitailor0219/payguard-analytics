select
    merchant_id,
    merchant_name,
    category       as merchant_category,
    mcc,
    channel        as merchant_channel,
    merchant_state,
    merchant_country,
    acquirer,
    onboard_date
from {{ source('raw', 'merchants') }}
