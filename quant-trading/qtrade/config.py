"""Carga da configuração com tetos fixos no código (config só pode reduzir)."""
import hashlib, json
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
# Aumentar um teto exige alterar este arquivo e passar por revisão humana.
HARD_CAPS = {"risk_per_trade": .01, "max_total_open_risk": .05, "max_asset_exposure": .25,
             "max_group_exposure": .50, "max_portfolio_exposure": 1.0, "max_positions": 10,
             "max_correlation": .90, "daily_loss_limit": .02, "weekly_loss_limit": .05,
             "max_drawdown": .15}
HARD_FLOORS = {"min_net_reward_risk": 2.0, "quantity_increment": 1}


class ConfigError(ValueError):
    pass


def validate(cfg):
    r = cfg["risk"]
    for k, cap in HARD_CAPS.items():
        v = r.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= cap:
            raise ConfigError(f"risk.{k}={v!r} fora de (0, {cap}]")
    for k, floor in HARD_FLOORS.items():
        if not isinstance(r.get(k), (int, float)) or r[k] < floor:
            raise ConfigError(f"risk.{k}={r.get(k)!r} abaixo do mínimo {floor}")
    if cfg["MODE"] not in ("paper", "live"):
        raise ConfigError("MODE inválido")
    if not cfg.get("REQUIRE_APPROVAL") is True:
        raise ConfigError("REQUIRE_APPROVAL deve ser true nesta versão")
    if any(v < 0 for v in cfg["costs"].values()):
        raise ConfigError("custos negativos")
    return cfg


def load(path=None):
    return validate(yaml.safe_load(Path(path or ROOT / "config/config.yaml").read_text()))


def config_hash(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]


def live_blockers(cfg, caps):
    """Lista o que impede o modo real. Lista vazia ainda exigiria um adaptador, que não existe."""
    b = ["não existe adaptador de corretora real nesta versão"]
    if cfg["MODE"] != "live": b.append("MODE != live")
    if not cfg["LIVE_TRADING_ENABLED"]: b.append("LIVE_TRADING_ENABLED=false")
    if not caps.get("validated_strategy"): b.append("nenhuma estratégia aprovada fora da amostra")
    if not caps.get("can_place_entry"): b.append("ferramenta de ordem de entrada indisponível")
    if not caps.get("can_place_oco"): b.append("proteção OCO indisponível")
    if not caps.get("atomic_bracket"): b.append("entrada e proteção não são atômicas (há janela sem stop)")
    if not caps.get("human_limits_confirmed"): b.append("capital, ativos, horizonte e limites não confirmados pelo titular")
    return b
