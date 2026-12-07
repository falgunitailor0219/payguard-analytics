# User stories & acceptance criteria

Epics map to BRD requirements. Acceptance criteria use Given/When/Then and are
traced to automated checks where possible (see [UAT test cases](uat_test_cases.md)).

## Epic 1: Fraud performance reporting (BR-01, BR-02)

**US-101.** As the **Head of Card Fraud**, I want daily fraud loss in basis points by channel
so that I can see whether losses are moving before month-end.

* Given label-mature transactions, when I view the overview, then fraud loss bps = fraud loss $ ÷ approved $ × 10,000.
* Given a day inside the maturity window, when it appears on the trend, then it is visually marked as immature.
* Story points: 5

**US-102.** As a **fraud strategy analyst**, I want fraud split by typology (card testing, ATO,
counterfeit, lost/stolen) so that I can target rules at the biggest loss driver.

* Given confirmed fraud, when I open Fraud trends, then I see loss and rule catch rate per typology.
* Story points: 3

## Epic 2: Settlement reconciliation (BR-03, BR-04, BR-10)

**US-201.** As a **settlement operations analyst**, I want every approved transaction
matched to the ledger and processor file automatically so that I only review real breaks.

* Given an approved transaction with one settlement of the same amount within T+3, then status = `matched`.
* Given no settlement after T+3, then status = `missing_in_processor`; within T+3 it is `in_transit` (not an exception).
* Given two settlements for one transaction, then status = `duplicate_settlement`.
* Given settled amount differs from the ledger by more than $0.01, then status = `amount_mismatch`.
* Story points: 8

**US-202.** As a **settlement operations lead**, I want a prioritised exception queue with aging
and a recommended action so that the team works on the highest exposure first.

* Given a missing or duplicate settlement ≥ $500, or a mismatch ≥ $25, then priority = P1.
* Every exception has a non-null next action.
* Story points: 5

**US-203.** As **controllership**, I want a daily control total proving ledger + missing-in-ledger
exceptions equals approved authorizations so that month-end sign-off is evidence-based.

* The pipeline fails if the control total is off by more than $0.01.
* Story points: 3

## Epic 3: Merchant monitoring (BR-05)

**US-301.** As a **fraud strategy analyst**, I want merchants tiered by chargeback ratio and
card-testing activity so that I can escalate before the network fines us.

* Given ≥ 100 approved transactions and chargeback ratio ≥ 0.9%, then tier = critical; ≥ 0.65% → watch.
* Given ≥ 10 sub-$5 CNP transactions in same-card bursts, then tier = critical.
* Story points: 5

## Epic 4: Strategy experimentation (BR-06)

**US-401.** As the **Head of Card Fraud**, I want the challenger rule's impact measured
with confidence intervals and a false-decline guardrail so that I can make a ship decision.

* Assignment is by card (50/50) and an SRM check fails the readout if p < 0.001.
* Readout shows detection rate, false-decline rate and loss bps per arm with 95% CIs.
* Decision rule: ship only if detection lift CI > 0 and false-decline increase CI upper bound < 0.2 pp;
  if underpowered, recommend extension with the sample size needed.
* Story points: 8

## Epic 5: Fraud model (BR-07)

**US-501.** As a **fraud strategy analyst**, I want a model scored daily and benchmarked against
the rules at the same alert volume so that I can justify moving to model-based alerting.

* Out-of-time evaluation; metrics include PR-AUC and recall/precision at 0.5%, 1% and 2% alert rates.
* Threshold chosen on a validation month to maximise net savings (fraud $ caught − $12 per alert).
* Story points: 8

## Epic 6: Platform & governance (BR-08, BR-09)

**US-601.** As a **data engineer**, I want dbt tests to gate downstream tasks so that bad data never reaches the dashboard.
**US-602.** As **compliance**, I want acquirer-level row-level security in Power BI.
