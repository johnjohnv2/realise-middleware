"""python -m qtrade.cli {import|update|signals|step|status|pause|resume|stop|start|gate}"""
import argparse, json
from datetime import date, datetime, timezone
from . import config, data as D
from .events import Sessions
from .execution import Store
from .paper import PaperTrader

R = config.ROOT


def trader(cfg):
    p = R / "config/strategy.json"
    c = json.loads(p.read_text())
    return PaperTrader(Store(R / "state/paper.db"), cfg, Sessions(R / "config/sessions.json"), c["strategy"], c.get("edge"))


def main(argv=None):
    a = argparse.ArgumentParser(); sp = a.add_subparsers(dest="cmd", required=True)
    i = sp.add_parser("import"); i.add_argument("--split", nargs="+", required=True)
    i = sp.add_parser("update"); i.add_argument("--split", nargs="+", required=True)
    s = sp.add_parser("step"); s.add_argument("--day", required=True); s.add_argument("--research", default=str(R / "state/research.json"))
    s = sp.add_parser("signals"); s.add_argument("--day", required=True)
    for c in ("status", "pause", "resume", "stop", "start", "gate"): sp.add_parser(c)
    x = a.parse_args(argv); cfg = config.load(); now = datetime.now(timezone.utc)
    if x.cmd == "import": out = D.import_daily(x.split, R / "data")
    elif x.cmd == "update": out = D.append_daily(x.split, R / "data")
    elif x.cmd == "signals":                                  # só consulta: mostra quais ativos precisam de pesquisa
        from .signals import features, signal
        st = json.loads((R / "config/strategy.json").read_text())["strategy"]; out = {"sinais": [], "sem_barra": []}
        for sym, d in D.load_daily(R / "data", list(cfg["universe"])).items():
            if x.day not in d.index: out["sem_barra"].append(sym); continue
            d = d[:x.day]
            if signal(d, features(d), st["setup"]).iloc[-1]: out["sinais"].append(sym)
    elif x.cmd == "gate": out = {"modo_real": "BLOQUEADO", "motivos": config.live_blockers(cfg, json.loads((R / "config/capabilities.json").read_text()))}
    else:
        t = trader(cfg)
        if x.cmd == "step":
            from pathlib import Path
            rp = Path(x.research); research = json.loads(rp.read_text()) if rp.exists() else {}
            out = t.step(date.fromisoformat(x.day), D.load_daily(R / "data"), research, json.loads((R / "config/macro_calendar.json").read_text()), now)
        elif x.cmd == "pause": t.om.pause(now); out = "pausado; proteções mantidas"
        elif x.cmd == "resume": t.om.resume(now); out = "retomado"
        elif x.cmd == "stop": t.om.stop_service(now); out = "serviço parado; proteções mantidas"
        elif x.cmd == "start": t.s.set("stopped", False); out = "serviço liberado (continua pausado até `resume`)"
        else: out = t.summary()
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__": main()
