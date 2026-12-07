"""Champion vs challenger fraud-rule experiment readout.

Randomisation unit is the card, but outcomes are measured per transaction, so
naive per-transaction tests understate variance. This module therefore uses a
**card-level cluster bootstrap** for confidence intervals, alongside the classic
two-proportion z-test for reference, plus a sample-ratio-mismatch (SRM) check.

Usage:
    python -m payguard.experiment --report-dir reports
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from payguard.db import engine


@dataclass
class ProportionTest:
    metric: str
    control: float
    treatment: float
    abs_diff: float
    rel_diff: float
    z: float
    p_value: float


def two_proportion_ztest(x1: int, n1: int, x2: int, n2: int, metric: str = "") -> ProportionTest:
    """Pooled two-sided z-test for p2 - p1 (1 = control, 2 = treatment)."""
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se = np.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se if se > 0 else 0.0
    p = 2 * (1 - stats.norm.cdf(abs(z)))
    return ProportionTest(metric, p1, p2, p2 - p1, (p2 - p1) / p1 if p1 else np.nan, float(z), float(p))


def srm_check(n_control: int, n_treatment: int, expected_split: float = 0.5) -> float:
    """Chi-square p-value for sample-ratio mismatch. p < 0.001 means the split is broken."""
    total = n_control + n_treatment
    expected = [total * (1 - expected_split), total * expected_split]
    return float(stats.chisquare([n_control, n_treatment], f_exp=expected).pvalue)


def required_sample_per_arm(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Observations per arm needed to detect p1 -> p2 with a two-sided two-proportion test."""
    if p1 == p2:
        return 0
    z_a, z_b = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    p_bar = (p1 + p2) / 2
    n = ((z_a * np.sqrt(2 * p_bar * (1 - p_bar)) + z_b * np.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
         / (p2 - p1) ** 2)
    return int(np.ceil(n))


def _arm_metrics(card_agg: pd.DataFrame) -> dict[str, float]:
    s = card_agg.sum()
    return {
        "detection_rate": s["fraud_caught"] / max(1, s["fraud_txns"]),
        "false_decline_rate": s["false_declines"] / max(1, s["legit_txns"]),
        "fraud_loss_bps": 1e4 * s["fraud_loss_amount"] / max(1e-9, s["approved_amount"]),
    }


def cluster_bootstrap(card_agg: pd.DataFrame, n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Resample cards (with replacement) within each arm; returns the diff (challenger - champion)."""
    rng = np.random.default_rng(seed)
    arms = {v: g.drop(columns="variant").to_numpy() for v, g in card_agg.groupby("variant")}
    cols = [c for c in card_agg.columns if c != "variant"]
    out = []
    for _ in range(n_boot):
        res = {}
        for v, arr in arms.items():
            sample = arr[rng.integers(0, len(arr), len(arr))]
            res[v] = _arm_metrics(pd.DataFrame(sample, columns=cols))
        out.append({k: res["challenger"][k] - res["champion"][k] for k in res["champion"]})
    return pd.DataFrame(out)


def card_days(_card: pd.DataFrame) -> int:
    """Length of the analysed window in days (stored on the frame by load_card_level)."""
    return int(_card.attrs.get("window_days", 0))


def load_card_level() -> pd.DataFrame:
    sql = """
        select
            variant,
            card_id,
            count(*) filter (where is_confirmed_fraud)                          as fraud_txns,
            count(*) filter (where is_confirmed_fraud and is_fraud_rule_decline) as fraud_caught,
            count(*) filter (where not is_confirmed_fraud)                      as legit_txns,
            count(*) filter (where is_false_decline)                            as false_declines,
            sum(fraud_loss_amount)                                              as fraud_loss_amount,
            sum(approved_amount)                                                as approved_amount
        from marts.fct_rule_experiment
        group by 1, 2
    """
    df = pd.read_sql(sql, engine())
    window = pd.read_sql("select max(txn_date) - min(txn_date) + 1 as d from marts.fct_rule_experiment", engine())
    num = [c for c in df.columns if c not in ("variant", "card_id")]
    df[num] = df[num].astype(float)
    out = df.drop(columns="card_id")
    out.attrs["window_days"] = int(window["d"].iloc[0])
    return out


def run(report_dir: Path, n_boot: int = 2000) -> dict:
    card = load_card_level()
    totals = card.groupby("variant").sum()
    counts = card.groupby("variant").size()
    c, t = totals.loc["champion"], totals.loc["challenger"]

    srm_p = srm_check(int(counts["champion"]), int(counts["challenger"]))
    z_detection = two_proportion_ztest(int(c.fraud_caught), int(c.fraud_txns),
                                       int(t.fraud_caught), int(t.fraud_txns), "detection_rate")
    z_false = two_proportion_ztest(int(c.false_declines), int(c.legit_txns),
                                   int(t.false_declines), int(t.legit_txns), "false_decline_rate")

    point = {v: _arm_metrics(card[card.variant == v].drop(columns="variant"))
             for v in ("champion", "challenger")}
    boot = cluster_bootstrap(card, n_boot=n_boot)
    ci = {m: {"diff": point["challenger"][m] - point["champion"][m],
              "ci_low": float(boot[m].quantile(0.025)), "ci_high": float(boot[m].quantile(0.975)),
              "p_two_sided": float(2 * min((boot[m] <= 0).mean(), (boot[m] >= 0).mean()))}
          for m in boot.columns}

    detection_up = ci["detection_rate"]["ci_low"] > 0
    loss_down = ci["fraud_loss_bps"]["ci_high"] < 0
    friction_ok = ci["false_decline_rate"]["ci_high"] < 0.002   # guardrail: < +0.2pp false declines
    if srm_p < 0.001:
        decision = "INVALID: sample ratio mismatch, fix assignment before reading results"
    elif detection_up and friction_ok:
        decision = "SHIP challenger: detection improves and the false-decline guardrail holds"
    elif detection_up:
        decision = "ITERATE: detection improves but the false-decline guardrail is breached"
    else:
        decision = "KEEP champion: no significant detection improvement"

    # power: how many fraud transactions per arm to confirm the observed detection lift?
    needed = required_sample_per_arm(point["champion"]["detection_rate"], point["challenger"]["detection_rate"])
    fraud_per_arm = float(min(c.fraud_txns, t.fraud_txns))
    power_note = {
        "fraud_txns_per_arm_observed": int(fraud_per_arm),
        "fraud_txns_per_arm_needed_80pct_power": needed,
        "extra_days_needed_estimate": (int(np.ceil((needed / fraud_per_arm - 1) * card_days(card))) if
                                       fraud_per_arm and needed > fraud_per_arm else 0),
    }
    if decision.startswith("KEEP") and needed > fraud_per_arm:
        decision = ("EXTEND TEST: challenger trends better but the test is underpowered "
                    f"({int(fraud_per_arm)} of ~{needed} fraud cases per arm needed)")

    summary = {
        "cards": counts.to_dict(),
        "power": power_note,
        "srm_p_value": srm_p,
        "point_estimates": point,
        "cluster_bootstrap_ci": ci,
        "naive_ztests": [z_detection.__dict__, z_false.__dict__],
        "fraud_loss_reduced_significantly": bool(loss_down),
        "decision": decision,
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "experiment_results.json").write_text(json.dumps(summary, indent=2, default=float))
    (report_dir / "experiment_readout.md").write_text(render_markdown(summary))
    return summary


def _fmt(metric: str, v: float) -> str:
    return f"{v:.1f} bps" if metric == "fraud_loss_bps" else f"{v:.2%}"


def render_markdown(s: dict) -> str:
    pe, ci = s["point_estimates"], s["cluster_bootstrap_ci"]
    rows = "\n".join(
        f"| {m} | {_fmt(m, pe['champion'][m])} | {_fmt(m, pe['challenger'][m])} | "
        f"{_fmt(m, ci[m]['diff'])} | [{_fmt(m, ci[m]['ci_low'])}, {_fmt(m, ci[m]['ci_high'])}] | "
        f"{ci[m]['p_two_sided']:.3f} |"
        for m in ci)
    return f"""# Fraud rule experiment readout: champion vs challenger

**Decision: {s['decision']}**

Randomisation unit: card (50/50 hash split). Analysis window: label-mature transactions only.
Cards per arm: champion {s['cards']['champion']:,}, challenger {s['cards']['challenger']:,}
(SRM chi-square p = {s['srm_p_value']:.3f}).

| metric | champion | challenger | diff | 95% CI (card-level bootstrap) | p |
|---|---|---|---|---|---|
{rows}

**Power.** {s['power']['fraud_txns_per_arm_observed']} confirmed fraud transactions per arm were observed;
about {s['power']['fraud_txns_per_arm_needed_80pct_power']} per arm are needed to detect the observed detection lift
with 80% power at alpha = 0.05 (roughly {s['power']['extra_days_needed_estimate']} more days at current volume).

Guardrail: the challenger may add at most 0.2 percentage points of false declines.

Naive transaction-level z-tests are stored in `experiment_results.json` for comparison;
they ignore within-card correlation and give intervals that are too narrow.
Numbers come from synthetic data.
"""


def main(argv=None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--report-dir", type=Path, default=Path("reports"))
    p.add_argument("--n-boot", type=int, default=2000)
    a = p.parse_args(argv)
    s = run(a.report_dir, a.n_boot)
    print(s["decision"])


if __name__ == "__main__":
    main()
