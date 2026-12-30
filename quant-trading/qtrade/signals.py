"""Indicadores, regime e setups. Tudo em t usa apenas barras fechadas até t."""
import numpy as np
import pandas as pd

SETUPS = ("pullback", "breakout", "rsi_recovery")
MAX_HOLD = 40


def ema(s, n): return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 * up / (up + dn).where((up + dn) > 0)


def atr(df, n=14):
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def session_vwap(h1):
    tp = (h1.high + h1.low + h1.close) / 3
    day = h1.index.tz_convert("America/New_York").normalize()
    return (tp * h1.volume).groupby(day).cumsum() / h1.volume.groupby(day).cumsum()


def features(df):
    f = pd.DataFrame(index=df.index); c = df.close
    for n in (9, 21, 50, 200): f[f"ema{n}"] = ema(c, n)
    f["rsi"] = rsi(c); f["atr"] = atr(df); f["atrp"] = f.atr / c
    m = ema(c, 12) - ema(c, 26); f["macd_hist"] = m - ema(m, 9)
    f["relvol"] = df.volume / df.volume.shift().rolling(20).mean()
    tp = (df.high + df.low + c) / 3                      # VWAP móvel de 20 dias (a de sessão exige intradiário)
    f["vwap20"] = (tp * df.volume).rolling(20).sum() / df.volume.rolling(20).sum()
    f["resistance55"] = df.high.shift().rolling(55).max()
    f["support20"] = df.low.shift().rolling(20).min()
    f["atr_rank"] = f.atrp.rolling(252).rank(pct=True)
    f["dollar_vol"] = (c * df.volume).rolling(20).mean()
    gap = (f.ema50 - f.ema200) / f.atr
    up = (gap > 1) & (f.ema50 > f.ema50.shift(20)) & (c > f.ema200)
    down = (gap < -1) & (f.ema50 < f.ema50.shift(20)) & (c < f.ema200)
    f["regime"] = np.select([f.atr_rank.isna() | f.ema200.isna(), f.atr_rank > .9, up, down, gap.abs() <= 1],
                            ["incerto", "alta_vol", "alta", "baixa", "lateral"], "incerto")
    return f


def raw_setup(df, f, name):
    c = df.close
    if name == "pullback": s = (c > f.ema21) & (c.shift() <= f.ema21.shift())
    elif name == "breakout": s = (c > f.resistance55) & (f.relvol >= 1.2)
    elif name == "rsi_recovery": s = (f.rsi > 40) & (f.rsi.shift() <= 40)
    else: raise KeyError(name)
    return s.fillna(False)


def signal(df, f, name): return raw_setup(df, f, name) & (f.regime == "alta")


MODEL_FEATURES = ("trend", "mom9", "rsi", "macd", "relvol", "vwap", "atr_rank", "room")


def model_matrix(df, f):
    c, a = df.close, f.atr
    return pd.DataFrame({"trend": (f.ema50 - f.ema200) / a, "mom9": (c - f.ema9) / a, "rsi": f.rsi,
                         "macd": f.macd_hist / a, "relvol": np.log(f.relvol.clip(lower=.05)), "vwap": (c - f.vwap20) / a,
                         "atr_rank": f.atr_rank, "room": (f.resistance55 - c) / a})
