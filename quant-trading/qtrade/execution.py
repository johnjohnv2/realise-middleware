"""Ordens com idempotência, conciliação e recuperação. Estado em SQLite (sobrevive a reinício)."""
import hashlib, json, sqlite3
from .approvals import verify

ACTIVE = ("SUBMITTING", "UNKNOWN", "OPEN", "PARTIAL")


class BrokerTimeout(Exception): pass
class BrokerRejected(Exception): pass


def intent_id(strategy, symbol, signal_date, side="buy"):
    return hashlib.sha256(f"{strategy}|{symbol}|{signal_date}|{side}".encode()).hexdigest()[:24]


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None); self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        create table if not exists orders(id text primary key, symbol text, params text, status text, filled real default 0,
            avg real default 0, protected real default 0, note text default '');
        create table if not exists journal(n integer primary key, ts text, kind text, symbol text, body text);
        create table if not exists kv(k text primary key, v text);""")
    def get(self, k, default=None):
        r = self.db.execute("select v from kv where k=?", (k,)).fetchone(); return json.loads(r[0]) if r else default
    def set(self, k, v): self.db.execute("insert or replace into kv values(?,?)", (k, json.dumps(v)))
    def log(self, ts, kind, symbol, **body):
        self.db.execute("insert into journal(ts,kind,symbol,body) values(?,?,?,?)", (str(ts), kind, symbol, json.dumps(body, default=str, ensure_ascii=False)))
    def order(self, oid): return self.db.execute("select * from orders where id=?", (oid,)).fetchone()
    def orders(self, *status):
        return self.db.execute(f"select * from orders where status in ({','.join('?' * len(status))})", status).fetchall()
    def update(self, oid, **kw):
        self.db.execute(f"update orders set {','.join(k + '=?' for k in kw)} where id=?", (*kw.values(), oid))


class OrderManager:
    """broker: place_entry(id, params), query(id) -> {status, filled, avg} | None, cancel(id),
    place_protection(id, symbol, qty, stop, target), protected_qty(symbol), positions() -> {symbol: qty}"""
    def __init__(self, store, broker, cfg, real_money=False, key=None):
        self.s, self.b, self.cfg, self.real, self.key = store, broker, cfg, real_money, key

    def blocked(self):
        if self.s.get("stopped"): return "serviço parado"
        if self.s.get("paused"): return "entradas pausadas"
        if self.s.get("divergence"): return "divergência com a corretora"
        if self.s.orders("UNKNOWN"): return "ordem com estado desconhecido"
        if self.s.get("unprotected"): return "posição sem proteção confirmada"
        return None

    def submit(self, params, ts, price_now=None, approval=None, now_ts=0):
        oid = params["intent_id"]
        if (b := self.blocked()): return b
        if self.real or self.cfg["MODE"] == "live":             # vale para qualquer corretora que não seja simulada
            bad = verify(approval, params, price_now or 0, now_ts, self.cfg, self.key)
            if bad: return bad[0]
        self.s.db.execute("begin immediate")                    # trava entre processos
        try:
            if self.s.order(oid): self.s.db.execute("rollback"); return "duplicada"
            if any(o["symbol"] == params["symbol"] for o in self.s.orders(*ACTIVE)): self.s.db.execute("rollback"); return "já há ordem ativa no ativo"
            self.s.db.execute("insert into orders(id,symbol,params,status) values(?,?,?,'SUBMITTING')", (oid, params["symbol"], json.dumps(params)))
            self.s.db.execute("commit")
        except Exception:
            self.s.db.execute("rollback"); raise
        try:
            self.b.place_entry(oid, params)
        except BrokerRejected as e:
            self.s.update(oid, status="REJECTED", note=str(e)); self.s.log(ts, "rejeitada", params["symbol"], id=oid, motivo=str(e)); return "rejeitada"
        except (BrokerTimeout, ConnectionError) as e:
            self.s.update(oid, status="UNKNOWN", note=str(e)); self.s.log(ts, "timeout", params["symbol"], id=oid); return "desconhecida"
        self.s.update(oid, status="OPEN"); self.s.log(ts, "enviada", params["symbol"], params=params)
        self.sync(oid, ts); return "enviada"

    def sync(self, oid, ts):
        """Consulta a corretora. NUNCA reenvia. Protege toda quantidade executada, inclusive parcial."""
        try: q = self.b.query(oid)
        except (BrokerTimeout, ConnectionError): self.s.update(oid, status="UNKNOWN"); return
        if q is None:                                           # a corretora confirma que a ordem não existe
            self.s.update(oid, status="NOT_PLACED"); self.s.log(ts, "nao_enviada", self.s.order(oid)["symbol"], id=oid); return
        self.s.update(oid, status=q["status"], filled=q["filled"], avg=q["avg"])
        self.protect(oid, ts)

    def protect(self, oid, ts):
        o = self.s.order(oid); p = json.loads(o["params"]); bad = set(self.s.get("unprotected", []))
        try:
            have = self.b.protected_qty(o["symbol"]); need = o["filled"]
            if have < need: self.b.place_protection(oid + "-p", o["symbol"], need, p["stop"], p["target"]); have = self.b.protected_qty(o["symbol"])
            ok = have >= need
        except (BrokerTimeout, BrokerRejected, ConnectionError): have, ok = 0, False
        self.s.update(oid, protected=have)
        if ok: bad.discard(o["symbol"])
        else: bad.add(o["symbol"]); self.s.log(ts, "ALERTA_sem_protecao", o["symbol"], id=oid, quantidade=o["filled"])
        self.s.set("unprotected", sorted(bad))

    def recover(self, ts, expected):
        """Reinício/desconexão: resolve ordens ativas e compara posições (expected: {ativo: qtd})."""
        for o in self.s.orders(*ACTIVE): self.sync(o["id"], ts)
        try: real = {k: v for k, v in self.b.positions().items() if v}
        except (BrokerTimeout, ConnectionError): real = None
        div = None if real == {k: v for k, v in expected.items() if v} else {"corretora": real, "local": expected}
        self.s.set("divergence", div)
        if div: self.s.log(ts, "ALERTA_divergencia", "", **div)
        return div is None

    def pause(self, ts):
        """Kill switch: bloqueia entradas e cancela só ENTRADAS pendentes. Proteções permanecem."""
        self.s.set("paused", True); n = 0
        for o in self.s.orders("OPEN", "PARTIAL", "UNKNOWN", "SUBMITTING"):
            try: self.b.cancel(o["id"]); n += 1
            except (BrokerTimeout, ConnectionError): self.s.update(o["id"], status="UNKNOWN"); continue
            self.sync(o["id"], ts)
        self.s.log(ts, "PAUSADO", "", entradas_canceladas=n)
    def resume(self, ts): self.s.set("paused", False); self.s.log(ts, "RETOMADO", "")
    def stop_service(self, ts): self.pause(ts); self.s.set("stopped", True); self.s.log(ts, "SERVICO_PARADO", "")
