"""Bloqueio por notícias, resultados e macro. A pesquisa (feita com IA) entra só como DADO estruturado:
campos desconhecidos são recusados e nenhum texto é interpretado como regra ou permissão."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path

PACKET_KEYS = {"symbol", "collected_at", "items", "earnings", "sentiment", "blocking_event"}
ITEM_KEYS = {"source", "url", "headline", "published_at"}


def _dt(s):
    d = datetime.fromisoformat(s)
    if d.tzinfo is None: raise ValueError("horário sem fuso")
    return d


def check_research(p, symbol, now, horizon_end, cfg):
    if not p: return ["pesquisa do ativo ausente"]
    try:
        if set(p) - PACKET_KEYS: return [f"campos não permitidos na pesquisa: {sorted(set(p) - PACKET_KEYS)}"]
        if p["symbol"] != symbol: return ["pesquisa de outro ativo"]
        age = now - _dt(p["collected_at"])
        if age > timedelta(hours=cfg["events"]["research_max_age_hours"]) or age < timedelta(0): return ["pesquisa vencida ou com data futura"]
        if not p["items"]: return ["nenhuma fonte de notícia registrada"]
        for it in p["items"]:
            if set(it) != ITEM_KEYS or not all(it.values()): return ["fonte sem origem, link, título ou data"]
            if _dt(it["published_at"]) > now: return ["notícia com data futura"]
        if not isinstance(p["blocking_event"], bool): return ["blocking_event deve ser true/false"]
        if p["blocking_event"]: return ["evento relevante no ativo"]
        e = p["earnings"]
        if e["status"] == "not_applicable": return []           # ETF
        if e["status"] != "scheduled": return ["data de resultados desconhecida"]
        d = date.fromisoformat(e["date"])
        if d < now.date(): return ["data de resultados desatualizada"]
        return ["resultados durante o período previsto"] if d <= horizon_end else []
    except (KeyError, TypeError, ValueError) as ex:
        return [f"pesquisa malformada: {type(ex).__name__}"]


def check_macro(cal, group, day, cfg):
    """Devolve (motivos de bloqueio, fator de risco)."""
    e = cfg["events"]
    if not cal: return ["calendário macro ausente"], 0.
    ahead = max(e["macro_block_days_ahead"], e["macro_reduce_days_ahead"])
    if not date.fromisoformat(cal["coverage_from"]) <= day or day + timedelta(days=ahead) > date.fromisoformat(cal["coverage_until"]):
        return ["calendário macro não cobre a data"], 0.
    factor = 1.
    for ev in cal["events"]:
        if ev["impact"] != "high" or not ({"*", group} & set(ev["groups"])): continue
        n = (date.fromisoformat(ev["date"]) - day).days
        if 0 <= n <= e["macro_block_days_ahead"]: return [f"evento macro de alto impacto: {ev['name']}"], 0.
        if 0 < n <= e["macro_reduce_days_ahead"]: factor = e["macro_reduce_factor"]
    return [], factor


class Sessions:
    def __init__(self, path):
        d = json.loads(Path(path).read_text()); self.h = set(d["holidays"]); self.until = date.fromisoformat(d["valid_until"])
    def is_open(self, d):
        if d > self.until: raise ValueError("calendário de pregões vencido")
        return d.weekday() < 5 and str(d) not in self.h
    def next(self, d):
        d += timedelta(days=1)
        while not self.is_open(d): d += timedelta(days=1)
        return d
