# Fraud rule experiment readout: champion vs challenger

**Decision: EXTEND TEST: challenger trends better but the test is underpowered (97 of ~160 fraud cases per arm needed)**

Randomisation unit: card (50/50 hash split). Analysis window: label-mature transactions only.
Cards per arm: champion 2,596, challenger 2,572
(SRM chi-square p = 0.738).

| metric | champion | challenger | diff | 95% CI (card-level bootstrap) | p |
|---|---|---|---|---|---|
| detection_rate | 28.33% | 43.30% | 14.97% | [-2.59%, 30.25%] | 0.092 |
| false_decline_rate | 0.59% | 0.66% | 0.06% | [-0.08%, 0.21%] | 0.342 |
| fraud_loss_bps | 44.2 bps | 33.9 bps | -10.2 bps | [-41.6 bps, 21.4 bps] | 0.523 |

**Power.** 97 confirmed fraud transactions per arm were observed;
about 160 per arm are needed to detect the observed detection lift
with 80% power at alpha = 0.05 (roughly 51 more days at current volume).

Guardrail: the challenger may add at most 0.2 percentage points of false declines.

Naive transaction-level z-tests are stored in `experiment_results.json` for comparison;
they ignore within-card correlation and give intervals that are too narrow.
Numbers come from synthetic data.
