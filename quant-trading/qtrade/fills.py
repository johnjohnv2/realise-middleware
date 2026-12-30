"""Regras de execução usadas igualmente no backtest e no paper."""


def buy_price(p, costs, mult=1): return p * (1 + mult * costs["spread_slippage_bps"] / 1e4)


def sell_price(p, costs, stop=False, mult=1):
    bps = costs["spread_slippage_bps"] + (costs["stop_extra_slippage_bps"] if stop else 0)
    return p * (1 - mult * bps / 1e4 - costs["sell_fee_bps"] / 1e4)


def exit_check(o, h, l, stop, target, entry_day=False):
    """Preço bruto e motivo. Stop e alvo no mesmo candle: assume stop. Gap abaixo do stop: executa na abertura."""
    if not entry_day and o <= stop: return o, "gap_stop"
    if l <= stop: return stop, "stop"
    if h >= target: return target, "alvo"
    return None


def net_reward_risk(entry, stop, target, costs, mult=1):
    """entry já inclui custo de compra."""
    risk = entry - sell_price(stop, costs, True, mult)
    return (sell_price(target, costs, False, mult) - entry) / risk if risk > 0 else 0.0
