"""Aprovação humana, específica e com validade. Assinada com uma chave que só o titular deve ter
(QTRADE_APPROVAL_KEY). O processo que gera ordens só VERIFICA; nunca deve rodar `sign`."""
import hashlib, hmac, json

FIELDS = ("intent_id", "symbol", "side", "qty", "entry", "stop", "target", "max_risk")


def _msg(params, expires): return json.dumps([[params[k] for k in FIELDS], expires]).encode()


def sign(params, now_ts, cfg, key):
    if not key or len(key) < 16: raise ValueError("chave de aprovação ausente ou curta")
    exp = now_ts + cfg["approval"]["ttl_seconds"]
    return {"params": {k: params[k] for k in FIELDS}, "expires": exp,
            "sig": hmac.new(key.encode(), _msg(params, exp), hashlib.sha256).hexdigest()}


def verify(appr, params, price_now, now_ts, cfg, key):
    if not appr: return ["sem aprovação"]
    if not key: return ["chave de aprovação indisponível"]
    good = hmac.new(key.encode(), _msg(appr["params"], appr["expires"]), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, appr["sig"]): return ["assinatura inválida"]
    if now_ts > appr["expires"]: return ["aprovação expirada"]
    if any(appr["params"][k] != params[k] for k in FIELDS): return ["parâmetros mudaram depois da aprovação"]
    if abs(price_now / params["entry"] - 1) > cfg["approval"]["max_price_drift"]: return ["preço mudou depois da aprovação"]
    return []
