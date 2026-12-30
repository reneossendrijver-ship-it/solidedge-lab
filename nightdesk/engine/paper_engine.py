"""Paper engine. No AI, no keys, no real orders: there is no code here that can place one.

    python -m nightdesk.engine.paper_engine once        one pass (for a scheduler)
    python -m nightdesk.engine.paper_engine loop        stay on: exits every minute, signals every hour
    python -m nightdesk.engine.paper_engine approve ND-001     only Rene
    python -m nightdesk.engine.paper_engine status
"""
import contextlib, csv, datetime as dt, fcntl, json, os, sys, time
import numpy as np
import pandas as pd
from .. import paths
from ..backtest import backtest as bt
from ..risk import risk_wall as wall

FEE, SLIP, WINDOW_MIN = 0.0005, 0.0005, 60
TRADE_COLS = ["id", "strategy", "family", "sym", "side", "entry_utc", "entry", "stop", "notional", "risk_eur", "exit_utc", "exit", "why", "pnl_eur", "r", "moved_as_predicted"]
SKIP_COLS = ["id", "strategy", "sym", "side", "signal_utc", "reason", "status", "imaginary_net", "imaginary_r", "exit_why"]


def utc(): return dt.datetime.now(dt.timezone.utc)


def append(name, cols, row):
    paths.REPORTS.mkdir(parents=True, exist_ok=True)
    p = paths.REPORTS / name; new = not p.exists()
    with p.open("a", newline="") as f:
        w = csv.DictWriter(f, cols)
        if new: w.writeheader()
        w.writerow(row)


@contextlib.contextmanager
def only_one():
    """Two engines on one state folder would double every trade."""
    paths.STATE.mkdir(parents=True, exist_ok=True)
    with (paths.STATE / ".engine.lock").open("w") as f:
        try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: raise SystemExit("another engine is already running")
        yield


class Engine:
    def __init__(self, feed, clock=utc):
        self.feed, self.clock, self.file = feed, clock, paths.STATE / "engine.json"
        b = wall.LIMITS["paper_balance_eur"]
        self.s = json.loads(self.file.read_text()) if self.file.exists() else dict(
            cash=b, peak=b, day="", day_start=b, week="", week_start=b, open=[], seen={}, shadows=[], cursor={}, paused={}, spreads={}, done=[])
        self.log = []

    def save(self):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp"); tmp.write_text(json.dumps(self.s, indent=1)); os.replace(tmp, self.file)
        # the CSV is rebuilt from saved state, so a crash between the two can never lose or double a row
        have = set(pd.read_csv(paths.REPORTS / "paper_trades.csv").id) if (paths.REPORTS / "paper_trades.csv").exists() else set()
        for t in self.s["done"]:
            if t["id"] not in have: append("paper_trades.csv", TRADE_COLS, {k: t[k] for k in TRADE_COLS})

    def winners(self):
        p = paths.REPORTS / "winners.csv"
        w = paths.IDEAS / "watch.json"                      # too rare to judge: imaginary trades only, can never be approved
        out = [(i, False) for i in json.loads(w.read_text())] if w.exists() else []
        if not p.exists(): return out
        ok = bt._json("approvals.json", {})
        for r in pd.read_csv(p).itertuples():
            if bt.fingerprint(r.id) != r.fingerprint: self.log.append(f"{r.id}: rules changed after testing, ignored"); continue
            out.append((r.id, ok.get(r.id, {}).get("fingerprint") == r.fingerprint))
        return out

    # ---- exits: always allowed, also with STOP.flag ----
    def exits(self):
        now, marks = self.clock(), {}
        for t in list(self.s["open"]):
            try: q, bars = self.feed.book(t["sym"]), self.feed.minutes(t["sym"], t["checked"])
            except Exception as e: self.log.append(f"{t['id']}: no price, stop could not be checked ({e})"); continue
            hit = next((b for b in bars if (b["l"] <= t["stop"] if t["side"] > 0 else b["h"] >= t["stop"])), None)
            if hit: self.close(t, (min if t["side"] > 0 else max)(t["stop"], hit["o"]), "stop", hit["t"])
            elif now.timestamp() - q["time"] > wall.LIMITS["max_price_age_sec"]: self.log.append(f"{t['id']}: price is stale, exit waits")
            elif (q["bid"] <= t["stop"]) if t["side"] > 0 else (q["ask"] >= t["stop"]): self.close(t, q["bid"] if t["side"] > 0 else q["ask"], "stop", now.timestamp())
            elif now.timestamp() >= t["due"]: self.close(t, q["bid"] if t["side"] > 0 else q["ask"], "time", now.timestamp())
            else:
                if bars: t["checked"] = bars[-1]["t"]
                marks[t["id"]] = q["mid"]
            self.save()
        return marks

    def close(self, t, px, why, at):
        px *= 1 - t["side"] * SLIP
        fund, first = 0.0, t["entry_ts"]
        try:
            f = self.feed.frame(t["sym"]); w = f[(f.open_time > pd.Timestamp(first, unit="s", tz="UTC")) & (f.open_time <= pd.Timestamp(at, unit="s", tz="UTC"))]
            fund = -t["side"] * float(w.f.sum())
        except Exception as e: self.log.append(f"{t['id']}: funding cost missing ({e})")
        move = t["side"] * (px / t["entry"] - 1)
        pnl = t["notional"] * (move - FEE * (1 + px / t["entry"]) + fund)
        self.s["cash"] += pnl; self.s["open"].remove(t)
        self.s["done"].append({**{k: t[k] for k in TRADE_COLS[:10]}, "exit_utc": dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(timespec="seconds"), "exit": px,
                               "why": why, "pnl_eur": round(pnl, 2), "r": round(pnl / t["risk_eur"], 3), "moved_as_predicted": move > 0})
        self.log.append(f"{t['id']}: closed ({why}), EUR {pnl:+.2f}")
        mine = [x for x in self.s["done"] if x["strategy"] == t["strategy"]]
        if len(mine) % 20 == 0:                             # health check after every 20 closed trades
            last = mine[-20:]; right, avg = sum(x["moved_as_predicted"] for x in last), sum(x["pnl_eur"] for x in last) / 20
            if right < 10 and avg < 0:
                self.s["paused"][t["strategy"]] = f"{right}/20 moved as predicted, average EUR {avg:.2f}"
                self.log.append(f"{t['strategy']}: PAUSED, {self.s['paused'][t['strategy']]}")

    def account(self, marks):
        s, now = self.s, self.clock()
        eq = s["cash"] + sum(t["notional"] * t["side"] * (marks.get(t["id"], t["entry"]) / t["entry"] - 1) for t in s["open"])
        day, week = now.strftime("%Y-%m-%d"), now.strftime("%G-W%V")
        if s["day"] != day: s["day"], s["day_start"] = day, eq
        if s["week"] != week: s["week"], s["week_start"] = week, eq
        s["peak"] = max(s["peak"], eq)
        return dict(equity=eq, peak=s["peak"], day_start=s["day_start"], week_start=s["week_start"])

    # ---- entries ----
    def skip(self, i, c, why):
        self.s["shadows"].append(dict(id=c["id"], strategy=i, sym=c["sym"], side=c["side"], signal=c["bar"]))
        append("skipped.csv", SKIP_COLS, dict(id=c["id"], strategy=i, sym=c["sym"], side=c["side"], signal_utc=c["bar"], reason=why, status="skipped"))

    def signals(self, marks):
        now, wins = self.clock(), self.winners()
        frames, last = {}, pd.Timestamp(now).floor("h") - pd.Timedelta(hours=1)          # newest closed candle
        if wins and any(self.s["cursor"].get(i, "") < last.isoformat() for i, _ in wins):
            for y in sorted(set(self.feed.universe()) | {"BTCUSDT"}):
                try: frames[y] = self.feed.frame(y)
                except Exception as e: self.log.append(f"{y}: skipped this hour, {e}")
            for y in frames:
                try: q = self.feed.book(y); self.s["spreads"][y] = (self.s["spreads"].get(y, []) + [[now.timestamp(), q["spread"]]])[-400:]
                except Exception: pass
        for i, approved in wins:
            m, cur = bt.strat(i), self.s["cursor"].get(i)
            since = pd.Timestamp(cur) if cur else last - pd.Timedelta(hours=1)
            if since >= last: continue
            if "BTCUSDT" not in frames: self.log.append(f"{i}: no Bitcoin data, will retry"); continue
            cands = []
            for y, d in frames.items():
                if y == "BTCUSDT" and (m.CARD["coins"] == "alts"): continue
                b = frames["BTCUSDT"].set_index("open_time").reindex(d.open_time).reset_index()
                side, power = m.signals(d, b, m.SETTINGS)
                for k in np.flatnonzero((side != 0) & d.ok.to_numpy() & d.atr.notna().to_numpy() & (d.open_time > since).to_numpy() & (d.open_time <= last).to_numpy()):
                    t = d.open_time.iat[k]
                    cands.append(dict(id=f"{i}-{y}-{t:%Y%m%d%H}", sym=y, side=int(side[k]), power=float(power[k]), bar=t.isoformat(), atr=float(d.atr.iat[k]), t=t))
            for c in sorted(cands, key=lambda c: (c["t"], -c["power"])):
                if c["id"] in self.s["seen"]: continue
                self.s["seen"][c["id"]] = now.timestamp(); self.save()                    # remembered before anything else happens
                age = (now - (c["t"].to_pydatetime() + dt.timedelta(hours=1))).total_seconds() / 60
                if not approved: self.skip(i, c, "not approved")
                elif i in self.s["paused"]: self.skip(i, c, "strategy paused")
                elif age > WINDOW_MIN: self.skip(i, c, f"expired, {age:.0f} minutes old")
                else: self.enter(i, m, c, marks)
            self.s["cursor"][i] = last.isoformat()
        self.shadows(frames)
        self.s["seen"] = {k: v for k, v in self.s["seen"].items() if v > now.timestamp() - 40 * 86400}
        self.save()

    def enter(self, i, m, c, marks):
        now = self.clock()
        try: q = self.feed.book(c["sym"])
        except Exception as e: return self.skip(i, c, f"no price: {e}")
        px = (q["ask"] if c["side"] > 0 else q["bid"]) * (1 + c["side"] * SLIP)
        stop = px - c["side"] * m.SETTINGS["stop_atr"] * c["atr"]
        order = dict(id=c["id"], family=m.CARD["family"], side=c["side"], entry=px, stop=stop, spread=q["spread"], price_time=q["time"],
                     spreads=[v for t, v in self.s["spreads"].get(c["sym"], []) if t > now.timestamp() - 7 * 86400])
        size, why = wall.check(order, self.account(marks), self.s["open"], now)
        if why: return self.skip(i, c, why)
        risk = size * (abs(px - stop) / px + wall.COST)
        self.s["open"].append(dict(id=c["id"], strategy=i, family=m.CARD["family"], sym=c["sym"], side=c["side"], entry_utc=now.isoformat(timespec="seconds"), entry=px, stop=stop,
                                   notional=round(size, 2), risk_eur=round(risk, 2), entry_ts=now.timestamp(), checked=now.timestamp(), due=now.timestamp() + m.SETTINGS["hold_h"] * 3600))
        self.save(); self.log.append(f"{c['id']}: opened, EUR {size:.0f}, at most EUR {risk:.0f} at risk")

    def shadows(self, frames):
        """Skipped signals finish as imaginary trades. They never touch the paper balance."""
        for x in list(self.s["shadows"]):
            d = frames.get(x["sym"])
            if d is None: continue
            k = np.flatnonzero((d.open_time == pd.Timestamp(x["signal"])).to_numpy())
            if not len(k): 
                if d.open_time.iloc[0] > pd.Timestamp(x["signal"]): self.s["shadows"].remove(x)
                continue
            a = dict(o=d.open.to_numpy(), h=d.high.to_numpy(), l=d.low.to_numpy(), c=d.close.to_numpy(), v=d.volume.to_numpy(), a=d.atr.to_numpy(), f=d.f.to_numpy(), fl=d.f_long.to_numpy(), dead=False)
            r = bt.trade(a, int(k[0]) + 1, x["side"], bt.strat(x["strategy"]).SETTINGS, SLIP)
            if r is None: continue
            append("skipped.csv", SKIP_COLS, dict(id=x["id"], strategy=x["strategy"], sym=x["sym"], side=x["side"], signal_utc=x["signal"], status="finished", imaginary_net=round(r[0], 5), imaginary_r=round(r[1], 3), exit_why=r[3]))
            self.s["shadows"].remove(x)

    def once(self):
        self.log = []
        marks = self.exits(); acc = self.account(marks)
        wall.locks(acc, self.clock())                       # raises STOP.flag at -5% even when there is no signal
        self.signals(marks)
        self.s["last_run"] = self.clock().isoformat(timespec="seconds"); self.save()
        return self.log


def main(a):
    from .feed import Feed
    cmd = a[0] if a else "status"
    if cmd == "approve":
        i = bt.canon(a[1]); p = paths.REPORTS / "winners.csv"
        w = pd.read_csv(p) if p.exists() else pd.DataFrame(columns=["id", "fingerprint"])
        if i not in set(w.id): raise SystemExit(f"REFUSED: {i} has not passed the tests")
        if bt.fingerprint(i) != w[w.id == i].fingerprint.iloc[-1]: raise SystemExit(f"REFUSED: {i} changed after its test")
        ok = bt._json("approvals.json", {}); ok[i] = dict(fingerprint=bt.fingerprint(i), utc=utc().isoformat(timespec="seconds")); bt._save("approvals.json", ok)
        print(f"{i} approved for PAPER trading"); return
    if cmd == "status":
        s = Engine(None).s; print(json.dumps({k: s[k] for k in ("cash", "peak", "open", "paused")} | {"stop_flag": paths.STOP.exists(), "last_run": s.get("last_run")}, indent=1)); return
    if cmd not in ("once", "loop"): raise SystemExit(__doc__)
    with only_one():
        e = Engine(Feed())
        while True:
            try: log = e.once()
            except Exception as x:
                if cmd == "once": raise
                log = [f"pass failed, retrying in a minute: {x!r}"]; e = Engine(Feed())       # go on from the saved state
            for l in log: print(utc().strftime("%Y-%m-%d %H:%M"), l, flush=True)
            if cmd == "once":
                print(f"PAPER pass done: {len(e.s['open'])} open, balance EUR {e.s['cash']:.2f}, approved: {[i for i, ok in e.winners() if ok] or 'none'}, imaginary only: {[i for i, ok in e.winners() if not ok] or 'none'}"); return
            time.sleep(60)


if __name__ == "__main__": main(sys.argv[1:])
