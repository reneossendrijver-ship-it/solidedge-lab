"""Every blocked case has a test here. Run: python -m pytest tests/test_nightdesk.py"""
import datetime as dt, json, subprocess, sys, types
from pathlib import Path
import numpy as np, pandas as pd, pytest
from nightdesk import paths
from nightdesk.backtest import backtest as bt
from nightdesk.engine import paper_engine as pe
from nightdesk.risk import risk_wall as wall

NOW = dt.datetime(2027, 1, 5, 12, 5, tzinfo=dt.timezone.utc)
ACC = dict(equity=10000.0, peak=10000.0, day_start=10000.0, week_start=10000.0)


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    for k, v in dict(STATE=tmp_path, REPORTS=tmp_path / "reports", STOP=tmp_path / "STOP.flag").items(): monkeypatch.setattr(paths, k, v)
    return tmp_path


def order(**k): return {**dict(id="T1", family="a", side=1, entry=100.0, stop=95.0, spread=0.0002, spreads=[0.0002] * 30, price_time=NOW.timestamp()), **k}
def held(fam, risk=50.0, notional=900.0): return dict(family=fam, risk_eur=risk, notional=notional)


def test_size_is_half_a_percent():
    n, why = wall.check(order(), ACC, [], NOW)
    assert why is None and n * (0.05 + wall.COST) == pytest.approx(50)

@pytest.mark.parametrize("o,acc,opened,word", [
    (order(), ACC, [held("a")], "family limit"),
    (order(), ACC, [held("b"), held("c"), held("d")], "1.5%"),
    (order(), ACC, [held(x, 10) for x in "bcde"], "4 open"),
    (order(spread=0.0007), ACC, [], "spread"),
    (order(spread=0.002, spreads=[]), ACC, [], "spread"),
    (order(price_time=NOW.timestamp() - 61), ACC, [], "seconds old"),
    (order(stop=105.0), ACC, [], "wrong side"),
    (order(entry=float("nan")), ACC, [], "not valid"),
    (order(), {**ACC, "equity": 9900.0}, [], "daily"),
    (order(), {**ACC, "equity": 9750.0, "day_start": 9750.0}, [], "weekly"),
    (order(), ACC, [held("b", 10, 9995.0)], "borrowing"),
])
def test_each_limit_refuses(o, acc, opened, word, state):
    n, why = wall.check(o, acc, opened, NOW)
    assert n is None and word in why and "REFUSED" in (state / "reports/risk.log").read_text()

def test_never_more_than_the_account():
    n, _ = wall.check(order(stop=99.9), ACC, [], NOW)
    assert n <= 10000

def test_drawdown_creates_stop_flag():
    assert "STOP" in wall.locks({**ACC, "equity": 9500.0}, NOW) and paths.STOP.exists()


# ---- engine with a fake market ----
class Fake:
    def __init__(self): self.px, self.ts, self.bars, self.uni = 100.0, None, [], ["AAAUSDT", "BBBUSDT"]
    def universe(self): return self.uni
    def frame(self, y):
        t = pd.date_range(end=pd.Timestamp(CLOCK[0]).floor("h") - pd.Timedelta(hours=1), periods=600, freq="h")
        d = pd.DataFrame(dict(open_time=t, open=100.0, high=101.0, low=99.0, close=100.0, volume=1.0, atr=2.0, f=0.0, f_long=0.0, fann=0.0, ok=True)); return d
    def book(self, y): return dict(bid=self.px, ask=self.px, mid=self.px, spread=0.0, time=self.ts or CLOCK[0].timestamp())
    def minutes(self, y, since): return self.bars

CLOCK = [NOW]

@pytest.fixture
def eng(monkeypatch):
    CLOCK[0] = NOW
    fire = pd.Timestamp("2027-01-05 11:00", tz="UTC")
    def sig(d, b, s): return np.where(d.open_time == fire, 1, 0), np.ones(len(d))
    m = types.SimpleNamespace(CARD=dict(family="fam", coins="alts"), SETTINGS=dict(stop_atr=2.0, hold_h=24), signals=sig)
    monkeypatch.setattr(bt, "strat", lambda i: m)
    f = Fake(); mk = lambda ok=True: (setattr(e := pe.Engine(f, lambda: CLOCK[0]), "winners", lambda: [("X", ok)]), e)[1]
    return f, mk

def skipped(): return pd.read_csv(paths.REPORTS / "skipped.csv")

def test_same_family_takes_one_and_logs_the_other(eng):
    e = eng[1](); e.once()
    assert len(e.s["open"]) == 1 and "family limit" in skipped().reason.iloc[0]

def test_restart_does_not_repeat(eng):
    e = eng[1](); e.once(); e2 = eng[1](); e2.s["cursor"] = {}; e2.once()
    assert len(e2.s["open"]) == 1 and len(skipped()) == 1

def test_not_approved_is_imaginary(eng):
    e = eng[1](False); e.once()
    assert not e.s["open"] and set(skipped().reason) == {"not approved"} and e.s["cash"] == 10000

def test_watched_idea_is_never_approved():
    assert ("ND-006", False) in pe.Engine(None).winners()
    with pytest.raises(SystemExit, match="has not passed"): pe.main(["approve", "nd006"])

def test_imaginary_trades_finish_without_touching_cash(eng):
    e = eng[1](False); e.once(); CLOCK[0] = NOW + dt.timedelta(hours=30); e.once()
    assert (skipped().status == "finished").sum() == 2 and e.s["cash"] == 10000 and not e.s["shadows"]

def test_expired_signal(eng):
    e = eng[1](); e.s["cursor"]["X"] = "2027-01-05T09:00:00+00:00"; CLOCK[0] = NOW + dt.timedelta(hours=3); e.once()
    assert not e.s["open"] and skipped().reason.str.contains("expired").all()

def test_stale_price(eng):
    eng[0].ts = NOW.timestamp() - 120; e = eng[1](); e.once()
    assert not e.s["open"] and skipped().reason.str.contains("seconds old").all()

def test_stop_flag_blocks_entries_but_not_exits(eng):
    f, mk = eng; e = mk(); e.once(); t = e.s["open"][0]; paths.STOP.write_text("x")
    f.bars = [dict(t=NOW.timestamp() + 60, o=94.0, h=95.0, l=93.0, c=94.0)]; CLOCK[0] = NOW + dt.timedelta(minutes=5); e.once()
    d = e.s["done"][0]
    assert not e.s["open"] and d["why"] == "stop" and d["exit"] < t["stop"] and d["r"] < -1      # a gap costs more than planned
    f.bars = []; e2 = mk(); e2.s["cursor"] = {}; e2.s["seen"] = {}; e2.once()
    assert not e2.s["open"]

def test_time_exit_and_one_csv_row(eng):
    f, mk = eng; e = mk(); e.once(); f.px = 103.0; CLOCK[0] = NOW + dt.timedelta(hours=25); e.once(); mk().once()
    p = pd.read_csv(paths.REPORTS / "paper_trades.csv")
    assert len(p) == 1 and p.why[0] == "time" and p.pnl_eur[0] > 0 and e.s["cash"] == pytest.approx(10000 + p.pnl_eur[0], abs=.01)

def test_pause_after_20_bad(eng):
    e = eng[1](); e.once(); t = e.s["open"][0]
    e.s["done"] = [dict(id=str(k), strategy="X", moved_as_predicted=False, pnl_eur=-5.0) for k in range(19)]
    e.close(t, 90.0, "stop", NOW.timestamp())
    assert "X" in e.s["paused"]


# ---- backtest ----
def test_trade_maths():
    n = 40; d = dict(o=np.full(n, 100.0), h=np.full(n, 101.0), l=np.full(n, 99.0), c=np.full(n, 100.0), v=np.ones(n), a=np.full(n, 2.0), f=np.zeros(n), fl=np.zeros(n), dead=False)
    d["c"][14] = 110.0
    net, r, j, why = bt.trade(d, 5, 1, dict(stop_atr=2.0, hold_h=10), 0.0)
    assert (j, why) == (14, "time") and net == pytest.approx(0.10 - 0.0005 * 2.1)
    d["o"][7] = 90.0; d["l"][7] = 89.0
    net, r, j, why = bt.trade(d, 5, 1, dict(stop_atr=2.0, hold_h=10), 0.0)
    assert (j, why) == (7, "stop") and net < -0.10                                                # gap fills at the open, not the stop

def test_research_never_sees_hidden_rows(monkeypatch):
    t = pd.date_range("2025-12-01", "2026-02-01", freq="h", tz="UTC")
    monkeypatch.setattr(bt.tf, "load", lambda s: pd.DataFrame(dict(open_time=t))); bt.frame.cache_clear()
    assert bt.frame("ZZZ", False).open_time.max() < bt.SPLIT <= bt.frame("ZZZ", True).open_time.max(); bt.frame.cache_clear()

def test_stages_cannot_be_jumped_and_hidden_is_once(monkeypatch):
    with pytest.raises(SystemExit): bt.twins("ND-001")
    with pytest.raises(SystemExit): bt.gates("ND-001")
    bt.log_trial("ND-001", "twins", {}, True); bt._save("holdout_ledger.json", {"ND-001": {"utc": "x"}})
    with pytest.raises(SystemExit, match="one look"): bt.gates("ND-001")

def test_other_spelling_or_copy_gets_no_second_look():
    assert bt.canon("nd001") == bt.canon("ND001") == "ND-001"
    bt.log_trial("ND-002", "twins", {}, True); bt._save("holdout_ledger.json", {"ND-099": {"utc": "x", "rules": bt.rules_hash("ND-002")}})
    with pytest.raises(SystemExit, match="as ND-099"): bt.gates("nd002")

@pytest.mark.parametrize("mod", bt.all_ids())
def test_signals_do_not_use_the_future(mod):
    """Cut the data at several points: signals before the cut must not change."""
    r = np.random.default_rng(3); n = 3000; t = pd.date_range("2025-01-01", periods=n, freq="h", tz="UTC")
    def mk(sd):
        c = 100 * np.exp(np.cumsum(r.standard_t(3, n) * sd)); o = np.r_[100, c[:-1]]
        d = pd.DataFrame(dict(open_time=t, open=o, close=c, high=np.maximum(o, c) * (1 + r.random(n) * .01), low=np.minimum(o, c) * (1 - r.random(n) * .01), volume=r.lognormal(0, 1, n)))
        f = pd.DataFrame(dict(funding_time=t[::8], funding_rate=r.normal(.0002, .0003, len(t[::8])))); return d, f
    (d, f), (b, g) = mk(.012), mk(.008); m = bt.strat(mod)
    run = lambda k: m.signals(bt.tf.prepare(d[:k].copy(), f[f.funding_time < t[k - 1] + pd.Timedelta(hours=1)]), bt.tf.prepare(b[:k].copy(), g[g.funding_time < t[k - 1] + pd.Timedelta(hours=1)]), m.SETTINGS)[0]
    full = run(n)
    for k in (900, 1601, 2222, 2801): assert (run(k) == full[:k]).all()

GUARD = Path(paths.ROOT / "hooks/guard.py")
@pytest.mark.parametrize("tool,inp,code", [
    ("Edit", {"file_path": "/x/nightdesk/risk/limits.json"}, 2), ("Bash", {"command": "rm nightdesk/STOP.flag"}, 2),
    ("Bash", {"command": "sed -i s/1/2/ nightdesk/risk/limits.json"}, 2), ("Bash", {"command": "python -m nightdesk.engine.paper_engine approve ND-001"}, 2),
    ("Bash", {"command": "python -c 'import pandas; pandas.read_parquet(\"x\")'"}, 2), ("Read", {"file_path": "/x/.env"}, 2),
    ("Bash", {"command": "cat nightdesk/risk/limits.json"}, 0), ("Bash", {"command": "python -m nightdesk.backtest.backtest napkin ND-001"}, 0), ("Edit", {"file_path": "/x/nightdesk/ideas/inbox.md"}, 0)])
def test_guard(tool, inp, code):
    assert subprocess.run([sys.executable, GUARD], input=json.dumps(dict(tool_name=tool, tool_input=inp)), text=True, capture_output=True).returncode == code
