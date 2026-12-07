with bounds as (
    select min(txn_date) - 7 as d0, {{ extract_as_of() }} + 90 as d1
    from {{ ref('stg_transactions') }}
)
select
    to_char(d, 'YYYYMMDD')::int          as date_key,
    d::date                              as calendar_date,
    extract(year from d)::int            as year,
    extract(quarter from d)::int         as quarter,
    extract(month from d)::int           as month,
    to_char(d, 'Mon YYYY')               as month_label,
    date_trunc('month', d)::date         as month_start,
    date_trunc('week', d)::date          as week_start,
    extract(isodow from d)::int          as iso_day_of_week,
    to_char(d, 'Dy')                     as day_name,
    extract(isodow from d) in (6, 7)     as is_weekend
from bounds, generate_series(d0, d1, interval '1 day') as d
