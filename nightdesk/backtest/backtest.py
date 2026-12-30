"""Plain-Python tests. No AI in here.

    python -m nightdesk.backtest.backtest evidence            how often, how big (no direction shown)
    python -m nightdesk.backtest.backtest napkin  ND-001      20 events against 20 ordinary periods
    python -m nightdesk.backtest.backtest twins   ND-001      real event against two fake dates and Bitcoin
    python -m nightdesk.backtest.backtest gates   ND-001      3 periods, then ONE look at the hidden 25%

Rules built in: signal on a closed candle, entry at the next open; a coin counts only if it was top-30 the month
before; delisted coins included; stop first if a candle is ambiguous; gaps fill at the worse open; same-family
trades share one slot, as in the live risk wall; every run is written to reports/trials.csv by this program itself.
"""
import csv, datetime as dt, functools, hashlib, importlib, inspect, json, sys
import numpy as np
import pandas as pd
from trading_floor import backtest as tf          # verified data loader shared with Trading Floor
from .. import paths

SPLIT = pd.Timestamp("2025-12-22", tz="UTC")       # first 75% research, last 25% hidden. Never move this date.
START = pd.Timestamp("2023-01-01", tz="UTC")
FEE, SLIP = 0.0005, 0.0005                         # per side; backtests use 3x slippage
RISK, MAX_NOTIONAL = 0.005, 1.0
GATES = dict(profit_factor=1.2, max_drawdown=0.08, trades=120, hidden_trades=30)


def strat(i):
    return importlib.import_module(f"nightdesk.strategies.{i.lower().replace('-', '')}")


def all_ids():
    return sorted(p.stem for p in (paths.ROOT / "strategies").glob("nd*.py"))


def canon(i):
    """ND001, nd-001 and ND-001 are one idea; the ledger and the log only know the card's own ID."""
    return strat(i).CARD["id"]


def fingerprint(i):
    """Changes when the strategy, its helpers or the test program change, so an old pass never covers new code."""
    src = [paths.ROOT / "strategies" / f"{i.lower().replace('-', '')}.py", paths.ROOT / "strategies" / "_common.py", paths.ROOT / "backtest" / "backtest.py", tf.__file__]
    return hashlib.sha256(b"".join(open(f, "rb").read() for f in src)).hexdigest()[:16]


def rules_hash(i):
    """The rules without the card text: a renamed copy has the same hash."""
    m = strat(i)
    return hashlib.sha256((inspect.getsource(m.signals) + json.dumps(m.SETTINGS, sort_keys=True)).encode()).hexdigest()[:16]


def _json(name, default):
    p = paths.REPORTS / name
    return json.loads(p.read_text()) if p.exists() else default


def _save(name, x):
    paths.REPORTS.mkdir(parents=True, exist_ok=True)
    (paths.REPORTS / name).write_text(json.dumps(x, indent=1, default=str))


def log_trial(i, stage, res, passed):
    paths.REPORTS.mkdir(parents=True, exist_ok=True)
    p = paths.REPORTS / "trials.csv"
    new = not p.exists()
    with p.open("a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["utc", "id", "fingerprint", "stage", "passed", "result"])
        w.writerow([dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), i, fingerprint(i), stage, passed, json.dumps(res, default=str)])


def _stage_done(i, stage):
    p = paths.REPORTS / "trials.csv"
    if not p.exists(): return None
    t = pd.read_csv(p)
    t = t[(t.id == i) & (t.stage == stage)]
    return None if t.empty else bool(t.iloc[-1].passed) and t.iloc[-1].fingerprint == fingerprint(i)


@functools.lru_cache(maxsize=None)
def frame(sym, hidden):
    """Research callers never receive a row at or after SPLIT."""
    d = tf.load(sym)
    if not hidden:
        d = d[d.open_time < SPLIT]
    return d.reset_index(drop=True)


def btc_for(d, hidden):
    b = frame("BTCUSDT", hidden).set_index("open_time")
    return b.reindex(d.open_time).reset_index()


def symbols(m):
    u = set().union(*tf.universe().values())
    u = {s for s in u if (tf.DATA / "clean" / f"{s}_1h.parquet").exists()}
    return sorted(u - {"BTCUSDT"} if m.CARD["coins"] == "alts" else u)


@functools.lru_cache(maxsize=None)
def events(i, hidden):
    """Every (symbol, bar, side, strength) that the locked rules fire on."""
    m, uni, rows = strat(i), tf.universe(), []
    for y in symbols(m):
        d = frame(y, hidden)
        if len(d) < 600: continue
        side, power = m.signals(d, btc_for(d, hidden), m.SETTINGS)
        good = (side != 0) & d.ok.to_numpy() & d.atr.notna().to_numpy() & (d.open_time >= START).to_numpy()
        mon = d.open_time.dt.strftime("%Y-%m").to_numpy()
        rows += [(y, k, side[k], power[k], d.open_time.iat[k]) for k in np.flatnonzero(good) if y in uni.get(mon[k], ())]
    return pd.DataFrame(rows, columns=["sym", "bar", "side", "power", "time"]).sort_values(["time", "power"], ascending=[True, False]).reset_index(drop=True)


def trade(d, e, side, s, slip):
    """One trade entered at the open of candle e. Returns (net return, R, exit bar, reason) or None."""
    n = len(d["o"])
    if e < 1 or e >= n or d["v"][e] == 0 or not np.isfinite(d["a"][e - 1]): return None
    last = e + int(s["hold_h"]) - 1
    if last >= n:
        if not d["dead"]: return None               # unfinished at the end of the data
        last = n - 1
    px = d["o"][e] * (1 + side * slip)
    dist = s["stop_atr"] * d["a"][e - 1]
    stop = px - side * dist
    if stop <= 0: return None
    hit = (d["l"][e:last + 1] <= stop) if side > 0 else (d["h"][e:last + 1] >= stop)
    hit &= d["v"][e:last + 1] > 0
    if hit.any():
        j = e + int(np.argmax(hit)); ex, why = (min if side > 0 else max)(stop, d["o"][j]), "stop"
    else:
        j, why = last, "time"
        while j > e and d["v"][j] == 0: j -= 1
        ex = d["c"][j]
    ex *= 1 - side * slip
    fund = -side * (d["fl"] if side > 0 else d["f"])[e + 1:j + 1].sum()
    net = side * (ex / px - 1) - FEE * (1 + ex / px) + fund
    return net, net / (dist / px + 2 * FEE + slip), j, why


@functools.lru_cache(maxsize=None)
def arr(sym, hidden):
    d = frame(sym, hidden)
    ends = d.open_time.iat[-1] < (SPLIT if not hidden else tf.data_end()) - pd.Timedelta(days=3)
    return dict(o=d.open.to_numpy(), h=d.high.to_numpy(), l=d.low.to_numpy(), c=d.close.to_numpy(), v=d.volume.to_numpy(),
                a=d.atr.to_numpy(), f=d.f.to_numpy(), fl=d.f_long.to_numpy(), dead=ends, t=d.open_time.dt.tz_localize(None).to_numpy())


def book(i, a, b, hidden=False, delay=0, slip=3 * SLIP):
    """Trades as the bot would take them: strongest signal first, one position per family at a time."""
    m, out, free = strat(i), [], pd.Timestamp(0, tz="UTC")
    for r in events(i, hidden).itertuples():
        at = r.time + pd.Timedelta(hours=1 + delay)
        if at < a or at < free or at + pd.Timedelta(hours=m.SETTINGS["hold_h"]) > b: continue
        x = arr(r.sym, hidden)
        k = trade(x, r.bar + 1 + delay, r.side, m.SETTINGS, slip)
        if k is None: continue
        end = pd.Timestamp(x["t"][k[2]], tz="UTC") + pd.Timedelta(hours=1)
        out.append((r.sym, at, end, r.side, k[0], k[1], k[3])); free = end
    return pd.DataFrame(out, columns=["sym", "entry", "exit", "side", "net", "r", "why"])


def stats(t):
    if t.empty: return dict(trades=0, avg_r=0.0, total_r=0.0, profit_factor=0.0, max_drawdown=0.0, win_rate=0.0)
    r = t.r.to_numpy()
    size = np.minimum(RISK, MAX_NOTIONAL * np.abs(np.where(r == 0, 0, t.net / np.where(r == 0, 1, r))))
    eq = np.cumprod(1 + size * r)
    dd = 1 - (eq / np.maximum.accumulate(np.r_[1, eq])[1:]).min()
    loss = -(size * r)[r < 0].sum()
    return dict(trades=len(r), avg_r=round(r.mean(), 3), total_r=round(r.sum(), 1), win_rate=round((r > 0).mean(), 3),
                profit_factor=round((size * r)[r > 0].sum() / loss, 2) if loss else 99.0,
                max_drawdown=round(max(dd, 0), 4), account_return=round(eq[-1] - 1, 4))


def clusters(ev, hours):
    """Same-hour signals across coins are one event; events need `hours` between them."""
    keep, last = [], pd.Timestamp(0, tz="UTC")
    for r in ev.itertuples():
        if r.time >= last + pd.Timedelta(hours=hours): keep.append(r.Index); last = r.time
    return ev.loc[keep]


def evidence():
    rows = []
    for k in all_ids():
        i, s = strat(k).CARD["id"], strat(k).SETTINGS
        c = clusters(events(i, False), s["hold_h"])
        mv = [abs(arr(r.sym, False)["c"][min(r.bar + s["hold_h"], len(arr(r.sym, False)["c"]) - 1)] / arr(r.sym, False)["o"][r.bar + 1] - 1)
              for r in c.itertuples() if r.bar + 1 < len(arr(r.sym, False)["o"])]
        cost = 2 * (FEE + SLIP)
        rows.append(dict(id=i, separate_events=len(c), median_size_of_move=round(float(np.median(mv)), 4), times_normal_cost=round(float(np.median(mv)) / cost, 1)))
    return pd.DataFrame(rows)


def napkin(i):
    i = canon(i)
    m, s = strat(i), strat(i).SETTINGS
    ev = events(i, False); h = int(s["hold_h"]); cost = 2 * (FEE + SLIP)
    c = clusters(ev, h)
    c = c[c.time + pd.Timedelta(hours=h + 2) < SPLIT].tail(20)
    rng, real, plain = np.random.default_rng(7), [], []
    for r in c.itertuples():
        x = arr(r.sym, False); o = x["o"]
        if r.bar + 1 + h > len(o): continue
        real.append(r.side * (x["c"][r.bar + h] / o[r.bar + 1] - 1))
        mine = ev[ev.sym == r.sym].bar.to_numpy()
        opts = [r.bar + 24 * q for q in range(-60, 61) if q and 500 < r.bar + 24 * q < len(o) - h - 1 and np.abs(mine - (r.bar + 24 * q)).min() > h]
        if opts:
            z = int(rng.choice(opts)); plain.append(r.side * (x["c"][z + h] / o[z + 1] - 1))
    real, plain = np.array(real), np.array(plain)
    res = dict(events=len(real), moved_as_predicted=int((real > 0).sum()), median_after_cost=round(float(np.median(real)) - cost, 4),
               ordinary_median_after_cost=round(float(np.median(plain)) - cost, 4))
    ok = len(real) == 20 and res["moved_as_predicted"] >= 12 and res["median_after_cost"] > max(0, res["ordinary_median_after_cost"])
    log_trial(i, "napkin", res, ok)
    return res, ok


def twins(i):
    """Fake dates never overlap the real trade. Price-triggered ideas only use later dates: a twin BEFORE a price
    trigger would already contain the move itself. Only events present on both sides are compared."""
    i = canon(i)
    if _stage_done(i, "napkin") is not True: raise SystemExit(f"REFUSED: {i} has not passed the napkin test with these exact rules")
    m, s, ev = strat(i), strat(i).SETTINGS, events(i, False)
    gap = max(24, int(np.ceil(s["hold_h"] / 24) * 24))
    def one(shift, btc=False):
        """Average net result of real and fake over the same events; every hour counts once."""
        rows = []
        for y, g in ev.groupby("sym"):
            if btc and y == "BTCUSDT": continue
            bars, x, z = g.bar.to_numpy(), arr(y, False), arr("BTCUSDT", False)
            for r in g.itertuples():
                if btc: k = trade(z, int(np.searchsorted(z["t"], np.datetime64(r.time.tz_localize(None)))) + 1, r.side, s, SLIP)
                else:
                    f = r.bar + shift
                    if np.abs(np.delete(bars, np.searchsorted(bars, r.bar)) - f).min(initial=9999) < gap: continue
                    k = trade(x, f + 1, r.side, s, SLIP)
                real = trade(x, r.bar + 1, r.side, s, SLIP)
                if k and real: rows.append((r.time, real[0], k[0]))
        q = pd.DataFrame(rows, columns=["t", "real", "fake"]).groupby("t").mean()
        return dict(events=len(q), real=round(float(q.real.mean()), 5), fake=round(float(q.fake.mean()), 5)) if len(q) else dict(events=0, real=0, fake=0)
    res = {f"shift_{h:+d}h": one(h) for h in ((-gap, gap) if m.CARD["calendar"] else (gap, 2 * gap))} | {"bitcoin_same_window": one(0, True)}
    ok = all(x["events"] >= 20 and x["real"] > 0 and x["real"] > x["fake"] for x in res.values())
    log_trial(i, "twins", res, ok)
    return res, ok


def gates(i):
    i = canon(i)
    if _stage_done(i, "twins") is not True: raise SystemExit(f"REFUSED: {i} has not passed the twin test with these exact rules")
    led = _json("holdout_ledger.json", {})
    used = [k for k, v in led.items() if k == i or v.get("rules") == rules_hash(i)]
    if used: raise SystemExit(f"REFUSED: {i} already used its one look at the hidden data (as {used[0]}, {led[used[0]]['utc']})")
    end = min(tf.data_end(), pd.read_parquet(tf.DATA / "clean" / "BTCUSDT_funding.parquet").funding_time.max().ceil("D"))   # no funding data, no test
    step = (SPLIT - START) / 3
    parts = [stats(book(i, START + step * k, START + step * (k + 1))) for k in range(3)]
    whole = stats(book(i, START, SPLIT))
    res = dict(periods=parts, research=whole)
    ok = (sum(p["total_r"] > 0 for p in parts) >= 2 and whole["total_r"] > 0
          and whole["profit_factor"] >= GATES["profit_factor"] and whole["max_drawdown"] <= GATES["max_drawdown"])
    res["expected_total_trades"] = round(whole["trades"] * (1 + (end - SPLIT) / (SPLIT - START)))
    ok = ok and res["expected_total_trades"] >= GATES["trades"]      # too few to judge: keep the hidden look unspent
    log_trial(i, "research", res, ok)
    if not ok: return res, False
    led[i] = dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), fingerprint=fingerprint(i), rules=rules_hash(i)); _save("holdout_ledger.json", led)   # the look is used up BEFORE the data opens
    t = book(i, SPLIT, end, hidden=True); hid = stats(t)
    late = stats(book(i, SPLIT, end, hidden=True, delay=1))
    best = stats(t.drop(t.nlargest(3, "r").index))
    res |= dict(hidden=hid, hidden_one_candle_late=late, hidden_without_best_3=best)
    ok = (hid["profit_factor"] >= GATES["profit_factor"] and hid["max_drawdown"] <= GATES["max_drawdown"] and hid["trades"] >= GATES["hidden_trades"]
          and hid["trades"] + whole["trades"] >= GATES["trades"] and late["total_r"] > 0 and best["total_r"] > 0)
    log_trial(i, "hidden", res, ok)
    if ok:
        p = paths.REPORTS / "winners.csv"; new = not p.exists()
        with p.open("a", newline="") as f:
            w = csv.writer(f)
            if new: w.writerow(["id", "fingerprint", "utc", "research_pf", "hidden_pf", "hidden_trades"])
            w.writerow([i, fingerprint(i), led[i]["utc"], whole["profit_factor"], hid["profit_factor"], hid["trades"]])
    return res, ok


if __name__ == "__main__":
    if paths.STOP.exists(): raise SystemExit("STOP.flag exists: nothing runs")
    if sys.argv[1] == "evidence": print(evidence().to_string(index=False))
    else:
        r, ok = {"napkin": napkin, "twins": twins, "gates": gates}[sys.argv[1]](sys.argv[2].upper())
        print(json.dumps(r, indent=1, default=str)); print("PASS" if ok else "FAIL")
