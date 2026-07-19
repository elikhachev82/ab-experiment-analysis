"""
Minimal statistics library implemented from first principles (no scipy —
it isn't installable in this sandbox, and reimplementing it is itself a
good thing to be able to explain in an interview: it proves you understand
what the library call is actually doing, not just that you can call it).

Implements:
  - Welch's two-sample t-test (unequal variances)
  - Student's t-distribution CDF via the regularized incomplete beta function
    (Numerical Recipes' betacf/betai algorithm)
  - Simple linear regression via the normal equations (for the covariate-
    adjusted / CUPED-style analysis in experiment_analysis.py)
  - Two-sample minimum detectable effect (MDE) under a normal approximation
"""

import math


def mean(xs):
    return sum(xs) / len(xs)


def variance(xs, ddof=1):
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - ddof)


def std(xs, ddof=1):
    return math.sqrt(variance(xs, ddof=ddof))


# ---------------------------------------------------------------------------
# Regularized incomplete beta function (Numerical Recipes 6.4), used to get
# an exact Student's t CDF without scipy.
# ---------------------------------------------------------------------------
def _betacf(a, b, x, max_iter=200, eps=3e-9):
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1e-30:
        d = 1e-30
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betai(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_beta = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    bt = math.exp(ln_beta)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    else:
        return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_cdf(t, df):
    """P(T <= t) for a Student's t distribution with `df` degrees of freedom."""
    x = df / (df + t * t)
    p = _betai(df / 2.0, 0.5, x)
    if t >= 0:
        return 1.0 - 0.5 * p
    else:
        return 0.5 * p


def t_sf(t, df):
    """Survival function P(T > t) — one minus the CDF."""
    return 1.0 - t_cdf(t, df)


def welch_t_test(sample_a, sample_b):
    """
    Welch's two-sample t-test (does NOT assume equal variances —
    the safer default vs. Student's pooled t-test).

    Returns a dict with the test statistic, degrees of freedom (Welch-
    Satterthwaite), and a two-sided p-value.
    """
    n_a, n_b = len(sample_a), len(sample_b)
    mean_a, mean_b = mean(sample_a), mean(sample_b)
    var_a, var_b = variance(sample_a), variance(sample_b)

    se = math.sqrt(var_a / n_a + var_b / n_b)
    t_stat = (mean_a - mean_b) / se

    # Welch-Satterthwaite degrees of freedom
    df = (var_a / n_a + var_b / n_b) ** 2 / (
        (var_a / n_a) ** 2 / (n_a - 1) + (var_b / n_b) ** 2 / (n_b - 1)
    )

    p_two_sided = 2 * t_sf(abs(t_stat), df)

    return {
        "mean_a": mean_a,
        "mean_b": mean_b,
        "diff": mean_a - mean_b,
        "se": se,
        "t_stat": t_stat,
        "df": df,
        "p_value": p_two_sided,
    }


def ols_simple(y, x):
    """
    Simple linear regression y = b0 + b1*x via the normal equations
    (closed-form, no iterative solver needed for one predictor).
    Returns intercept, slope, and residuals.
    """
    n = len(y)
    x_mean, y_mean = mean(x), mean(y)
    sxy = sum((xi - x_mean) * (yi - y_mean) for xi, yi in zip(x, y))
    sxx = sum((xi - x_mean) ** 2 for xi in x)
    b1 = sxy / sxx
    b0 = y_mean - b1 * x_mean
    residuals = [yi - (b0 + b1 * xi) for xi, yi in zip(x, y)]
    return {"intercept": b0, "slope": b1, "residuals": residuals}


def ols_multiple(y, X):
    """
    Multiple linear regression via the normal equations: beta = (X'X)^-1 X'y
    X is a list of rows, each row a list of predictor values (no intercept
    column needed -- one is added automatically).
    Implemented with plain nested lists (no numpy dependency) using
    Gauss-Jordan elimination for the matrix inverse -- small matrices only
    (fine for the 2-3 predictor case used here).
    """
    n = len(y)
    # Add intercept column
    X_design = [[1.0] + list(row) for row in X]
    k = len(X_design[0])

    # X'X
    XtX = [[sum(X_design[i][a] * X_design[i][b] for i in range(n))
             for b in range(k)] for a in range(k)]
    # X'y
    Xty = [sum(X_design[i][a] * y[i] for i in range(n)) for a in range(k)]

    # Solve XtX * beta = Xty via Gauss-Jordan elimination
    aug = [row[:] + [Xty[i]] for i, row in enumerate(XtX)]
    for col in range(k):
        pivot_row = max(range(col, k), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        aug[col] = [v / pivot for v in aug[col]]
        for r in range(k):
            if r != col:
                factor = aug[r][col]
                aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(k + 1)]

    beta = [aug[i][k] for i in range(k)]
    fitted = [sum(beta[j] * X_design[i][j] for j in range(k)) for i in range(n)]
    residuals = [y[i] - fitted[i] for i in range(n)]
    return {"intercept": beta[0], "coefficients": beta[1:], "residuals": residuals}


def z_for_confidence(two_sided_alpha=0.05):
    """
    Standard normal quantiles for common confidence levels, hardcoded
    (avoids needing scipy.stats.norm.ppf for the couple of values this
    project needs).
    """
    lookup = {0.05: 1.959964, 0.10: 1.644854, 0.01: 2.575829}
    return lookup[two_sided_alpha]


def z_for_power(power=0.8):
    lookup = {0.8: 0.841621, 0.9: 1.281552, 0.95: 1.644854}
    return lookup[power]


def minimum_detectable_effect(sigma, n_per_group, alpha=0.05, power=0.8):
    """
    MDE for a two-sample comparison of means under a normal approximation:
        MDE = (z_(alpha/2) + z_power) * sigma * sqrt(2/n)
    """
    z_a = z_for_confidence(alpha)
    z_b = z_for_power(power)
    return (z_a + z_b) * sigma * math.sqrt(2.0 / n_per_group)
