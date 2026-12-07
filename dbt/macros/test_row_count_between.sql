{#- Volume anomaly guard: fails when a model's row count drifts outside expected bounds. -#}
{% test row_count_between(model, min_rows, max_rows=none) %}
select count(*) as n
from {{ model }}
having count(*) < {{ min_rows }}
{%- if max_rows is not none %} or count(*) > {{ max_rows }}{% endif %}
{% endtest %}
