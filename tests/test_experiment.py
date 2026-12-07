import numpy as np
import pandas as pd
import pytest
from scipy import stats

from payguard.experiment import cluster_bootstrap, required_sample_per_arm, srm_check, two_proportion_ztest


def test_ztest_matches_scipy_chi2():
    r = two_proportion_ztest(30, 100, 45, 100)
    chi2 = stats.chi2_contingency([[30, 70], [45, 55]], correction=False)
    assert r.p_value == pytest.approx(chi2.pvalue, rel=1e-6)
    assert r.abs_diff == pytest.approx(0.15)


def test_srm_detects_broken_split():
    assert srm_check(5_000, 5_050) > 0.05
    assert srm_check(5_000, 6_000) < 0.001


def test_required_sample_textbook_value():
    # 10% -> 15%, alpha 0.05, power 0.8: ~686 per arm (standard reference value)
    assert required_sample_per_arm(0.10, 0.15) == pytest.approx(686, abs=5)


def test_bootstrap_ci_covers_true_effect():
    rng = np.random.default_rng(0)
    rows = []
    for variant, p in [("champion", 0.30), ("challenger", 0.50)]:
        for _ in range(1500):
            fraud = rng.integers(0, 3)
            rows.append({"variant": variant, "fraud_txns": fraud, "fraud_caught": rng.binomial(fraud, p),
                         "legit_txns": 20, "false_declines": rng.binomial(20, 0.005),
                         "fraud_loss_amount": 0.0, "approved_amount": 1000.0})
    boot = cluster_bootstrap(pd.DataFrame(rows), n_boot=300)
    lo, hi = boot["detection_rate"].quantile([0.025, 0.975])
    assert lo < 0.20 < hi
