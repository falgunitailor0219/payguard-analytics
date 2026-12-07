select
    card_id,
    customer_id,
    product        as card_product,
    network        as card_network,
    issued_date,
    status         as card_status
from {{ source('raw', 'cards') }}
