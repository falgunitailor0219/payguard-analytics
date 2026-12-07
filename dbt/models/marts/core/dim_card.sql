select
    c.card_id,
    c.customer_id,
    c.card_product,
    c.card_network,
    c.issued_date,
    date_trunc('quarter', c.issued_date)::date as issued_quarter,
    c.card_status
from {{ ref('stg_cards') }} c
