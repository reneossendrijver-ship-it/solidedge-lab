"""Trading Floor: seven roles, one shared append-only thread, hard gates in code. PAPER only.

state/floor.jsonl IS the group chat. Every message, flag, test, ticket, fill and post-mortem is a line
in it, chained by hash, and the whole desk state is a replay of that file. There is no other channel.
"""
import argparse, contextlib, datetime as dt, fcntl, hashlib, json, math, os, re, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo
from . import feed as feedmod

HERE = Path(__file__).parent
FEE, SLIP = 0.0005, 0.0005
AMS = ZoneInfo("Europe/Amsterdam")
ROLES = ("desk-lead", "market-analyst", "research-analyst", "strategist", "risk-manager", "execution-trader", "trade-reviewer")
ALLOWED = {                       # which role may write which kind of entry
    "say": ROLES, "flag": ("market-analyst",), "snapshot": ("market-analyst",),
    "catalyst": ("research-analyst",), "verify": ("research-analyst",),
    "rules": ("strategist",), "test": ("strategist",), "kill": ("strategist",),
    "ticket": ("risk-manager",), "veto": ("risk-manager",), "pause": ("risk-manager",),
    "decision": ("human",), "fill": ("execution-trader",), "close": ("execution-trader",), "refuse": ("execution-trader",), "trim": ("execution-trader",),
    "logged": ("trade-reviewer",), "postmortem": ("trade-reviewer",), "report": ("trade-reviewer",),
    "wake": ("desk-lead",), "mark": ("desk-lead",),
}


class Refused(Exception):
    """A desk rule said no."""


def check_key(permissions):
    """Execution Trader's gate for any future exchange key: trade-only, nothing else."""
    p = {str(x).lower() for x in permissions}
    if any("withdraw" in x or "transfer" in x for x in p):
        raise Refused("key can withdraw or transfer funds: refusing to act")
    if not p or p - {"read", "trade"}:
        raise Refused(f"key permissions are not provably trade-only: {sorted(p)}")
    return True


class Desk:
    def __init__(self, state=None, feed=None, now=time.time, limits=None):
        self.dir = Path(state or os.environ.get("TF_STATE", HERE / "state"))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.log = self.dir / "floor.jsonl"
        self.L = limits or json.loads((HERE / "limits.json").read_text())
        if self.L["mode"] != "PAPER":
            raise Refused("only PAPER exists: there is no live exchange code in this desk")
        self.feed, self.now = feed or feedmod.LiveFeed(), now

    # ---------- shared thread ----------
    @contextlib.contextmanager
    def lock(self):
        """One check-then-write at a time, so parallel agents cannot both pass the same limit."""
        if getattr(self, "_held", False):
            yield; return
        with open(self.dir / ".lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self._held = True
            try:
                yield
            finally:
                self._held = False

    def events(self):
        return [json.loads(x) for x in self.log.read_text(encoding="utf-8").split("\n") if x] if self.log.exists() else []

    def verify_log(self):
        prev = "0" * 64
        for i, e in enumerate(self.events(), 1):
            h = e.pop("hash")
            if e["seq"] != i or e["prev"] != prev or self._hash(e) != h:
                raise Refused(f"log was altered at entry {i}")
            prev = h
        # the chain alone cannot see lines removed from the end; the head file can (git history is the outside record)
        head = self.dir / "head.json"
        if head.exists():
            want = json.loads(head.read_text())
            ev = self.events()
            if len(ev) < want["seq"] or ev[want["seq"] - 1]["hash"] != want["hash"]:
                raise Refused("entries were removed from the end of the log")
        elif self.log.exists():
            raise Refused("head.json is missing, so the end of the log cannot be checked")
        return True

    @staticmethod
    def _hash(e):
        return hashlib.sha256(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def post(self, actor, kind, text, **data):
        if actor not in ALLOWED.get(kind, ()):
            raise Refused(f"{actor} is not allowed to post '{kind}'")
        with self.lock():
            self.verify_log()
            ev = self.events()
            e = {"seq": len(ev) + 1, "ts": round(self.now(), 3), "actor": actor, "kind": kind, "text": text,
                 "data": data, "prev": ev[-1]["hash"] if ev else "0" * 64}
            e["hash"] = self._hash(e)
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n")
            tmp = self.dir / "head.json.tmp"
            tmp.write_text(json.dumps({"seq": e["seq"], "hash": e["hash"]}))
            os.replace(tmp, self.dir / "head.json")
        return e

    def of(self, kind, **match):
        return [e for e in self.events() if e["kind"] == kind and all(e["data"].get(k) == v for k, v in match.items())]

    # ---------- account ----------
    def positions(self):
        closed = {e["data"]["ticket"] for e in self.of("close")}
        out = [dict(e["data"], qty0=e["data"]["qty"]) for e in self.of("fill") if e["data"]["ticket"] not in closed]
        for p in out:
            p["qty"] -= sum(e["data"]["qty"] for e in self.of("trim", ticket=p["ticket"]))
        return out

    def realised(self):
        return sum(e["data"]["pnl_ex_entry_fee"] for e in self.of("close") + self.of("trim")) - sum(e["data"]["fee"] for e in self.of("fill"))

    def equity(self, prices=None):
        eq = self.L["paper_equity_eur"] + self.realised()
        for p in self.positions():
            eq += p["side"] * p["qty"] * ((prices or {}).get(p["asset"], p["price"]) - p["price"])
        return eq

    def day_start(self):
        t = dt.datetime.fromtimestamp(self.now(), dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        return t.timestamp()

    def day_open_equity(self):
        # every fill, close and watch leaves a mark, so the last one before midnight includes open profit
        before = [e for e in self.of("mark") if e["ts"] < self.day_start()]
        return before[-1]["data"]["equity"] if before else self.L["paper_equity_eur"]

    def mark(self, prices, missing=()):
        eq = self.equity(prices)
        self.post("desk-lead", "mark", f"equity EUR {eq:.2f}, {len(self.positions())} open", equity=eq,
                  prices={p["asset"]: prices[p["asset"]] for p in self.positions()}, missing=sorted(missing))
        return eq

    def _loss_check(self, prices):
        """Post a pause if a loss limit is hit, and go flat whenever a pause is active."""
        r, eq = self._last_reset(), self.equity(prices)
        peak = max(([] if r else [self.L["paper_equity_eur"]]) + [eq] + [e["data"]["equity"] for e in self.of("mark") if e["seq"] > r])
        scope = "kill" if eq <= peak * (1 - self.L["kill_switch_from_peak"]) else \
                "day" if eq <= self.day_open_equity() * (1 - self.L["daily_loss_limit"]) else None
        active = self.paused()
        if scope and active != "kill switch" and not (scope == "day" and active):
            self.post("risk-manager", "pause", f"{'KILL SWITCH' if scope == 'kill' else 'DAILY LOSS LIMIT'} hit at equity EUR {eq:.2f}. "
                      "Desk goes flat; no new tickets " + ("until the human sends RESET KILL SWITCH." if scope == "kill" else "until the next UTC day."), scope=scope)
        if self.paused():
            for p in self.positions():
                self._close(p, prices[p["asset"]], "desk flat", self.now())
        return self.paused()

    def paused(self):
        p, r = self.of("pause"), self._last_reset()
        if any(e["data"]["scope"] == "kill" and e["seq"] > r for e in p):
            return "kill switch"
        return "daily loss limit" if any(e["ts"] >= self.day_start() for e in p) else None

    def _last_reset(self):
        return max([e["seq"] for e in self.of("decision", verb="RESET")], default=0)

    def exposure(self, prices=None):
        return sum(p["qty"] * (prices or {}).get(p["asset"], p["price"]) for p in self.positions())

    def prices(self, strict=True):
        """Strict for new risk. The watch may fall back to the last marked price so one dead feed cannot block the rest."""
        out, missing, last = {}, [], {}
        for e in self.of("mark"):
            last |= e["data"]["prices"]
        for p in self.positions():
            try:
                out[p["asset"]] = self.quote(p["asset"])["price"]
            except (Refused, feedmod.FeedError):
                if strict:
                    raise
                missing.append(p["asset"]); out[p["asset"]] = last.get(p["asset"], p["price"])
        return out if strict else (out, missing)

    def quote(self, sym):
        q = self.feed.quote(sym)
        if not (math.isfinite(q["price"]) and q["price"] > 0):
            raise Refused(f"no valid price for {sym}")
        if self.now() - q["ts"] > self.L["max_price_age_min"] * 60:
            raise Refused(f"price for {sym} is stale")
        return q

    # ---------- idea pipeline ----------
    def _one(self, kind, idea):
        x = self.of(kind, idea=idea)
        return x[-1] if x else None

    def _alive(self, idea):
        if not self._one("flag", idea):
            raise Refused(f"{idea} does not exist")
        if self._one("kill", idea):
            raise Refused(f"{idea} was killed and stays dead; a new idea needs a new flag")

    def flag(self, asset, signal, value, source):
        """Market Analyst: data only. No side, entry or size field exists here on purpose."""
        with self.lock():
            idea = f"IDEA-{len(self.of('flag')) + 1:04d}"
            self.post("market-analyst", "flag", f"{idea} {asset}: {signal} = {value} (source: {source})",
                      idea=idea, asset=asset.upper(), signal=signal, value=value, source=source.lower().strip())
        return idea

    def verify(self, idea, source, confirmed, note):
        self._alive(idea)
        first = self._one("flag", idea)["data"]["source"]
        src = source.lower().strip()
        if not src or src == first:
            raise Refused(f"second source must differ from the first ({first})")
        return self.post("research-analyst", "verify", f"{idea} {'CONFIRMED' if confirmed else 'NOT CONFIRMED'} by {src}: {note}",
                         idea=idea, source=src, confirmed=bool(confirmed))

    def rules(self, idea, family, params=None):
        from . import backtest as bt
        self._alive(idea)
        v = self._one("verify", idea)
        if not v or not v["data"]["confirmed"]:
            raise Refused(f"{idea} has no confirmation from a second source")
        if self._one("rules", idea):
            raise Refused(f"{idea} already has rules; changing them after seeing results is curve fitting")
        s = bt.make_spec(family, **(params or {}))
        side = "long" if s["side"] > 0 else "short"
        return self.post("strategist", "rules",
                         f"{idea} rules {bt.spec_id(s)}: {family} {side}. Entry at next open after the signal, stop {s['atr_x']}x daily ATR, "
                         f"target {s['rr']}R, time exit after {s['hold_h']}h. Size: set by Risk from the stop.", idea=idea, spec=s, spec_id=bt.spec_id(s))

    def test(self, idea):
        """90-day backtest first; only a pass unlocks the out-of-sample window. Any failure kills the idea."""
        from . import backtest as bt
        self._alive(idea)
        r = self._one("rules", idea)
        if not r:
            raise Refused(f"{idea} has no explicit rules yet")
        if self.of("test", idea=idea):
            raise Refused(f"{idea} was already tested")
        s, sid = r["data"]["spec"], r["data"]["spec_id"]
        end = str(bt.data_end(s))[:10]
        for stage, fn in (("backtest-90d", bt.in_sample), ("out-of-sample", bt.out_of_sample)):
            if stage == "out-of-sample":
                cut = str(dt.date.fromisoformat(end) - dt.timedelta(days=bt.OOS_DAYS))      # any overlap with a year already looked at counts
                burnt = {e["data"]["spec_id"] for e in self.of("test", stage=stage, family=s["family"]) if e["data"]["data_end"] > cut} - {sid}
                if burnt:
                    self.post("strategist", "kill", f"{idea} KILLED: another version of {s['family']} already used this unseen data", idea=idea, reason="oos reused")
                    return False
            res = fn(s)
            self.post("strategist", "test", f"{idea} {stage}: {'PASS' if res['pass'] else 'FAIL'}, {res['trades']} trades, "
                      f"average {res.get('avg_r', 'n/a')}R after costs ({res['from']} to {res['to']})",
                      idea=idea, stage=stage, spec_id=sid, family=s["family"], data_end=end, result=res)
            if not res["pass"]:
                self.post("strategist", "kill", f"{idea} KILLED: failed {stage}. Not forwarded to Risk.", idea=idea, reason=f"failed {stage}")
                return False
        return True

    # ---------- risk ----------
    def _event_block(self):
        w = self.L["event_block_min"] * 60
        for c in catalysts():
            if abs(c["ts"] - self.now()) <= w:
                return c["name"]

    def _setup(self, asset, spec, px):
        """Invalidation comes from the tested rules and live candles, never from an agent's own number."""
        from . import backtest as bt
        atr = bt.live_setup(spec, self.feed.hourly(asset), self.feed.quote(asset)["funding_ann"])
        return None if atr is None else float(f"{px - spec['side'] * spec['atr_x'] * atr:.6g}")

    def risk(self, idea):
        """Risk Manager: size a surviving idea against the limits and issue a ticket, or veto."""
        with self.lock():
            self._alive(idea)
            passed = {e["data"]["stage"] for e in self.of("test", idea=idea) if e["data"]["result"]["pass"]}
            if passed != {"backtest-90d", "out-of-sample"}:
                raise Refused(f"{idea} has not passed both tests")
            if self.of("ticket", idea=idea):
                raise Refused(f"{idea} already has a ticket")
            self._loss_check(self.prices())

            def veto(why):
                self.post("risk-manager", "veto", f"{idea} VETO: {why}", idea=idea, reason=why)
                raise Refused(why)
            age = (self.now() - dt.datetime.fromisoformat(self.of("test", idea=idea)[-1]["data"]["data_end"] + "T00:00:00+00:00").timestamp()) / 86400
            if age > self.L["max_test_data_age_days"]:
                veto(f"test data ends {age:.0f} days ago, so it is not the last 90 days")
            if self.paused():
                veto(f"desk is paused ({self.paused()})")
            if self._event_block():
                veto(f"inside the block around {self._event_block()}")
            f, s = self._one("flag", idea)["data"], self._one("rules", idea)["data"]["spec"]
            px, side, prices = self.quote(f["asset"])["price"], s["side"], self.prices()
            stop = self._setup(f["asset"], s, px)
            if stop is None:
                raise Refused(f"{idea}: the tested entry signal is not firing on the last closed hour, so there is no ticket yet")
            if not (math.isfinite(stop) and stop > 0):
                veto("no valid invalidation price")
            dist = side * (px - stop) / px
            if dist <= 0:
                veto(f"invalidation {stop} is on the wrong side of price {px}")
            eq = self.equity(prices)
            room = self.L["max_total_exposure"] * eq - self.exposure(prices)
            loss = dist + 2 * (FEE + SLIP)                       # loss at the stop including costs
            notional = min(self.L["max_risk_per_trade"] * eq / loss, room / (1 + self.L["max_entry_drift"]))
            if not math.isfinite(notional) or notional < 10:
                veto(f"no exposure room left (open {self.exposure(prices):.0f}, cap {self.L['max_total_exposure'] * eq:.0f})")
            tid = f"TF-{len(self.of('ticket')) + 1:04d}"
            chain = "market-analyst > research-analyst > strategist > risk-manager"
            t = dict(ticket=tid, idea=idea, asset=f["asset"], direction="LONG" if side > 0 else "SHORT", side=side,
                     size=round(notional, 2), entry=px, invalidation=stop, target=px * (1 + side * dist * s["rr"]),
                     hold_h=s["hold_h"], risk_eur=round(notional * loss, 2), chain=chain,
                     expires=self.now() + self.L["ticket_valid_hours"] * 3600)
            self.post("risk-manager", "ticket",
                      f"{tid} | {t['asset']} | {t['direction']} | size EUR {t['size']} | entry {px} | invalidation {stop} | target {t['target']:.6g} | "
                      f"risk EUR {t['risk_eur']} ({t['risk_eur'] / eq:.2%}) | chain: {chain}", **t)
        return tid

    # ---------- human ----------
    def human(self, message):
        if message.strip().upper() == "RESET KILL SWITCH":
            if self.paused() != "kill switch":
                raise Refused("the kill switch is not active")
            return self.post("human", "decision", "RESET KILL SWITCH", ticket=None, verb="RESET")
        m = re.fullmatch(r"\s*(APPROVE|REJECT)\s+(TF-\d{4})\s*", message, re.I)
        if not m:
            raise Refused("only 'APPROVE TF-0001' or 'REJECT TF-0001' counts as a decision")
        verb, tid = m[1].upper(), m[2].upper()
        with self.lock():
            if not self.of("ticket", ticket=tid):
                raise Refused(f"{tid} does not exist")
            if self.of("decision", ticket=tid):
                raise Refused(f"{tid} was already decided")
            return self.post("human", "decision", f"{verb} {tid}", ticket=tid, verb=verb)

    # ---------- execution ----------
    def execute(self, tid):
        with self.lock():
            def no(why):
                self.post("execution-trader", "refuse", f"{tid or 'no ticket'} REFUSED: {why}", ticket=tid)
                raise Refused(why)
            t = self.of("ticket", ticket=tid)
            if not t:
                no("no such ticket ID")
            t = t[0]["data"]
            if not self.of("decision", ticket=tid, verb="APPROVE"):
                no("not approved by the human by ticket ID")
            if self.of("fill", ticket=tid):
                no("already executed")
            if self.now() > t["expires"]:
                no("ticket expired")
            self._loss_check(self.prices())
            if self.paused():
                no(f"desk is paused ({self.paused()})")
            if self._event_block():
                no(f"inside the block around {self._event_block()}")
            px, side = self.quote(t["asset"])["price"], t["side"]
            if side * (px - t["invalidation"]) <= 0:
                no("price is already beyond invalidation")
            if abs(px / t["entry"] - 1) > self.L["max_entry_drift"]:
                no(f"price moved more than {self.L['max_entry_drift']:.0%} since the ticket")
            fill, prices = px * (1 + side * SLIP), self.prices()
            qty, eq = t["size"] / t["entry"], self.equity(prices)
            if self.exposure(prices) + qty * fill > self.L["max_total_exposure"] * eq * 1.0001:
                no("would break the total exposure cap")
            loss = qty * (side * (fill - t["invalidation"]) + fill * (2 * FEE + SLIP))
            if loss > self.L["max_risk_per_trade"] * eq * 1.0001:
                qty *= self.L["max_risk_per_trade"] * eq / loss
            self.post("execution-trader", "fill", f"{tid} PAPER FILL {t['direction']} {qty:.6g} {t['asset']} at {fill:.6g}",
                      ticket=tid, asset=t["asset"], side=side, qty=qty, price=fill, fee=qty * fill * FEE, invalidation=t["invalidation"],
                      target=t["target"], hold_h=t["hold_h"], opened=self.now(), risk_eur=t["risk_eur"], mode="PAPER")
            self.post("trade-reviewer", "logged", f"{tid} execution logged", ticket=tid, what="fill")
            self.mark({**prices, t["asset"]: px})

    def _exit_pnl(self, p, qty, px, at):
        ex = px * (1 - p["side"] * SLIP)
        try:
            ann = self.feed.quote(p["asset"])["funding_ann"]
        except feedmod.FeedError:
            ann = 0.0
        fund = p["side"] * qty * p["price"] * ann * max(0, at - p["opened"]) / 3600 / 8760
        return ex, p["side"] * qty * (ex - p["price"]) - qty * ex * FEE - fund, fund

    def _close(self, p, px, why, at):
        ex, pnl, fund = self._exit_pnl(p, p["qty"], px, at)
        net = pnl - p["fee"] + sum(e["data"]["pnl_ex_entry_fee"] for e in self.of("trim", ticket=p["ticket"]))
        r = net / (p["qty0"] * abs(p["price"] - p["invalidation"]))          # same R as the backtest: from the fill, after costs
        self.post("execution-trader", "close", f"{p['ticket']} PAPER CLOSE {p['asset']} at {ex:.6g} ({why}), net EUR {net:+.2f}",
                  ticket=p["ticket"], asset=p["asset"], price=ex, why=why, exit_ts=at, pnl_ex_entry_fee=pnl, net=net, r=r, funding_est=fund)
        return self._after_close()

    def _after_close(self):
        """Log, post-mortem and wake for every close that lacks them, including ones an interruption left behind."""
        wakes = []
        for e in self.of("close"):
            c = e["data"]
            tid = c["ticket"]
            if not self.of("logged", ticket=tid, what="close"):
                self.post("trade-reviewer", "logged", f"{tid} close logged", ticket=tid, what="close")
            if not self.of("postmortem", ticket=tid):
                self._postmortem(tid)
            if c["why"] == "invalidation" and not self.of("wake", ticket=tid):
                msg = f"{tid} {c['asset']} hit its invalidation level. Paper position closed, net EUR {c['net']:+.2f}."
                self.post("desk-lead", "wake", "WAKE: " + msg, ticket=tid)
                wakes.append(msg)
        return wakes

    def _postmortem(self, tid):
        t, f, c = (self.of(k, ticket=tid)[0]["data"] for k in ("ticket", "fill", "close"))
        oos = next(e["data"]["result"] for e in self.of("test", idea=t["idea"]) if e["data"]["stage"] == "out-of-sample")
        exp, got = oos["avg_r"], c["r"]
        self.post("trade-reviewer", "postmortem",
                  f"{tid} post-mortem. Predicted: {exp:+.2f}R on average (win rate {oos['win_rate']:.0%}). "
                  f"Happened: {got:+.2f}R, exit by {c['why']} after {max(0, c['exit_ts'] - f['opened']) / 3600:.1f}h. Gap: {got - exp:+.2f}R. "
                  f"Fill was {f['side'] * (f['price'] / t['entry'] - 1):+.2%} worse than the ticket entry. "
                  "One trade cannot prove or disprove the setup.",
                  ticket=tid, expected_r=exp, actual_r=got, gap_r=got - exp)

    # ---------- overnight watch ----------
    def _find_exit(self, p):
        side = p["side"]
        for k in self.feed.candles(p["asset"], (int(p["opened"]) // 60 + 1) * 60):    # first full minute after the fill
            if k["t"] >= p["opened"] + p["hold_h"] * 3600:
                return "time", k["o"], k["t"]
            if (k["l"] <= p["invalidation"]) if side > 0 else (k["h"] >= p["invalidation"]):
                return "invalidation", min(k["o"], p["invalidation"]) if side > 0 else max(k["o"], p["invalidation"]), k["t"] + 60
            if (k["h"] >= p["target"]) if side > 0 else (k["l"] <= p["target"]):
                return "target", p["target"], k["t"] + 60

    def watch(self):
        """Desk Lead's shift. Exits follow the approved ticket. Returns wake-ups: invalidation hits, nothing else."""
        with self.lock():
            wakes = self._after_close()
            had = self.positions()
            if not had:
                return wakes
            dead = set()
            for p in had:
                try:
                    hit = self._find_exit(p)
                except feedmod.FeedError:
                    dead.add(p["asset"]); continue
                if hit:
                    wakes += self._close(p, hit[1], hit[0], hit[2])
            prices, missing = self.prices(strict=False)
            dead |= set(missing)
            self._loss_check(prices)
            self._trim(prices)
            before = self.of("mark")[-1]["data"]["missing"] if self.of("mark") else []
            if dead and sorted(dead) != before:
                self.post("desk-lead", "say", f"No live data for {', '.join(sorted(dead))}: exits there cannot be checked until it returns.")
            self.mark(prices, dead)
        return wakes

    def _trim(self, prices):
        """'At any time' means a winner that grows past the exposure cap is cut back to it."""
        cap, now = self.L["max_total_exposure"] * self.equity(prices), self.exposure(prices)
        if not self.positions() or now <= cap:
            return
        for p in self.positions():
            q = p["qty"] * (1 - cap * 0.995 / now)
            ex, pnl, fund = self._exit_pnl(p, q, prices[p["asset"]], self.now())
            self.post("execution-trader", "trim", f"{p['ticket']} PAPER TRIM {q:.6g} {p['asset']} at {ex:.6g} to stay under the exposure cap",
                      ticket=p["ticket"], qty=q, price=ex, pnl_ex_entry_fee=pnl, funding_est=fund)

    # ---------- market analyst ----------
    def scan_due(self, hours=4):
        """GitHub starts runs late or not at all, so this looks at the age of the last scan, not at the clock."""
        s = self.of("snapshot")
        return not s or self.now() - s[-1]["ts"] > hours * 3600

    def scan(self, coins=("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT"), min_oi=5e6):
        """Live anomalies versus the previous snapshot. Data only. Open interest is compared in coins, so a price move alone is no flag."""
        m, prev = self.feed.market(), self.of("snapshot")
        old, ideas = prev[-1]["data"] if prev else {"oi": {}, "depth": {}}, []
        open_flags = {(e["data"]["asset"], e["data"]["signal"]) for e in self.of("flag") if self.now() - e["ts"] < 86400}
        depth = {c: self.feed.depth_usd(c) for c in coins}
        found = [(k, "funding annualised", v["funding_ann"]) for k, v in m.items() if abs(v["funding_ann"]) > 0.30 and v["open_interest_usd"] > min_oi]
        was = old.get("oi_coins", {})                        # missing in snapshots from before 29-12-2026: nothing to compare yet
        found += [(k, "open interest change in coins", v["open_interest"] / was[k] - 1) for k, v in m.items()
                  if was.get(k) and old["oi"].get(k, 0) > min_oi and abs(v["open_interest"] / was[k] - 1) > 0.15]
        found += [(c.removesuffix("USDT"), "depth change", d / old["depth"][c] - 1) for c, d in depth.items() if old["depth"].get(c) and d < 0.5 * old["depth"][c]]
        for k, sig, v in found:
            a = ("1000" + k[1:] if k.startswith("k") else k) + "USDT"
            if (a, sig) not in open_flags:
                ideas.append(self.flag(a, sig, f"{v:+.0%}", "hyperliquid"))
        self.post("market-analyst", "snapshot", f"Scanned {len(m)} perps, {len(ideas)} new flags",
                  oi={k: v["open_interest_usd"] for k, v in m.items()}, oi_coins={k: v["open_interest"] for k, v in m.items()}, depth=depth)
        return ideas

    # ---------- reviewer ----------
    def report(self, if_due=False):
        now = dt.datetime.fromtimestamp(self.now(), AMS)
        due = (now - dt.timedelta(days=now.weekday())).replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
        if if_due and (self.now() < due or any(e["ts"] >= due and e["data"]["weekly"] for e in self.of("report"))):
            return None
        last = max([e["seq"] for e in self.of("report", weekly=True)], default=0)     # no gaps, no double counting
        ev = [e for e in self.events() if e["seq"] > last]
        n = lambda k: [e for e in ev if e["kind"] == k]
        c = [e["data"] for e in n("close")]
        late = [e["data"]["ticket"] for k, w in (("fill", "fill"), ("close", "close")) for e in n(k)
                if not any(x["data"]["what"] == w and x["ts"] - e["ts"] <= 600 for x in self.of("logged", ticket=e["data"]["ticket"]))]
        win = f"{sum(x['net'] > 0 for x in c)}/{len(c)} won, net EUR {sum(x['net'] for x in c):+.2f}, average {sum(x['r'] for x in c) / len(c):+.2f}R" if c else "no closed trades"
        kills = "; ".join(f"{e['data']['idea']} ({e['data']['reason']})" for e in n("kill")) or "none"
        text = (f"Weekly report {now:%d-%m-%Y} [PAPER]. Realised equity EUR {self.L['paper_equity_eur'] + self.realised():.2f}. Closed: {win}. "
                f"Open: {len(self.positions())}. Flags {len(n('flag'))}, killed {len(n('kill'))}, vetoed {len(n('veto'))}, tickets {len(n('ticket'))}. "
                f"Killed ideas: {kills}. Late logs: {', '.join(late) or 'none'}. Log chain intact.")
        self.verify_log()
        return self.post("trade-reviewer", "report", text, weekly=bool(if_due))

    def chat(self, last=None):
        rows = [e for e in self.events() if e["kind"] not in ("mark", "logged", "snapshot")]
        out = []
        for e in rows[-last:] if last else rows:
            out.append(f"**{e['actor']}** · {dt.datetime.fromtimestamp(e['ts'], AMS):%d-%m %H:%M}  \n{e['text']}\n")
        return "# Trading Floor [PAPER]\n\n" + "\n".join(out)


def catalysts():
    p = HERE / "catalysts.json"
    out = json.loads(p.read_text()) if p.exists() else []
    return [{**c, "ts": dt.datetime.fromisoformat(c["utc"]).timestamp()} for c in out]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m trading_floor.desk")
    sp = ap.add_subparsers(dest="cmd", required=True)
    def cmd(name, *args):
        q = sp.add_parser(name)
        for a in args:
            q.add_argument(a[0], **(a[1] if len(a) > 1 else {}))
    cmd("say", ("role",), ("text",)); cmd("scan", ("--if-due", {"action": "store_true"})); cmd("flag", ("asset",), ("signal",), ("value",), ("source",))
    cmd("verify", ("idea",), ("source",), ("result", {"choices": ["yes", "no"]}), ("note",))
    cmd("rules", ("idea",), ("family",), ("--params", {"default": "{}"})); cmd("test", ("idea",))
    cmd("risk", ("idea",)); cmd("human", ("message",)); cmd("execute", ("ticket",))
    cmd("watch", ("--wake-file", {})); cmd("report", ("--if-due", {"action": "store_true"}))
    cmd("chat", ("--last", {"type": int})); cmd("status"); cmd("verify-log"); cmd("catalysts", ("--days", {"type": int, "default": 21}))
    cmd("second-source", ("asset",))
    a = ap.parse_args(argv)
    try:
        d = Desk()
        r = {
            "say": lambda: d.post(a.role, "say", a.text)["text"], "scan": lambda: "not due" if a.if_due and not d.scan_due() else d.scan(),
            "flag": lambda: d.flag(a.asset, a.signal, a.value, a.source),
            "verify": lambda: d.verify(a.idea, a.source, a.result == "yes", a.note)["text"],
            "rules": lambda: d.rules(a.idea, a.family, json.loads(a.params))["text"],
            "test": lambda: "passed both checks" if d.test(a.idea) else "killed",
            "risk": lambda: d.risk(a.idea), "human": lambda: d.human(a.message)["text"],
            "execute": lambda: d.execute(a.ticket) or "filled (paper)", "watch": lambda: d.watch(),
            "report": lambda: (d.report(a.if_due) or {"text": "not due"})["text"], "chat": lambda: d.chat(a.last),
            "status": lambda: json.dumps({"mode": d.L["mode"], "realised_equity": round(d.L["paper_equity_eur"] + d.realised(), 2),
                                          "open": [p["ticket"] for p in d.positions()], "paused": d.paused()}),
            "verify-log": lambda: "log intact" if d.verify_log() else "", 
            "second-source": lambda: d.feed.second_source(a.asset),
            "catalysts": lambda: "\n".join(f"{c['utc']} {c['name']}" for c in catalysts() if 0 <= c["ts"] - time.time() <= a.days * 86400) or "none scheduled",
        }[a.cmd]()
        if a.cmd == "watch" and a.wake_file and r:
            Path(a.wake_file).write_text("\n".join(r))
        (d.dir / "chat.md").write_text(d.chat())
        print(r)
    except (Refused, feedmod.FeedError, ValueError) as e:
        print(f"REFUSED: {e}"); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
