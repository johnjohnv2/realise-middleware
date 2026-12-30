"""Rodada 2: docs/PREREGISTRO_V2.md. Uso: python -m qtrade.research_v2"""
import json
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import numpy as np
import pandas as pd
from . import backtest as B, config, research as R1, signals as S, stats as T

DEV, VAL, TEST, CFG = R1.DEV, R1.VAL, R1.TEST, R1.CFG
# (família, parâmetro 1, parâmetro 2, stop em ATR); alvo sempre 2,5x o stop
GRID = [("rsi2", th, None, k) for th in (5, 10) for k in (2.5, 3.5)] + [("ibs", th, None, k) for th in (.1, .2) for k in (2.5, 3.5)] + \
       [("momentum", lb, n, 3.5) for lb in (126, 252) for n in (3, 5)] + [("virada_mes", d, None, 2.5) for d in (1, 4)]
HOLD = {"rsi2": 10, "ibs": 5, "momentum": 126, "virada_mes": None}
N_TRIALS = len(R1.GRID) + len(GRID)
RR = 2.5; C = {}


def month_end(ix):
    """Último pregão do mês. O calendário da bolsa é conhecido com antecedência; não usa preço futuro."""
    p = ix.to_period("M"); e = np.zeros(len(ix), bool); e[:-1] = p[:-1] != p[1:]; return pd.Series(e, ix)


def hold(g): return HOLD[g[0]] or g[1] + 3


def rules(g):
    """{ativo: (entrada, saída, dias elegíveis para o sorteio)}"""
    if g in C: return C[g]
    D, F, (fam, a, b, _), out = R1.D, R1.F, g, {}
    if fam == "momentum":
        P = pd.DataFrame({s: d.close for s, d in D.items()}); m = P.shift(21) / P.shift(a) - 1; top = (m.rank(axis=1, ascending=False) <= b) & (m > 0)
    for s, d in D.items():
        up, c, me = F[s].regime == "alta", d.close, month_end(d.index); every = pd.Series(True, d.index); no = ~every
        if fam == "rsi2": e, x, el = S.rsi(c, 2) < a, c > c.rolling(5).mean(), every
        elif fam == "ibs": q = (c - d.low) / (d.high - d.low).where(d.high > d.low); e, x, el = q < a, q > .8, every
        elif fam == "momentum": t = top[s].reindex(d.index); e, x, el = me & t, me & ~t, me
        else: e, x, el = me.shift(-(a - 1), fill_value=False) if a > 1 else me, no, every   # sinal no pregão a-1 antes do último
        out[s] = (e.fillna(False) & up, x.fillna(False), el & up)
    C[g] = out; return out


def trades(g, per, mult=1, sigs=None):
    ru = rules(g); x = [B.simulate_trades(s, d, R1.F[s].atr, sigs[s] if sigs else ru[s][0], g[3], RR, CFG["costs"], *per, CFG["risk"]["min_net_reward_risk"], mult, ru[s][1], hold(g)) for s, d in R1.D.items()]
    return pd.concat([t for t in x if len(t)] or x[:1], ignore_index=True).sort_values("entry_date", ignore_index=True)


def portfolio(g, per):
    ru = rules(g); return B.simulate_portfolio(R1.D, R1.F, {s: r[0] for s, r in ru.items()}, CFG["universe"], g[3], RR, CFG, *map(pd.Timestamp, per), exits={s: r[1] for s, r in ru.items()}, max_hold=hold(g))


def _random(g, per, seed):
    sig = {}
    for i, (s, (e, _, el)) in enumerate(rules(g).items()):
        rng = np.random.default_rng([seed, i])                # por ativo: pregões novos não mudam o sorteio antigo
        q = e.loc[per[0]:per[1]].sum() / max(1, el.loc[per[0]:per[1]].sum()); sig[s] = el & (rng.random(len(el)) < q)
    return trades(g, per, sigs=sig).r.mean()


def random_test(g, per, ex, n=400):
    r = np.array(list(ex.map(partial(_random, g, per), range(n), chunksize=20))); obs = trades(g, per).r.mean()
    return {"random_mean_r": r.mean(), "p_value": (1 + (r >= obs).sum()) / (n + 1)}


def _sr(per, g): return R1._sr(per, g) if len(g) == 3 else (lambda e: e.mean() / e.std() if e.std() > 0 else 0.)(portfolio(g, per)["equity"].pct_change())
def _dev(g):
    s = T.trade_stats(trades(g, DEV)); return s | {"g": g, "forca": s["expectancy_r"] / ((s["ci_high"] - s["ci_low"]) / 3.92)}


def same_exposure(per, x):
    b = B.buy_and_hold(R1.D, ["SPY"], *per, CFG["costs"]).pct_change().fillna(0); return T.perf((1 + x * b).cumprod())


def evaluate(g, per, ex):
    s = T.trade_stats(trades(g, per)); p = portfolio(g, per); pf = T.perf(p["equity"]); c2 = T.trade_stats(trades(g, per, 2)); rnd = random_test(g, per, ex)
    ds = T.deflated_sharpe(p["equity"].pct_change(), list(ex.map(partial(_sr, per), R1.GRID + GRID)), N_TRIALS)
    ok = {"n>=100": s["n"] >= 100, "expectativa>0 e IC>0": s["expectancy_r"] > 0 and s["ci_low"] > 0, "PF>=1.15": s["profit_factor"] >= 1.15, "custos x2 > 0": c2["expectancy_r"] > 0,
          "melhor que aleatório": rnd["p_value"] < .05, "DSR>=0.95": ds >= .95, "DD<=15%": pf["max_drawdown"] >= -.15}
    return {"trades": s, "custos_x2_r": c2["expectancy_r"], "aleatorio": rnd, "deflated_sharpe": ds, "carteira": pf | {"exposicao": p["exposure"], "custos": p["costs"], "n": len(p["trades"])},
            "spy_mesma_exposicao": same_exposure(per, p["exposure"]), "spy": same_exposure(per, 1.), "criterios": {k: bool(v) for k, v in ok.items()}, "aprovado": all(map(bool, ok.values()))}


def main():
    R1.init()
    with ProcessPoolExecutor(4, initializer=R1.init) as ex:
        dev = list(ex.map(_dev, GRID)); res = {"tentativas_acumuladas": N_TRIALS, "config": config.config_hash(CFG), "desenvolvimento": dev, "escolhida": None}; ok = []
        for x in dev:
            x["familia_mediana_r"] = np.median([z["expectancy_r"] for z in dev if z["g"][0] == x["g"][0]])
            if x["n"] >= 200 and x["ci_low"] > 0 and x["familia_mediana_r"] > 0:
                x["aleatorio"] = random_test(x["g"], DEV, ex)
                if x["aleatorio"]["p_value"] < .05: ok.append(x)
        if ok:
            g = max(ok, key=lambda x: x["forca"])["g"]; res["escolhida"] = g; res["validacao"] = evaluate(g, VAL, ex)
            res["teste_final"] = evaluate(g, TEST, ex) if res["validacao"]["aprovado"] else "NÃO ABERTO: validação reprovada"
        else: res["teste_final"] = "NÃO ABERTO: nenhuma candidata passou no desenvolvimento"
    t = res["teste_final"]; res["status"] = "aprovado" if isinstance(t, dict) and t["aprovado"] else "em pesquisa"
    (config.ROOT / "reports/backtest_v2.json").write_text(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o), ensure_ascii=False))


if __name__ == "__main__": main()
