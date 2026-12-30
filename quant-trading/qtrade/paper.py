"""Paper trading diário. Limitações: sem fila de ordens, sem impacto, execução pela barra diária."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
import json
import pandas as pd
from . import STRATEGY_VERSION
from .config import config_hash
from .events import check_macro, check_research
from .execution import BrokerRejected, OrderManager, intent_id
from .fills import buy_price, exit_check, sell_price
from .risk import NavTracker, Position, RiskManager
from .signals import MAX_HOLD, features, signal

NY = ZoneInfo("America/New_York")


class PaperBroker:
    """Guarda ordens e posições no mesmo SQLite; entradas aguardam a próxima abertura."""
    def __init__(self, store, cfg):
        self.s, self.cfg = store, cfg
        if self.s.get("pb") is None: self.s.set("pb", {"cash": cfg["capital"]["paper_initial_equity"], "orders": {}, "pos": {}})
    def _mut(self, fn): st = self.s.get("pb"); r = fn(st); self.s.set("pb", st); return r
    def place_entry(self, oid, p): self._mut(lambda st: st["orders"].setdefault(oid, {"p": p, "status": "OPEN", "filled": 0, "avg": 0}))
    def query(self, oid): o = self.s.get("pb")["orders"].get(oid); return o and {k: o[k] for k in ("status", "filled", "avg")}
    def cancel(self, oid):
        def f(st):
            if st["orders"].get(oid, {}).get("status") == "OPEN": st["orders"][oid]["status"] = "CANCELED"
        self._mut(f)
    def place_protection(self, oid, symbol, qty, stop, target):
        def f(st):
            if symbol not in st["pos"]: raise BrokerRejected("sem posição")
            st["pos"][symbol].update(stop=stop, target=target, protected=qty)
        self._mut(f)
    def protected_qty(self, symbol): return self.s.get("pb")["pos"].get(symbol, {}).get("protected", 0)
    def positions(self): return {k: v["qty"] for k, v in self.s.get("pb")["pos"].items()}
    def positions_full(self): return [Position(k, v["qty"], v["entry"], v["stop"], v["target"], v["group"], v["price"]) for k, v in self.s.get("pb")["pos"].items()]
    def equity(self): st = self.s.get("pb"); return st["cash"] + sum(v["qty"] * v["price"] for v in st["pos"].values())


class PaperTrader:
    def __init__(self, store, cfg, sessions, strategy, edge):
        """strategy: {setup, k, rr}; edge: estatística fora da amostra do setup (ou None = em pesquisa)."""
        self.s, self.cfg, self.ses, self.st, self.edge = store, cfg, sessions, strategy, edge
        self.b = PaperBroker(store, cfg); self.om = OrderManager(store, self.b, cfg); self.rm = RiskManager(cfg)

    def tracker(self): return NavTracker(**self.s.get("nav", {"units": self.cfg["capital"]["paper_initial_equity"]}))

    def step(self, day, data, research, macro, now=None):
        """Processa o pregão `day` JÁ FECHADO e prepara ordens para o pregão seguinte."""
        now = now or datetime.now(ZoneInfo("UTC")); ts = now.isoformat(); d = pd.Timestamp(day)
        if self.s.get("last_day") and str(day) <= self.s.get("last_day"): return {"status": "já processado"}
        if self.s.get("last_day") and self.ses.next(datetime.fromisoformat(self.s.get("last_day")).date()) < day: return {"status": "há pregão anterior não processado"}
        if self.s.get("stopped"): return {"status": "serviço parado"}
        if not self.ses.is_open(day): return {"status": "sem pregão"}
        if now < datetime.combine(day, time(16, 15), NY): return {"status": "pregão ainda não fechou"}
        stale = sorted(s for s in self.cfg["universe"] if s not in data or d not in data[s].index)
        late = now >= datetime.combine(self.ses.next(day), time(9, 30), NY)
        if stale and not late: return {"status": "aguardando barras do dia", "ativos": stale}
        held = set(self.b.positions()) | {o["symbol"] for o in self.s.orders("OPEN")}
        if held & set(stale):                                   # não avança o estado sem dados do que já está aberto
            self.s.log(ts, "NAO_OPERAR", "", motivo="faltam barras de ativos em carteira", ativos=sorted(held & set(stale))); return {"status": "dados ausentes de posições"}
        data = {s: x[x.index <= d] for s, x in data.items() if s in self.cfg["universe"]}
        self.om.recover(ts, self.s.get("expected", {}))
        t = self.tracker(); t.new_day()
        if day.weekday() == 0 or not self.s.get("last_day") or day.isocalendar()[1] != datetime.fromisoformat(self.s.get("last_day")).isocalendar()[1]: t.new_week()
        self._fills(day, d, data, ts, t); self._exits(day, d, data, ts)
        t.mark(self.b.equity()); self.s.set("nav", t.__dict__); self.s.set("expected", self.b.positions())
        self._monitor(ts)
        n = self._entries(day, d, {s: x for s, x in data.items() if s not in stale}, stale, research, macro, now, t, late)
        self.s.set("last_day", str(day)); return {"status": "ok", "novas_ordens": n, "patrimonio": round(self.b.equity(), 2)}

    def _fills(self, day, d, data, ts, t):
        costs = self.cfg["costs"]
        for o in self.s.orders("OPEN"):
            p = json.loads(o["params"]); bar = data[o["symbol"]].loc[d]; st = self.s.get("pb")
            entry = buy_price(bar.open, costs); w = p["atr"]; stop = entry - self.st["k"] * w; target = entry + self.st["rr"] * self.st["k"] * w
            for v in self.b.positions_full(): v.price = data[v.symbol].loc[d].open
            z = self.rm.size(o["symbol"], p["group"], entry, stop, target, self.b.equity(), st["cash"], self.b.positions_full(), (), None, t, p["risk_factor"])
            why = self.om.blocked() or (None if str(day) == p["session"] else "ordem de outro pregão") or \
                (None if abs(bar.open - p["entry"]) <= w else "gap maior que 1 ATR") or (None if z.qty else z.reasons[0])
            if why: self.b.cancel(o["id"]); self.om.sync(o["id"], ts); self.s.log(ts, "cancelada", o["symbol"], id=o["id"], motivo=why); continue
            q = min(z.qty, p["qty"]); st["cash"] -= q * entry
            st["pos"][o["symbol"]] = {"qty": q, "entry": entry, "stop": stop, "target": target, "group": p["group"], "price": bar.open, "since": str(day), "id": o["id"], "protected": 0, "risk": q * self.rm.unit_loss(entry, stop), "cost": q * (entry - bar.open)}
            st["orders"][o["id"]].update(status="FILLED", filled=q, avg=entry); self.s.set("pb", st)
            self.s.update(o["id"], params=json.dumps({**p, "stop": stop, "target": target})); self.om.sync(o["id"], ts)
            self.s.log(ts, "execucao", o["symbol"], id=o["id"], qtd=q, preco=entry, stop=stop, alvo=target)

    def _exits(self, day, d, data, ts):
        st = self.s.get("pb"); costs = self.cfg["costs"]
        for s in list(st["pos"]):
            v = st["pos"][s]; b = data[s].loc[d]; first = v["since"] == str(day)
            if not first: st["cash"] += v["qty"] * float(b.get("dividend", 0) or 0)
            held = int((data[s].index > pd.Timestamp(v["since"])).sum())
            x = (b.open, "prazo") if held >= MAX_HOLD else exit_check(b.open, b.high, b.low, v["stop"], v["target"], first)
            if not x: v["price"] = float(b.close); continue
            px = sell_price(x[0], costs, "stop" in x[1]); st["cash"] += v["qty"] * px; del st["pos"][s]
            self.s.log(ts, "resultado", s, id=v["id"], motivo=x[1], saida=px, pnl=v["qty"] * (px - v["entry"]), r=v["qty"] * (px - v["entry"]) / v["risk"],
                       custos=v["cost"] + v["qty"] * (x[0] - px), risco_previsto=v["risk"], hipotese="a confirmar com amostra; não inferir causa de um único resultado")
        self.s.set("pb", st)

    def _entries(self, day, d, data, stale, research, macro, now, t, late=False):
        ts, nxt = now.isoformat(), self.ses.next(day); horizon = nxt + timedelta(days=int(MAX_HOLD * 7 / 5) + 3); n = 0; cands = []
        for s in stale: self._reject(ts, s, d, {}, ["sem barra fechada do dia"])
        feats = {s: features(x) for s, x in data.items()}
        self.s.log(ts, "varredura", "", dados_ate=str(d.date()), regimes={s: f.regime.iloc[-1] for s, f in feats.items()}, setup=self.st["setup"], versao=STRATEGY_VERSION)
        for s, x in data.items():
            if signal(x, feats[s], self.st["setup"]).iloc[-1]: cands.append(s)
        rets = pd.DataFrame({s: x.close.pct_change() for s, x in data.items()}).tail(60)
        e = self.edge or {}; unc = e.get("expectancy_r", 0) - .5 * (e.get("expectancy_r", 0) - e.get("ci_low", 0))
        held = list(self.b.positions())
        cands.sort(key=lambda s: (-(unc - .1 * max([rets[s].corr(rets[h]) for h in held], default=0)), -feats[s].dollar_vol.iloc[-1]))
        pending = []
        for s in cands:
            f = feats[s].iloc[-1]; g = self.cfg["universe"][s]; c = float(data[s].close.iloc[-1]); entry = buy_price(c, self.cfg["costs"])
            stop = entry - self.st["k"] * f.atr; target = entry + self.st["rr"] * self.st["k"] * f.atr
            why = check_research(research.get(s), s, now, horizon, self.cfg); mw, factor = check_macro(macro, g, nxt, self.cfg); why += mw
            if late: why.append("processado depois da abertura seguinte")
            if f.dollar_vol < self.cfg["data"]["min_dollar_volume_20d"]: why.append("liquidez insuficiente")
            sig = {k: round(float(f[k]), 4) for k in ("rsi", "macd_hist", "relvol", "atr", "ema21", "ema50", "ema200")} | {"regime": f.regime, "setup": self.st["setup"]}
            if why: self._reject(ts, s, d, sig, why); continue
            corr = {h: rets[s].corr(rets[h]) for h in [*held, *(p.symbol for p in pending)]}
            z = self.rm.size(s, g, entry, stop, target, self.b.equity(), self.s.get("pb")["cash"], self.b.positions_full(), pending, corr, t, factor)
            if not z.qty: self._reject(ts, s, d, sig, z.reasons); continue
            p = {"intent_id": intent_id(STRATEGY_VERSION + str(self.st), s, d.date()), "symbol": s, "side": "buy", "qty": z.qty, "entry": entry, "stop": stop, "target": target,
                 "max_risk": round(z.risk, 2), "group": g, "atr": float(f.atr), "session": str(nxt), "risk_factor": factor}
            r = self.om.submit(p, ts)
            self.s.log(ts, "decisao", s, resultado=r, versao=STRATEGY_VERSION, config=config_hash(self.cfg), dados_ate=str(d.date()), sinais=sig, fontes=research[s]["items"],
                       motivo=f"{self.st['setup']} em regime de alta; {z.reasons[0]}", risco_previsto=z.risk, status_setup="aprovado" if self.edge and self.edge.get("approved") else "EM PESQUISA")
            if r == "enviada": n += 1; pending.append(Position(s, z.qty, entry, stop, target, g))
        return n

    def _monitor(self, ts, window=20):
        """Deterioração: média das últimas `window` operações abaixo do IC da validação pausa as entradas. Só uma pessoa retoma."""
        r = [json.loads(x["body"])["r"] for x in self.s.db.execute("select body from journal where kind='resultado' order by n desc limit ?", (window,))]
        if self.edge and len(r) == window and sum(r) / window < self.edge["ci_low"] and not self.s.get("paused"):
            self.s.log(ts, "ALERTA_deterioracao", "", media_r=sum(r) / window, limite=self.edge["ci_low"]); self.om.pause(ts)

    def _reject(self, ts, s, d, sig, why): self.s.log(ts, "NAO_OPERAR", s, dados_ate=str(d.date()), sinais=sig, motivos=why, versao=STRATEGY_VERSION)

    def summary(self, day=None):
        t, st = self.tracker(), self.s.get("pb"); eq = self.b.equity(); J = [dict(r) | {"body": json.loads(r["body"])} for r in self.s.db.execute("select * from journal")]
        res = [j["body"] for j in J if j["kind"] == "resultado"]; rej = [j for j in J if j["kind"] == "NAO_OPERAR" and (day is None or j["body"].get("dados_ate") == str(day))]
        return {"ultimo_pregao": self.s.get("last_day"), "patrimonio": round(eq, 2), "retorno": t.nav - 1, "exposicao": 1 - st["cash"] / eq, "drawdown": t.nav / t.peak - 1,
                "risco_aberto": round(self.rm.open_risk(self.b.positions_full()), 2), "operacoes_fechadas": len(res), "r_medio": sum(x["r"] for x in res) / len(res) if res else None,
                "custos": round(sum(x["custos"] for x in res) + sum(v["cost"] for v in st["pos"].values()), 2), "bloqueio": self.om.blocked(),
                "rejeitadas": [{"ativo": j["symbol"], "motivos": j["body"].get("motivos", [j["body"].get("motivo")])} for j in rej]}
