"""Expectativa, incerteza e correção por múltiplas tentativas."""
import math
from statistics import NormalDist
import numpy as np
import pandas as pd
N = NormalDist()


def trade_stats(trades, seed=7, n_boot=4000):
    """trades: DataFrame com entry_date e r (resultado líquido em múltiplos do risco).
    IC por bootstrap de MESES inteiros, pois operações simultâneas são correlacionadas."""
    if len(trades) == 0: return {"n": 0}
    r = trades.r.to_numpy(); w, l = r[r > 0], r[r <= 0]
    g = trades.groupby(trades.entry_date.dt.to_period("M")).r.agg(["sum", "count"]).to_numpy(float)
    idx = np.random.default_rng(seed).integers(0, len(g), (n_boot, len(g)))
    b = g[idx].sum(axis=1); means = b[:, 0] / b[:, 1]
    p = len(w) / len(r)
    return {"n": len(r), "win_rate": p, "avg_win_r": w.mean() if len(w) else 0., "avg_loss_r": -l.mean() if len(l) else 0.,
            "expectancy_r": r.mean(), "ci_low": np.quantile(means, .025), "ci_high": np.quantile(means, .975),
            "profit_factor": w.sum() / -l.sum() if l.sum() < 0 else math.inf, "months": len(g)}


def perf(eq):
    ret = eq.pct_change().dropna(); yrs = len(ret) / 252
    dd = eq / eq.cummax() - 1; sd = ret.std()
    return {"total_return": eq.iloc[-1] / eq.iloc[0] - 1, "cagr": (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1,
            "vol": sd * 252 ** .5, "sharpe": ret.mean() / sd * 252 ** .5 if sd > 0 else 0., "max_drawdown": dd.min()}


def deflated_sharpe(ret, trial_sharpes_daily, n_trials):
    """Probabilidade de o Sharpe verdadeiro superar o máximo esperado por sorte em n_trials tentativas."""
    ret = pd.Series(ret).dropna(); sr = ret.mean() / ret.std() if ret.std() > 0 else 0.
    g = 0.5772156649
    sr0 = np.std(trial_sharpes_daily, ddof=1) * ((1 - g) * N.inv_cdf(1 - 1 / n_trials) + g * N.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = 1 - ret.skew() * sr + (ret.kurt() + 2) / 4 * sr ** 2
    return N.cdf((sr - sr0) * math.sqrt(len(ret) - 1) / math.sqrt(max(den, 1e-9)))
