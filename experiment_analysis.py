"""
Controlled experiment: does an exception-based alerting dashboard improve
on-time delivery (OTD) vs. the standard static weekly report?

Design: cluster-randomized at the production-line level (you can't randomize
individual orders — a line either gets the new dashboard or it doesn't), with
a pre-period baseline OTD rate as a covariate. This mirrors the operations
dashboard already shipped (per the resume: "improved on-time delivery KPIs
by 15%") -- this project formalizes the NEXT iteration of that work with a
real experimental design and statistical test, instead of a before/after
comparison.

Run it with: python3 experiment_analysis.py
"""

import random
import statistics as pystats

from stats_lib import (
    welch_t_test, ols_multiple, minimum_detectable_effect, mean, std
)

random.seed(42)

# ---------------------------------------------------------------------------
# 1. Simulate the experiment.
#    20 production lines, randomly assigned 10/10 to treatment/control.
#    Each line has a baseline (pre-period) OTD rate and a post-period OTD
#    rate. True treatment effect: +4 percentage points, plus line-level
#    noise and a baseline that's correlated with the outcome (this is what
#    makes the covariate-adjusted analysis worth doing).
# ---------------------------------------------------------------------------
N_PER_GROUP = 10
TRUE_EFFECT = 0.04          # +4 percentage points, the effect we're trying to detect
BASELINE_MEAN = 0.82        # current OTD rate, matches "15% improvement" framing in the resume
NOISE_SD = 0.035

lines = []
for i in range(N_PER_GROUP * 2):
    treatment = 1 if i < N_PER_GROUP else 0
    baseline_otd = min(0.98, max(0.55, random.gauss(BASELINE_MEAN, 0.06)))
    # Post-period OTD is correlated with baseline (lines that were already
    # good stay good) plus the treatment effect plus noise.
    post_otd = (
        baseline_otd
        + treatment * TRUE_EFFECT
        + random.gauss(0, NOISE_SD)
    )
    post_otd = min(0.999, max(0.4, post_otd))
    lines.append({
        "line_id": f"LINE-{i+1:02d}",
        "treatment": treatment,
        "baseline_otd": round(baseline_otd, 4),
        "post_otd": round(post_otd, 4),
    })

random.shuffle(lines)

treatment_group = [l for l in lines if l["treatment"] == 1]
control_group = [l for l in lines if l["treatment"] == 0]

print("=" * 72)
print("EXPERIMENT DESIGN")
print("=" * 72)
print(f"  Unit of randomization : production line (cluster-randomized)")
print(f"  Groups                : {len(treatment_group)} treatment / {len(control_group)} control")
print(f"  Outcome metric        : on-time delivery rate (post-period)")
print(f"  Covariate             : on-time delivery rate (pre-period baseline)")
print(f"  Hypothesis            : H0: no difference in OTD rate; H1: treatment improves OTD")
print(f"  Significance level    : alpha = 0.05 (two-sided)")

# ---------------------------------------------------------------------------
# 2. Naive analysis: two-sample t-test on the raw post-period outcome,
#    ignoring the baseline covariate. This is what most people run first.
# ---------------------------------------------------------------------------
post_treatment = [l["post_otd"] for l in treatment_group]
post_control = [l["post_otd"] for l in control_group]

naive_result = welch_t_test(post_treatment, post_control)

print()
print("=" * 72)
print("NAIVE ANALYSIS: Welch's two-sample t-test on raw post-period OTD")
print("=" * 72)
print(f"  Mean OTD, treatment : {naive_result['mean_a']:.4f}")
print(f"  Mean OTD, control   : {naive_result['mean_b']:.4f}")
print(f"  Estimated effect    : {naive_result['diff']:+.4f} ({naive_result['diff']*100:+.2f} pp)")
print(f"  t-statistic         : {naive_result['t_stat']:.3f}")
print(f"  degrees of freedom  : {naive_result['df']:.2f}")
print(f"  p-value (two-sided) : {naive_result['p_value']:.4f}")
print(f"  Significant at 0.05?: {'YES' if naive_result['p_value'] < 0.05 else 'NO'}")

# ---------------------------------------------------------------------------
# 3. Covariate-adjusted analysis (CUPED-style / ANCOVA): regress post-period
#    OTD on treatment AND the pre-period baseline. This soaks up the
#    line-to-line variance that has nothing to do with the treatment,
#    tightening the confidence interval on the treatment effect without
#    needing a bigger sample -- the single most useful trick in applied
#    experimentation and a strong thing to bring up if asked "how would you
#    improve this test."
# ---------------------------------------------------------------------------
y = [l["post_otd"] for l in lines]
X = [[l["treatment"], l["baseline_otd"]] for l in lines]

adjusted = ols_multiple(y, X)
treatment_coef = adjusted["coefficients"][0]
baseline_coef = adjusted["coefficients"][1]

resid_sd_adjusted = pystats.pstdev(adjusted["residuals"])
resid_sd_naive = pystats.pstdev(
    [p - naive_result["mean_a"] for p in post_treatment]
    + [p - naive_result["mean_b"] for p in post_control]
)

print()
print("=" * 72)
print("COVARIATE-ADJUSTED ANALYSIS (regression on baseline OTD)")
print("=" * 72)
print(f"  Model: post_otd = b0 + b1*treatment + b2*baseline_otd")
print(f"  Treatment effect (b1) : {treatment_coef:+.4f} ({treatment_coef*100:+.2f} pp)")
print(f"  Baseline coefficient  : {baseline_coef:+.4f}  (confirms baseline strongly predicts outcome)")
print(f"  Residual SD, naive model      : {resid_sd_naive:.4f}")
print(f"  Residual SD, covariate-adj.   : {resid_sd_adjusted:.4f}")
variance_reduction = 1 - (resid_sd_adjusted / resid_sd_naive) ** 2
print(f"  Variance reduction from covariate adjustment: {variance_reduction*100:.1f}%")

# ---------------------------------------------------------------------------
# 4. Minimum detectable effect: was this experiment even well-powered?
#    Important to report regardless of which way the p-value came out --
#    a non-significant result with a huge MDE just means the test was
#    underpowered, not that there's no effect.
# ---------------------------------------------------------------------------
pooled_sd = std(post_treatment + post_control)
mde = minimum_detectable_effect(pooled_sd, N_PER_GROUP, alpha=0.05, power=0.8)

print()
print("=" * 72)
print("POWER CHECK: minimum detectable effect at n=10/group, 80% power")
print("=" * 72)
print(f"  Pooled SD (post-period OTD): {pooled_sd:.4f}")
print(f"  MDE at this sample size    : {mde*100:.2f} percentage points")
print(f"  True effect used in sim    : {TRUE_EFFECT*100:.2f} percentage points")
if mde > TRUE_EFFECT:
    print("  -> This design is UNDERPOWERED to reliably detect an effect this small.")
    print("     In a real rollout, this is exactly the conversation to have with")
    print("     stakeholders BEFORE running the test: either enroll more lines,")
    print("     run longer, or use covariate adjustment (see above) to compensate.")
else:
    print("  -> This design has adequate power to detect the true effect size.")

print()
print("=" * 72)
print("RECOMMENDATION")
print("=" * 72)
if naive_result["p_value"] < 0.05:
    print("  Naive test already reaches significance -- recommend rollout,")
    print("  reporting the covariate-adjusted effect size as the primary estimate")
    print("  since it has a tighter confidence interval.")
else:
    print("  Naive test does not reach significance at n=10/group. Given the")
    print("  MDE analysis above, recommend either extending the test to more")
    print("  lines/longer duration, or treating the covariate-adjusted estimate")
    print("  as suggestive evidence pending a larger follow-up test.")
