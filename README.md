# Project 4: Controlled Experiment on a Real Business Lever

**GitHub:** https://github.com/elikhachev82/ab-experiment-analysis

## The business scenario
Does an exception-based alerting dashboard (flags at-risk orders proactively)
improve on-time delivery (OTD) vs. the standard static weekly report? This
extends the real operations dashboard already on the resume into a
next-iteration test of a specific change.

**Design**: cluster-randomized at the production-line level (you can't
randomize individual orders within a line without contaminating both arms),
10 lines to treatment, 10 to control, with each line's pre-period OTD rate
captured as a covariate.

## What was actually built
- **`stats_lib.py`** — a small statistics library built from first
  principles: Welch's t-test, a Student's t-distribution CDF via the
  regularized incomplete beta function (Numerical Recipes' algorithm, since
  scipy isn't installable in this sandbox), multiple linear regression via
  the normal equations solved with Gauss-Jordan elimination, and a
  minimum-detectable-effect calculator. **Validated** against known critical
  values: t=2.228 at df=10 gives p=0.0500 (the textbook value), t=1.96 at
  very high df converges to 0.0500 (matching the normal approximation).
- **`experiment_analysis.py`** — simulates the experiment with a known true
  effect (+4 percentage points) baked in, then runs three analyses on it:
  a naive two-sample t-test, a covariate-adjusted regression (CUPED-style),
  and a minimum-detectable-effect / power check.

## Run it
```
python3 experiment_analysis.py
```

## What the output actually shows (from a real run, seed=42)
```
NAIVE ANALYSIS: t-stat=2.332, df=16.68, p=0.0325 -- significant at 0.05
COVARIATE-ADJUSTED: treatment effect +6.03pp, 69.6% variance reduction vs. naive
POWER CHECK: MDE at n=10/group is 7.58pp, but true simulated effect is only 4pp
             -> flagged as underpowered by the script itself
```
The naive test happened to reach significance in this particular random draw, 
but the power check honestly flags that at n=10/group the study is *underpowered*
to reliably detect an effect the size that was actually simulated. That's
the real lesson of the project — a significant p-value on an underpowered
design is still not something to trust blindly, and the covariate-adjusted
model (which cut residual variance by 70%) is the tool that would let you
actually detect a real effect at this sample size.

