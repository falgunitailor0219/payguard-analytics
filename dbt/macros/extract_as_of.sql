{#- The business "as of" date of the current extract. Used for label maturity and
    settlement aging so the models stay deterministic regardless of wall-clock time. -#}
{% macro extract_as_of() -%}
    (select max(extract_as_of) from {{ source('raw', 'load_audit') }})
{%- endmacro %}
