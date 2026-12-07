-- Sample-ratio-mismatch guard: the card split between arms must stay within 45-55%.
with arms as (
    select rule_variant as variant, count(distinct card_id) as cards
    from {{ ref('stg_transactions') }}
    where rule_variant in ('champion', 'challenger')
    group by 1
)
select variant, cards
from arms
where cards::numeric / (select sum(cards) from arms) not between 0.45 and 0.55
