"""Importação e validação de barras. Só candles fechados; barras interpoladas são descartadas."""
import hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd


class DataError(ValueError):
    pass


def _bars(path):
    out = {}
    for r in json.loads(Path(path).read_text())["data"]["results"]:
        rows = [(b["begins_at"], *(float(b[k + "_price"]) for k in ("open", "high", "low", "close")), b["volume"])
                for b in r["bars"] if not b.get("interpolated")]
        df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
        df["ts"] = pd.to_datetime(df.ts, utc=True)
        out[r["symbol"]] = df.set_index("ts")
    return out


def clean(df, max_move=.6):
    """Remove o trecho anterior a saltos impossíveis e barras com ticks absurdos. Devolve (df, avisos)."""
    notes = []
    if (df[["open", "high", "low", "close"]] <= 0).any().any():
        raise DataError("preço <= 0: ajuste aditivo de dividendos não serve para retornos percentuais")
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise DataError("datas fora de ordem ou duplicadas")
    jump = df.close.pct_change().abs() > max_move
    if jump.any():
        last = df.index[jump][-1]
        notes.append(f"descartadas {(df.index < last).sum()} barras antes do salto de {last.date()}")
        df = df[df.index >= last]
    body_lo, body_hi = df[["open", "close"]].min(axis=1), df[["open", "close"]].max(axis=1)
    bad = (df.low < .6 * body_lo) | (df.high > 1.67 * body_hi)
    if bad.any():
        notes.append("ticks corrigidos para o corpo do candle: " + ", ".join(str(d.date()) for d in df.index[bad]))
        df = df.copy()
        df.loc[bad, "low"], df.loc[bad, "high"] = body_lo[bad], body_hi[bad]
    if ((df.low > body_lo) | (df.high < body_hi)).any() and not bad.any():
        raise DataError("OHLC inconsistente")
    return df, notes


def import_daily(split_files, outdir):
    """Preço ajustado só por split. A série com dividendos do MCP foi descartada: cobre no máximo ~50 pagamentos
    recentes, não acompanha splits posteriores e gera preços negativos. A coluna dividend fica zerada."""
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    split, manifest = {}, {}
    for f in split_files: split.update(_bars(f))
    for s, df in sorted(split.items()):
        df, notes = clean(df)
        df = df.assign(dividend=0.0)
        df.index = df.index.tz_localize(None).normalize(); df.index.name = "date"
        p = outdir / f"{s}.csv"; df.to_csv(p)
        manifest[s] = {"rows": len(df), "first": str(df.index[0].date()), "last": str(df.index[-1].date()),
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "notes": notes}
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    return manifest


def append_daily(files, outdir):
    """Acrescenta barras novas. Exige sobreposição idêntica: se um split mudou o histórico, falha e pede reimportação."""
    new, out, old = {}, {}, load_daily(outdir)
    for f in files: new.update(_bars(f))
    for s, n in new.items():
        n = n.assign(dividend=0.0); n.index = n.index.tz_localize(None).normalize(); n.index.name = "date"; o = old[s]
        both = n.index.intersection(o.index)
        if len(both) == 0: raise DataError(f"{s}: baixe também a última barra já gravada, para conferência")
        if ((n.close[both] / o.close[both] - 1).abs() > .005).any(): raise DataError(f"{s}: histórico mudou (split?); reimporte tudo")
        out[s] = clean(pd.concat([o[~o.index.isin(both)], n[n.index >= both[0]]]).sort_index())[0]
    for s, d in out.items(): d.to_csv(Path(outdir) / f"{s}.csv")   # só grava se todos passaram
    return {s: str(d.index[-1].date()) for s, d in out.items()}


def load_daily(outdir, symbols=None):
    out = {}
    for p in sorted(Path(outdir).glob("*.csv")):
        if symbols is None or p.stem in symbols:
            out[p.stem] = pd.read_csv(p, index_col="date", parse_dates=True)
    if symbols and set(symbols) - set(out):
        raise DataError(f"faltam dados: {sorted(set(symbols) - set(out))}")
    return out


def resample_4h(h1):
    """Barras de 1h (sessão regular, rótulo à esquerda, fuso NY). Bloco 1: até 13:00; bloco 2: 13:00-16:00.
    O MCP entrega barras de 10:00 a 15:00: a meia hora de 9:30 a 10:00 NÃO está na série.
    `end` é o fechamento: a barra só pode ser usada a partir dele."""
    ny = h1.tz_convert("America/New_York")
    key = [ny.index.normalize(), np.where(ny.index.hour < 13, 0, 1)]
    g = ny.groupby(key)
    out = g.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    out["end"] = [d + pd.Timedelta(hours=13 if b == 0 else 16) for d, b in out.index]
    return out.reset_index(drop=True).set_index("end")


def closed_asof(frame_by_end, when):
    """Última barra cujo FECHAMENTO é <= when."""
    f = frame_by_end[frame_by_end.index <= when]
    return None if f.empty else f.iloc[-1]


def check_quote(q, now, cfg):
    """q: price, bid, ask, ts, second_price(opcional). Devolve motivos para NÃO operar."""
    d, bad = cfg["data"], []
    if not q or any(q.get(k) is None for k in ("price", "bid", "ask", "ts")): return ["cotação ausente ou incompleta"]
    if any(not np.isfinite(q[k]) or q[k] <= 0 for k in ("price", "bid", "ask")): return ["cotação inválida"]
    age = (now - q["ts"]).total_seconds()
    if age > d["max_quote_age_seconds"] or age < -5: bad.append(f"cotação vencida ({age:.0f}s)")
    if q["ask"] < q["bid"]: bad.append("bid/ask cruzado")
    elif (q["ask"] - q["bid"]) / q["price"] * 1e4 > d["max_spread_bps"]: bad.append("spread acima do limite")
    s = q.get("second_price")
    if s is not None and abs(s / q["price"] - 1) > d["max_price_divergence"]: bad.append("fontes de preço contraditórias")
    return bad
