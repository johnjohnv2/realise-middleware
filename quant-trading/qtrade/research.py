"""Executa o protocolo de docs/PREREGISTRO.md e grava reports/. Uso: python -m qtrade.research"""
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import numpy as np
import pandas as pd
from . import STRATEGY_VERSION, backtest as B, config, signals as S, stats as T
from .data import load_daily

DEV, VAL, TEST = ("2009-01-01", "2016-12-31"), ("2017-01-01", "2020-12-31"), ("2021-01-01", "2026-12-28")
GRID = [(s, k, r) for s in S.SETUPS for k in (1.5, 2.5, 3.5) for r in (2.5, 4.0)]
CFG = config.load(); D = F = None


def init():
    global D, F
    D = load_daily(config.ROOT / "data", list(CFG["universe"])); F = {s: S.features(d) for s, d in D.items()}


def trades(g, per, costs=None, mult=1, data=None, sigs=None, feats=None):
    s, k, r = g; data = data or D; feats = feats or F; costs = costs or CFG["costs"]
    x = [B.simulate_trades(a, d, feats[a].atr, sigs[a] if sigs else S.signal(d, feats[a], s), k, r, costs, *per, CFG["risk"]["min_net_reward_risk"], mult) for a, d in data.items()]
    x = [t for t in x if len(t)] or x[:1]                 # nenhum trade: devolve tabela vazia
    return pd.concat(x, ignore_index=True).sort_values("entry_date", ignore_index=True)


def portfolio(g, per, cfg=CFG, score=None):
    return B.simulate_portfolio(D, F, {a: S.signal(d, F[a], g[0]) for a, d in D.items()}, cfg["universe"], g[1], g[2], cfg, *map(pd.Timestamp, per), score=score)


def _random(g, per, freq, seed):
    rng = np.random.default_rng(seed)
    return trades(g, per, sigs={a: (F[a].regime == "alta") & (rng.random(len(D[a])) < freq[a]) for a in D}).r.mean()


def random_test(g, per, ex, n=400):
    """Entradas aleatórias no mesmo regime, mesma frequência de sinal por ativo e mesmas saídas."""
    freq = {}
    for a, d in D.items():
        up = (F[a].regime == "alta").loc[per[0]:per[1]]; freq[a] = S.signal(d, F[a], g[0]).loc[per[0]:per[1]].sum() / max(1, up.sum())
    r = np.array(list(ex.map(partial(_random, g, per, freq), range(n), chunksize=20))); obs = trades(g, per).r.mean()
    return {"random_mean_r": r.mean(), "random_p95_r": np.quantile(r, .95), "p_value": (1 + (r >= obs).sum()) / (n + 1)}


def _dev(g): return T.trade_stats(trades(g, DEV)) | {"g": g}
def _sr(per, g): e = portfolio(g, per)["equity"].pct_change(); return e.mean() / e.std() if e.std() > 0 else 0.


def evaluate(g, per, ex):
    t = trades(g, per); s = T.trade_stats(t); p = portfolio(g, per); srs = list(ex.map(partial(_sr, per), GRID)); pf = T.perf(p["equity"])
    c2 = T.trade_stats(trades(g, per, mult=2)); rnd = random_test(g, per, ex); ds = T.deflated_sharpe(p["equity"].pct_change(), srs, len(GRID))
    ok = {"n>=100": s["n"] >= 100, "expectativa>0 e IC>0": s["expectancy_r"] > 0 and s["ci_low"] > 0, "PF>=1.15": s["profit_factor"] >= 1.15,
          "custos x2 > 0": c2["expectancy_r"] > 0, "melhor que aleatório": rnd["p_value"] < .05, "DSR>=0.95": ds >= .95, "DD<=15%": pf["max_drawdown"] >= -.15}
    return {"trades": s, "custos_x2_r": c2["expectancy_r"], "aleatorio": rnd, "deflated_sharpe": ds, "carteira": pf | {"exposicao": p["exposure"], "custos": p["costs"], "n": len(p["trades"]), "bloqueios": p["rejected"]},
            "criterios": {k: bool(v) for k, v in ok.items()}, "aprovado": all(ok.values())}


def logit(X, y, l2=10., it=30):
    X = np.c_[np.ones(len(X)), X]; w = np.zeros(X.shape[1]); R = np.eye(len(w)) * l2; R[0, 0] = 0
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30))); w -= np.linalg.solve((X.T * (p * (1 - p))) @ X + R, X.T @ (p - y) + R @ w)
    return w


def walk_forward(y0=2012, y1=2020):
    """Cada ano usa só operações ENCERRADAS antes dele: escolhe a configuração simples e ajusta o filtro logístico."""
    al = {g: trades(g, ("2009-01-01", f"{y1}-12-31")) for g in GRID}; M = {a: S.model_matrix(d, F[a]) for a, d in D.items()}; out = []; picks = {}
    feat = lambda t: np.array([M[a].loc[d].to_numpy(float) for a, d in zip(t.symbol, t.signal_date)])
    for y in range(y0, y1 + 1):
        lo, hi = pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y}-12-31"); past = {g: t[t.exit_date < lo] for g, t in al.items()}
        g = max((g for g in GRID if len(past[g]) >= 100), key=lambda g: past[g].r.mean()); picks[y] = g
        tr, te = past[g], al[g][(al[g].entry_date >= lo) & (al[g].entry_date <= hi)].copy()
        X = feat(tr); mu, sd = X.mean(0), X.std(0) + 1e-9; w = logit((X - mu) / sd, (tr.r > 0).to_numpy(float))
        q = lambda Z: np.c_[np.ones(len(Z)), (Z - mu) / sd] @ w
        te["keep"] = q(feat(te)) >= np.median(q(X)) if len(te) else []; out.append(te)
    o = pd.concat(out, ignore_index=True); k = o[o.keep.astype(bool)]
    mo = o.entry_date.dt.to_period("M"); G = [(x.r.sum(), len(x), x.r[x.keep.astype(bool)].sum(), x.keep.sum()) for _, x in o.groupby(mo)]; G = np.array(G, float)
    b = G[np.random.default_rng(3).integers(0, len(G), (4000, len(G)))].sum(1); diff = b[:, 2] / b[:, 3] - b[:, 0] / b[:, 1]
    lo, hi = np.quantile(diff, [.025, .975])
    return {"escolhas": {str(y): g for y, g in picks.items()}, "simples": T.trade_stats(o), "com_logistica": T.trade_stats(k), "ganho_ic95": [lo, hi], "adotar_complexo": bool(lo > 0)}


def diagnostics(g):
    """Só desenvolvimento e validação. Não altera a escolha."""
    per = (DEV[0], VAL[1]); base = trades(g, per); out = {}
    rg = [F[a].regime.loc[d] for a, d in zip(base.symbol, base.signal_date)]; assert set(rg) <= {"alta"}
    raw = {a: S.raw_setup(d, F[a], g[0]) for a, d in D.items()}
    out["por_regime"] = {r: T.trade_stats(trades(g, per, sigs={a: raw[a] & (F[a].regime == r) for a in D})) for r in ("alta", "lateral", "baixa", "alta_vol")}
    sig = {a: S.signal(d, F[a], g[0]) for a, d in D.items()}
    conds = {"macd_hist>0": lambda d, f: f.macd_hist > 0, "acima da VWAP20": lambda d, f: d.close > f.vwap20, "volume relativo>=1.2": lambda d, f: f.relvol >= 1.2, "rsi<60": lambda d, f: f.rsi < 60, "acima da EMA9": lambda d, f: d.close > f.ema9}
    out["filtro_adicional"] = {n: T.trade_stats(trades(g, per, sigs={a: sig[a] & c(D[a], F[a]) for a in D})) for n, c in conds.items()}
    X = np.concatenate([S.model_matrix(D[a], F[a]).loc[per[0]:per[1]][sig[a].loc[per[0]:per[1]]].to_numpy(float) for a in D])
    cm = np.corrcoef(X[np.isfinite(X).all(1)].T); m = S.MODEL_FEATURES
    out["correlacao_alta"] = {f"{m[i]}~{m[j]}": round(cm[i, j], 2) for i in range(len(m)) for j in range(i) if abs(cm[i, j]) > .6}
    out["estresse_custos"] = {f"x{c}": T.trade_stats(trades(g, per, mult=c)) for c in (1, 2, 4)}
    out["por_grupo"] = {q: T.trade_stats(base[base.symbol.map(CFG["universe"]) == q]) for q in sorted(set(CFG["universe"].values()))}
    out["por_ano_r"] = {str(y): [round(v.mean(), 3), len(v)] for y, v in base.groupby(base.entry_date.dt.year).r}
    cl = {}
    for a, d in D.items():
        d = d.copy(); lo, hi = d[["open", "close"]].min(axis=1), d[["open", "close"]].max(axis=1)
        d["low"] = np.where((lo - d.low) / d.close > .08, lo, d.low); d["high"] = np.where((d.high - hi) / d.close > .08, hi, d.high); cl[a] = d
    out["sem_ticks_suspeitos"] = T.trade_stats(trades(g, per, data=cl, feats={a: S.features(d) for a, d in cl.items()}))
    out["saidas"] = {k: [int(len(v)), v.mean(), v.min()] for k, v in base.groupby("reason").r}
    out["pior_gap_r"] = base.r.min()
    # choque: uma perda por gap de 15% abaixo do stop em todas as posições simultâneas, no teto de risco aberto
    k, r = CFG["risk"], .15; out["choque_gap_15pct"] = {"perda_maxima_carteira": min(k["max_portfolio_exposure"], 1) * r, "limite_diario": k["daily_loss_limit"]}
    return out


def main():
    init()
    with ProcessPoolExecutor(4, initializer=init) as ex:
        dev = list(ex.map(_dev, GRID)); ok = []
        for x in dev:
            fam = np.median([z["expectancy_r"] for z in dev if z["g"][0] == x["g"][0]]); x["familia_mediana_r"] = fam
            if x["n"] >= 200 and fam > 0: ok.append(x)
        res = {"versao": STRATEGY_VERSION, "config": config.config_hash(CFG), "desenvolvimento": dev, "escolhida": None}
        if ok:
            g = max(ok, key=lambda x: x["expectancy_r"])["g"]; res["escolhida"] = g; res["dev_carteira"] = T.perf(portfolio(g, DEV)["equity"])
            res["validacao"] = evaluate(g, VAL, ex); res["diagnosticos"] = diagnostics(g)
            res["benchmark_validacao"] = {n: T.perf(B.buy_and_hold(D, a, *VAL, CFG["costs"])) for n, a in (("SPY", ["SPY"]), ("24 ETFs pesos iguais", list(D)))}
            if res["validacao"]["aprovado"]:
                res["teste_final"] = evaluate(g, TEST, ex)
                res["benchmark_teste"] = {n: T.perf(B.buy_and_hold(D, a, *TEST, CFG["costs"])) for n, a in (("SPY", ["SPY"]), ("24 ETFs pesos iguais", list(D)))}
            else: res["teste_final"] = "NÃO ABERTO: validação reprovada"
        res["walk_forward"] = walk_forward()
    st = "aprovado" if isinstance(res.get("teste_final"), dict) and res["teste_final"]["aprovado"] else "em pesquisa"; res["status"] = st
    (config.ROOT / "reports/backtest.json").write_text(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o), ensure_ascii=False))
    return res


if __name__ == "__main__": main()
