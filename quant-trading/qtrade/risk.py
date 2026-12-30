"""Gestão de risco determinística. Nenhuma função aceita parâmetro vindo de texto ou de modelo de IA."""
from dataclasses import dataclass, field
import math
from .fills import sell_price


@dataclass
class Position:
    symbol: str; qty: float; entry: float; stop: float; target: float; group: str
    price: float = 0.0

    @property
    def value(self): return self.qty * (self.price or self.entry)


@dataclass
class NavTracker:
    """Cota do patrimônio: depósitos e retiradas mudam unidades, nunca o desempenho."""
    units: float; nav: float = 1.0; day_nav: float = 1.0; week_nav: float = 1.0; peak: float = 1.0

    def mark(self, equity): self.nav = equity / self.units; self.peak = max(self.peak, self.nav)
    def flow(self, amount):
        new_units = self.units + amount / self.nav
        if new_units <= 0: raise ValueError("retirada maior que o patrimônio")
        self.units = new_units
    def new_day(self): self.day_nav = self.nav
    def new_week(self): self.week_nav = self.nav


@dataclass
class Sizing:
    qty: float; risk: float; reasons: list = field(default_factory=list)


class RiskManager:
    def __init__(self, cfg): self.r, self.costs = cfg["risk"], cfg["costs"]

    def halts(self, t):
        h = []
        if t.nav <= t.day_nav * (1 - self.r["daily_loss_limit"]): h.append("limite de perda diária")
        if t.nav <= t.week_nav * (1 - self.r["weekly_loss_limit"]): h.append("limite de perda semanal")
        if t.nav <= t.peak * (1 - self.r["max_drawdown"]): h.append("drawdown máximo")
        return h

    def unit_loss(self, entry, stop): return entry - sell_price(stop, self.costs, True)

    def open_risk(self, positions):
        """Risco ainda aberto a partir do preço de mercado atual até o stop."""
        return sum(max(0.0, p.qty * self.unit_loss(p.price or p.entry, p.stop)) for p in positions)

    def size(self, symbol, group, entry, stop, target, equity, cash, positions, pending=(), correlations=None,
             tracker=None, risk_factor=1.0):
        r, held = self.r, [*positions, *pending]
        no = lambda *why: Sizing(0, 0, list(why))
        if not all(map(math.isfinite, (entry, stop, target, equity, cash))) or not 0 < stop < entry < target:
            return no("parâmetros inválidos")
        if not 0 < risk_factor <= 1: return no("fator de risco não pode aumentar o risco")
        if tracker and (h := self.halts(tracker)): return no(*h)
        if any(p.symbol == symbol for p in held): return no("já existe posição ou ordem no ativo")
        if len(held) >= r["max_positions"]: return no("número máximo de posições")
        loss = self.unit_loss(entry, stop)
        rr = (sell_price(target, self.costs) - entry) / loss
        if rr < r["min_net_reward_risk"]: return no(f"alvo/risco líquido {rr:.2f} abaixo do mínimo")
        for p in held:
            if (correlations or {}).get(p.symbol, 0) > r["max_correlation"]: return no(f"correlação alta com {p.symbol}")
        room = {
            "risco por operação": equity * r["risk_per_trade"] * risk_factor / loss,
            "risco total": (equity * r["max_total_open_risk"] - self.open_risk(held)) / loss,
            "exposição por ativo": equity * r["max_asset_exposure"] / entry,
            "exposição por grupo": (equity * r["max_group_exposure"] - sum(p.value for p in held if p.group == group)) / entry,
            "exposição total": (equity * r["max_portfolio_exposure"] - sum(p.value for p in held)) / entry,
            "caixa": (cash - sum(p.value for p in pending)) / entry}
        binding = min(room, key=room.get); inc = r["quantity_increment"]
        qty = math.floor(max(0, room[binding]) / inc + 1e-9) * inc
        return Sizing(qty, qty * loss, [f"limitado por {binding}"]) if qty > 0 else no(f"quantidade zero: {binding}")


def tighten_stop(old, new):
    if new < old: raise ValueError("stop de compra não pode ser afastado")
    return new
