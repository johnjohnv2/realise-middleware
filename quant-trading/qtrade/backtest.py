"""Simulações: por operação (mede o setup) e de carteira (mede o sistema com os limites de risco)."""
import numpy as np
import pandas as pd
from .fills import buy_price, sell_price, exit_check, net_reward_risk
from .risk import NavTracker, Position, RiskManager
from .signals import MAX_HOLD


def simulate_trades(sym, df, atr, sig, k, rr, costs, start, end, min_rr=2.0, mult=1, exit_sig=None, max_hold=MAX_HOLD):
    """Sinal no fechamento t, entrada na abertura t+1. Uma operação por vez no ativo.
    Embargo: não entra se o prazo máximo ultrapassar o fim da amostra."""
    o, h, l, dv = (df[c].to_numpy() for c in ("open", "high", "low", "dividend"))
    xs = exit_sig.to_numpy() if exit_sig is not None else np.zeros(len(df), bool)   # saída por regra: fecha em j-1, sai na abertura de j
    a, s, dates, out = atr.to_numpy(), sig.to_numpy(), df.index, []
    last = dates.searchsorted(pd.Timestamp(end), "right") - 1
    t = dates.searchsorted(pd.Timestamp(start))
    while t + 1 + max_hold <= last:
        if not s[t]: t += 1; continue
        i = t + 1; entry = buy_price(o[i], costs, mult); stop = entry - k * a[t]; target = entry + rr * k * a[t]
        if stop <= 0 or net_reward_risk(entry, stop, target, costs, mult) < min_rr: t += 1; continue
        risk = entry - sell_price(stop, costs, True, mult); div = 0.; j = i
        while True:
            if j > i: div += dv[j]
            if j == i + max_hold: raw, why = o[j], "prazo"; break
            if j > i and xs[j - 1]: raw, why = o[j], "regra"; break
            x = exit_check(o[j], h[j], l[j], stop, target, j == i)
            if x: raw, why = x; break
            j += 1
        px = sell_price(raw, costs, "stop" in why, mult)
        out.append((sym, dates[t], dates[i], dates[j], entry, px, (px - entry + div) / risk, why, j - i))
        t = j                                             # pode voltar a sinalizar no fechamento do dia da saída
    return pd.DataFrame(out, columns=["symbol", "signal_date", "entry_date", "exit_date", "entry", "exit", "r", "reason", "bars"])


def simulate_portfolio(data, feats, sigs, groups, k, rr, cfg, start, end, equity0=None, score=None, dd_cooldown=60, exits=None, max_hold=MAX_HOLD):
    """Carteira diária. Prioridade: score (maior primeiro), depois maior liquidez.
    Após o drawdown máximo, a revisão humana é representada por pausa de `dd_cooldown` pregões e novo pico."""
    costs, rm = cfg["costs"], RiskManager(cfg)
    cal = pd.DatetimeIndex(sorted(set().union(*(d.index for d in data.values()))))
    cal = cal[(cal >= start) & (cal <= end)]
    A = {s: {c: d[c].reindex(cal).to_numpy() for c in ("open", "high", "low", "close", "dividend")} for s, d in data.items()}
    S = {s: sigs[s].reindex(cal, fill_value=False).to_numpy() for s in data}
    X = {s: exits[s].reindex(cal, fill_value=False).to_numpy() if exits else np.zeros(len(cal), bool) for s in data}
    atr = {s: feats[s].atr.reindex(cal).to_numpy() for s in data}; liq = {s: feats[s].dollar_vol.reindex(cal).to_numpy() for s in data}
    rets = pd.DataFrame({s: d.close.pct_change() for s, d in data.items()}).reindex(cal)
    cash = eq = float(equity0 or cfg["capital"]["paper_initial_equity"]); nav = NavTracker(eq)
    pos, meta, pend, curve, expo, trades = {}, {}, [], [], [], []; rejected = {}; cost_paid = 0.; pause = 0
    for i, d in enumerate(cal):
        nav.new_day()
        if i == 0 or d.isocalendar()[1] != cal[i - 1].isocalendar()[1]: nav.new_week()
        for s, p in pos.items():
            if A[s]["dividend"][i] > 0: cash += p.qty * A[s]["dividend"][i]
            if A[s]["open"][i] == A[s]["open"][i]: p.price = A[s]["open"][i]
        nav.mark(cash + sum(p.value for p in pos.values())); eq = nav.nav * nav.units
        for s in [s for s in pos if (i - meta[s][0] >= max_hold or (i > meta[s][0] and X[s][i - 1])) and A[s]["open"][i] == A[s]["open"][i]]:   # prazo: sai na abertura
            p = pos.pop(s); px = sell_price(A[s]["open"][i], costs); cash += p.qty * px
            cost_paid += p.qty * (A[s]["open"][i] - px); trades.append((s, meta[s][1], d, p.qty * (px - p.entry), "prazo"))
        if "drawdown máximo" in rm.halts(nav) and pause == 0: pause = dd_cooldown
        if pause:
            pause -= 1
            if pause == 0: nav.peak = nav.nav
        for s, a in pend:
            op = A[s]["open"][i]
            if op != op or s in pos: continue
            entry = buy_price(op, costs); stop = entry - k * a; target = entry + rr * k * a
            corr = {q: rets[s].iloc[max(0, i - 60):i].corr(rets[q].iloc[max(0, i - 60):i]) for q in pos}
            z = rm.size(s, groups[s], entry, stop, target, eq, cash, list(pos.values()), (), corr, nav)
            if not z.qty:
                rejected[z.reasons[0].split(" com ")[0].split(" líquido")[0]] = rejected.get(z.reasons[0].split(" com ")[0].split(" líquido")[0], 0) + 1; continue
            pos[s] = Position(s, z.qty, entry, stop, target, groups[s], op); meta[s] = (i, d)
            cash -= z.qty * entry; cost_paid += z.qty * (entry - op)
        for s in list(pos):
            p = pos[s]; o, h, l, c = (A[s][x][i] for x in ("open", "high", "low", "close"))
            if o != o: continue
            x = exit_check(o, h, l, p.stop, p.target, meta[s][0] == i)
            if x:
                px = sell_price(x[0], costs, "stop" in x[1]); cash += p.qty * px; cost_paid += p.qty * (x[0] - px)
                trades.append((s, meta[s][1], d, p.qty * (px - p.entry), x[1])); del pos[s]
            else: p.price = c
        inv = sum(p.value for p in pos.values()); nav.mark(cash + inv); eq = cash + inv
        curve.append(eq); expo.append(inv / eq)
        c = [s for s in data if S[s][i] and s not in pos and liq[s][i] >= cfg["data"]["min_dollar_volume_20d"]]
        c.sort(key=lambda s: (-(score[s].get(d, 0) if score else 0), -liq[s][i])); pend = [(s, atr[s][i]) for s in c]
    return {"equity": pd.Series(curve, cal), "exposure": float(np.mean(expo)), "rejected": rejected, "costs": cost_paid,
            "trades": pd.DataFrame(trades, columns=["symbol", "entry_date", "exit_date", "pnl", "reason"])}


def buy_and_hold(data, symbols, start, end, costs):
    """Pesos iguais no início, dividendos reinvestidos, custo de entrada."""
    out = []
    for s in symbols:
        d = data[s][(data[s].index >= start) & (data[s].index <= end)]
        out.append(((d.close + d.dividend) / d.close.shift()).fillna(1).cumprod() * (1 - costs["spread_slippage_bps"] / 1e4))
    return pd.concat(out, axis=1).ffill().mean(axis=1)
