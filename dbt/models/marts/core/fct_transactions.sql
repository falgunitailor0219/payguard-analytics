{{ config(indexes=[{'columns': ['txn_date']}, {'columns': ['card_id']}, {'columns': ['merchant_id']}]) }}

select
    e.txn_id,
    to_char(e.txn_date, 'YYYYMMDD')::int                 as date_key,
    e.txn_ts,
    e.txn_date,
    e.card_id,
    e.customer_id,
    e.merchant_id,
    e.amount,
    case when e.is_approved then e.amount else 0 end      as approved_amount,
    e.entry_mode,
    case when e.is_card_not_present then 'card_not_present' else 'card_present' end as channel,
    e.txn_country,
    e.rule_score,
    e.rule_variant,
    e.auth_status,
    e.decline_reason,
    e.is_approved,
    e.decline_reason = 'fraud_rule'                       as is_fraud_rule_decline,
    e.is_confirmed_fraud,
    e.fraud_type,
    e.is_confirmed_fraud and e.is_approved                as is_fraud_loss,
    case when e.is_confirmed_fraud and e.is_approved then e.amount else 0 end as fraud_loss_amount,
    -- a fraud-rule decline on a transaction that was never confirmed as fraud
    e.decline_reason = 'fraud_rule' and not e.is_confirmed_fraud as is_false_decline,
    e.has_chargeback,
    e.is_label_mature
from {{ ref('int_transactions_enriched') }} e
