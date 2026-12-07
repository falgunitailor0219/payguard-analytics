{#-
    Champion/challenger fraud-rule experiment. Unit of randomisation = card.
    Only transactions with mature labels are included so fraud outcomes are complete.
-#}
select
    txn_id,
    card_id,
    txn_date,
    rule_variant                as variant,
    amount,
    is_approved,
    is_fraud_rule_decline,
    is_confirmed_fraud,
    fraud_loss_amount,
    is_false_decline,
    approved_amount
from {{ ref('fct_transactions') }}
where rule_variant in ('champion', 'challenger')
  and is_label_mature
