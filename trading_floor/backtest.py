"""Strategist's test bench: 90-day backtest + separate out-of-sample check.

Rules of honesty built in:
- signal on a closed bar, entry on the NEXT bar's open
- a coin is only tradable if it was top-30 by volume in the PREVIOUS month
- stop and target in the same bar counts as a stop; gaps fill at the worse open
- zero-volume bars are never a signal or a fill
- fees, slippage and real funding are charged
"""
import functools, hashlib, json, os
from pathlib import Path
import numpy as np
import pandas as pd

DATA = Path(os.environ.get("TF_DATA", Path(__file__).resolve().parents[1] / "data"))
FEE, SLIP = 0.0005, 0.0005          # per side
IS_DAYS, OOS_DAYS = 90, 365
GATES = {"min_trades": 50, "min_avg_r": 0.15}   # thresholds from playbook.md

# Only these families and parameters exist. side: +1 long, -1 short.
FAMILIES = {
    "breakout":       {"side": 1,  "look_d": 20, "vol_x": 2.0, "atr_x": 2.0, "rr": 2.0, "hold_h": 120},
    "breakdown":      {"side": -1, "look_d": 20, "vol_x": 2.0, "atr_x": 2.0, "rr": 2.0, "hold_h": 120},
    "flush_buy":      {"side": 1,  "drop": 0.08, "vol_x": 4.0, "atr_x": 1.0, "rr": 2.0, "hold_h": 48},
    "funding_fade":   {"side": -1, "ann": 0.30, "stretch": 2.0, "atr_x": 2.0, "rr": 2.0, "hold_h": 72},
    "funding_squeeze":{"side": 1,  "ann": -0.30, "atr_x": 2.0, "rr": 2.0, "hold_h": 72},
}


def make_spec(family, **over):
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family}; choose from {list(FAMILIES)}")
    bad = set(over) - set(FAMILIES[family]) | ({"side"} & set(over))
    if bad:
        raise ValueError(f"parameters not allowed for {family}: {sorted(bad)}")
    s = {"family": family, **FAMILIES[family], **over}
    if min(s["atr_x"], s["rr"], s["hold_h"]) <= 0:
        raise ValueError("atr_x, rr and hold_h must be positive")
    if s.get("look_d", 1) not in range(1, 21):
        raise ValueError("look_d must be 1 to 20 (the gap check covers 20 days)")
    return s


def spec_id(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]


@functools.lru_cache(maxsize=None)
def universe():
    u = pd.read_csv(DATA / "universe.csv")
    out = {}
    for m, g in u.groupby("month"):
        out[str(pd.Period(m) + 1)] = frozenset(g.symbol)   # known only after the month closed
    return out


@functools.lru_cache(maxsize=None)
def load(sym):
    d = pd.read_parquet(DATA / "clean" / f"{sym}_1h.parquet")
    top = DATA / "topup" / f"{sym}_1h.parquet"               # days after the last monthly file
    if top.exists():
        d = pd.concat([d, pd.read_parquet(top)]).drop_duplicates("open_time", keep="first")
    d = d.sort_values("open_time").reset_index(drop=True)
    fp = DATA / "clean" / f"{sym}_funding.parquet"
    return prepare(d, pd.read_parquet(fp) if fp.exists() else None)


def prepare(d, funding=None):
    d = d.astype({c: "float64" for c in ["open", "high", "low", "close", "volume"]})
    pc = d.close.shift()
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(24 * 14).mean() * np.sqrt(24)      # hourly ATR scaled to about one day
    d["vol_n"] = d.volume / d.volume.rolling(24 * 20).mean().shift()
    d["sma20"] = d.close.rolling(24 * 20).mean()
    d["f"], d["f_long"], d["fann"] = 0.0, 0.0, np.nan
    if funding is not None:
        f = funding.dropna().sort_values("funding_time")
        t = f.funding_time.dt.floor("h")
        gap = t.diff().dt.total_seconds().div(3600).clip(1, 8).fillna(8)
        f = pd.DataFrame({"open_time": t, "r": f.funding_rate.astype(float), "a": f.funding_rate * 8760 / gap}).drop_duplicates("open_time")
        f["open_time"] = f.open_time.astype(d.open_time.dtype)
        m = d[["open_time"]].merge(f, on="open_time", how="left")
        d["f"] = m.r.fillna(0).values
        d["fann"] = m.a.ffill(limit=8).values
        # not published yet: charge the usual 0.01% per 8 hours to longs, credit shorts nothing
        late = (d.open_time > t.iloc[-1] + pd.Timedelta(hours=8)) & (d.open_time.dt.hour % 8 == 0)
        d["f_long"] = d.f.where(~late, 0.0001)
    # no indicator may span a data gap
    d["ok"] = (d.volume > 0) & ((d.open_time - d.open_time.shift(480)) == pd.Timedelta(hours=480))
    return d


def signals(d, s):
    fam, c = s["family"], d.close
    if fam == "breakout":
        x = (c > d.high.rolling(24 * s["look_d"]).max().shift()) & (d.vol_n > s["vol_x"])
    elif fam == "breakdown":
        x = (c < d.low.rolling(24 * s["look_d"]).min().shift()) & (d.vol_n > s["vol_x"])
    elif fam == "flush_buy":
        fl = (c / d.open - 1 <= -s["drop"]) & (d.vol_n > s["vol_x"])
        x = fl.shift(fill_value=False) & (c > (d.high.shift() + d.low.shift()) / 2)
    elif fam == "funding_fade":
        x = (d.fann > s["ann"]) & (c > d.sma20 + s["stretch"] * d.atr) & (c < d.low.shift(1).rolling(4).min())
    else:
        lo = d.low.rolling(4).min()
        x = (d.fann < s["ann"]) & (lo > lo.shift(4)) & (c > d.high.shift().rolling(4).max())
    return (x & d.ok & d.atr.notna()).to_numpy()


def run_symbol(sym, s, start, end):
    d = load(sym)
    uni, side = universe(), s["side"]
    sig, t = signals(d, s), d.open_time
    o, h, l, c, atr, f, vol = (d[k].to_numpy() for k in ["open", "high", "low", "close", "atr", "f_long" if side > 0 else "f", "volume"])
    month = t.dt.strftime("%Y-%m").to_numpy()
    ts = t.dt.tz_localize(None).to_numpy()
    lo, hi = np.searchsorted(ts, np.datetime64(start.tz_localize(None))), np.searchsorted(ts, np.datetime64(end.tz_localize(None)))
    out, free = [], lo
    ends_early = hi == len(d) and ts[-1] + np.timedelta64(1, "h") < np.datetime64(end.tz_localize(None))   # delisted inside the window
    for i in np.flatnonzero(sig[:hi]):
        e = i + 1
        if i < free or i < lo or e >= hi or (e + s["hold_h"] > hi and not ends_early) or vol[e] == 0 or sym not in uni.get(month[e], ()):
            continue
        px = o[e] * (1 + side * SLIP)
        dist = s["atr_x"] * atr[i]
        stop, tgt = px - side * dist, px + side * dist * s["rr"]
        if stop <= 0 or tgt <= 0:
            continue
        ex, why, last = None, "time", min(e + s["hold_h"], hi) - 1
        for j in range(e, last + 1):
            if vol[j] == 0:
                continue
            if (l[j] <= stop) if side > 0 else (h[j] >= stop):
                ex, why = (min(stop, o[j]) if side > 0 else max(stop, o[j])), "stop"; break
            if (h[j] >= tgt) if side > 0 else (l[j] <= tgt):
                ex, why = tgt, "target"; break
        if ex is None:
            j = last
            while vol[j] == 0 and j + 1 < hi:        # no trade in that hour: wait for the next real one
                j += 1
            while vol[j] == 0:                       # never traded again: last real price
                j -= 1
            ex = c[j]
        ex *= 1 - side * SLIP
        fund = -side * f[e + 1:j + 1].sum()
        net = side * (ex / px - 1) - FEE * (1 + ex / px) + fund
        out.append((sym, ts[e], net / (dist / px), net, why, j - e + 1))
        free = j + 1
    return out


def data_end(spec=None):
    """End of usable data. Funding is only published per month, so funding setups end earlier than price setups."""
    end = load("BTCUSDT").open_time.iloc[-1] + pd.Timedelta(hours=1)
    if spec and spec["family"].startswith("funding"):
        f = pd.read_parquet(DATA / "clean" / "BTCUSDT_funding.parquet").funding_time.max().ceil("D")
        end = min(end, f.tz_convert(end.tz))
    return end


def run(s, start, end):
    syms = sorted({x for m, v in universe().items() if str(start)[:7] <= m <= str(end)[:7] for x in v})
    rows = [r for y in syms if (DATA / "clean" / f"{y}_1h.parquet").exists() for r in run_symbol(y, s, start, end)]
    return pd.DataFrame(rows, columns=["symbol", "entry", "r", "net", "why", "hours"])


def summarize(t, start, end):
    n = len(t)
    res = {"from": str(start)[:10], "to": str(end)[:10], "trades": n}
    if n:
        r = t.r.to_numpy()
        wk = t.groupby(t.entry.dt.to_period("W")).r.sum() if n else None
        res |= {"avg_r": round(float(r.mean()), 3), "win_rate": round(float((r > 0).mean()), 3),
                "total_r": round(float(r.sum()), 1), "worst_r": round(float(r.min()), 2),
                "avg_r_without_best_5": round(float(np.sort(r)[:-5].mean()), 3) if n > 5 else None,
                "weeks_positive": round(float((wk > 0).mean()), 2)}
    res["pass"] = bool(n >= GATES["min_trades"] and res.get("avg_r", -9) >= GATES["min_avg_r"])
    return res


def windows(end=None):
    end = end or data_end()
    mid = end - pd.Timedelta(days=IS_DAYS)
    return (mid, end), (mid - pd.Timedelta(days=OOS_DAYS), mid)


def in_sample(spec):
    (a, b), _ = windows(data_end(spec))
    return summarize(run(spec, a, b), a, b)


def out_of_sample(spec):
    _, (a, b) = windows(data_end(spec))
    return summarize(run(spec, a, b), a, b)


def live_setup(spec, hourly, funding_ann):
    """Is the tested signal firing on the last closed hour? Returns the ATR for its stop, or None."""
    d = prepare(hourly)
    d["fann"] = funding_ann
    return float(d.atr.iloc[-1]) if len(d) > 505 and signals(d, spec)[-1] else None
