import json, time
import pytest
from trading_floor import desk as D, feed as F, backtest as bt

GOOD = {"from": "a", "to": "b", "trades": 80, "avg_r": 0.3, "win_rate": 0.45, "pass": True}
BAD = {**GOOD, "avg_r": 0.01, "pass": False}


class Fake:
    def __init__(s, clock): s.px, s.c, s.clock, s.age, s.dead, s.pxs = 100.0, [], clock, 0, set(), {}
    def quote(s, a):
        if a in s.dead: raise F.FeedError("down")
        return {"price": s.pxs.get(a, s.px), "funding_ann": 0.1, "ts": s.clock[0] - s.age}
    def candles(s, a, since):
        if a in s.dead: raise F.FeedError("down")
        return [k for k in s.c if k["t"] >= since and k.get("a", a) == a]
    def bar(s, lo, hi, o=None):
        s.clock[0] += 600; s.c.append({"t": s.clock[0] - 60, "o": o or s.px, "l": lo, "h": hi, "c": s.px})


@pytest.fixture
def d(tmp_path, monkeypatch):
    clock = [1798000000.0]
    import pandas as pd
    monkeypatch.setattr(bt, "data_end", lambda s=None: pd.Timestamp(clock[0], unit="s", tz="UTC"))
    monkeypatch.setattr(bt, "in_sample", lambda s: GOOD); monkeypatch.setattr(bt, "out_of_sample", lambda s: GOOD)
    monkeypatch.setattr(D, "catalysts", lambda: [])
    x = D.Desk(tmp_path, Fake(clock), lambda: clock[0]); x.clock = clock
    return x


def rk(d, i, stop):
    d._setup = lambda *a: stop
    return d.risk(i)


def idea(d, asset="BTCUSDT", fam="breakout"):
    i = d.flag(asset, "volume", "+300%", "binance"); d.verify(i, "okx", True, "seen"); d.rules(i, fam); d.test(i)
    return i


def opened(d, stop=95.0, **k):
    t = rk(d, idea(d, **k), stop); d.human(f"APPROVE {t}"); d.execute(t); return t


def test_risk_cap_binds_with_wide_stop_and_exposure_with_tight(d):
    t = d.of("ticket", ticket=rk(d, idea(d), 95.0))[0]["data"]
    assert t["size"] <= 1000 and t["risk_eur"] < 300
    d.L = {**d.L, "max_total_exposure": 5}
    t = d.of("ticket", ticket=rk(d, idea(d), 95.0))[0]["data"]
    assert t["risk_eur"] == pytest.approx(300, abs=.1)


def test_exposure_cap_across_positions(d):
    opened(d)
    with pytest.raises(D.Refused, match="exposure"): rk(d, idea(d), 95.0)
    assert d.of("veto")


def test_two_tickets_cannot_both_fill(d):
    a, b = rk(d, idea(d), 95.0), rk(d, idea(d), 95.0)
    d.human(f"APPROVE {a}"); d.human(f"APPROVE {b}"); d.execute(a)
    with pytest.raises(D.Refused, match="exposure"): d.execute(b)


@pytest.mark.parametrize("m", ["yes, do it", "approve it", "APPROVE", "APPROVE TF-0001 and TF-0002", "ok TF-0001"])
def test_only_id_approval(d, m):
    rk(d, idea(d), 95.0)
    with pytest.raises(D.Refused): d.human(m)
    with pytest.raises(D.Refused, match="not approved"): d.execute("TF-0001")


def test_execute_needs_ticket_and_only_once(d):
    with pytest.raises(D.Refused): d.execute("")
    t = opened(d)
    with pytest.raises(D.Refused, match="already"): d.execute(t)


def test_reject_expiry_drift_stale(d):
    t = rk(d, idea(d), 95.0); d.human(f"REJECT {t}")
    with pytest.raises(D.Refused, match="not approved"): d.execute(t)
    t = rk(d, idea(d), 95.0); d.human(f"APPROVE {t}")
    d.feed.px = 102
    with pytest.raises(D.Refused, match="moved"): d.execute(t)
    d.feed.px = 94
    with pytest.raises(D.Refused, match="invalidation"): d.execute(t)
    d.feed.px, d.feed.age = 100, 3600
    with pytest.raises(D.Refused, match="stale"): d.execute(t)
    d.feed.age = 0; d.clock[0] += 5 * 3600
    with pytest.raises(D.Refused, match="expired"): d.execute(t)


def test_failed_check_kills_and_never_reaches_risk(d, monkeypatch):
    seen = []
    monkeypatch.setattr(bt, "in_sample", lambda s: BAD); monkeypatch.setattr(bt, "out_of_sample", lambda s: seen.append(1) or GOOD)
    i = idea(d)
    assert not seen and d.of("kill")
    with pytest.raises(D.Refused, match="killed"): rk(d, i, 95.0)
    monkeypatch.setattr(bt, "in_sample", lambda s: GOOD); monkeypatch.setattr(bt, "out_of_sample", lambda s: BAD)
    with pytest.raises(D.Refused, match="killed"): rk(d, idea(d), 95.0)


def test_oos_window_not_reused_for_tweaks(d):
    idea(d)
    i = d.flag("BTCUSDT", "v", "1", "binance"); d.verify(i, "okx", True, ""); d.rules(i, "breakout", {"vol_x": 3.0})
    assert d.test(i) is False


def test_second_source(d):
    i = d.flag("BTCUSDT", "v", "1", "binance")
    with pytest.raises(D.Refused, match="differ"): d.verify(i, "Binance ", True, "")
    with pytest.raises(D.Refused, match="second source"): d.rules(i, "breakout")
    d.verify(i, "okx", False, "")
    with pytest.raises(D.Refused): d.rules(i, "breakout")


def test_roles(d):
    for role, kind in [("market-analyst", "rules"), ("desk-lead", "fill"), ("strategist", "ticket"), ("risk-manager", "decision"), ("desk-lead", "decision")]:
        with pytest.raises(D.Refused): d.post(role, kind, "x")


def test_invalidation_wakes_target_does_not(d):
    opened(d); d.feed.bar(94, 101)
    assert len(d.watch()) == 1 and d.of("close")[0]["data"]["why"] == "invalidation"
    assert d.of("postmortem") and len(d.of("logged")) == 2 and not d.positions()
    opened(d); d.feed.bar(99, 115)
    assert d.watch() == [] and d.of("close")[1]["data"]["why"] == "target"


def test_gap_fills_at_worse_open_and_short_side(d):
    opened(d, stop=105.0, fam="breakdown"); d.feed.bar(108, 112, o=110)
    d.watch(); c = d.of("close")[0]["data"]
    assert c["price"] == pytest.approx(110 * 1.0005) and c["net"] < 0


def test_accounting(d):
    opened(d); f = d.of("fill")[0]["data"]; d.feed.bar(94, 101); d.watch(); c = d.of("close")[0]["data"]
    want = f["qty"] * (c["price"] - f["price"]) - f["qty"] * (c["price"] + f["price"]) * .0005 - c["funding_est"]
    assert c["net"] == pytest.approx(want) and d.equity() == pytest.approx(10000 + want)


def test_daily_loss_flattens_and_pauses_then_resumes(d):
    d.L = {**d.L, "max_total_exposure": 1.0, "max_risk_per_trade": .5}
    opened(d, stop=50.0); d.feed.px = 90; d.feed.bar(90, 100)
    assert d.watch() == [] and not d.positions() and d.paused() == "daily loss limit"
    d.L["max_total_exposure"] = .1; d.feed.px = 100
    with pytest.raises(D.Refused, match="paused"): rk(d, idea(d), 95.0)
    d.clock[0] += 86400
    assert d.paused() is None


def test_stale_test_data_vetoed(d):
    i = idea(d); d.clock[0] += 10 * 86400
    with pytest.raises(D.Refused, match="90 days"): rk(d, i, 95.0)


def test_event_block(d, monkeypatch):
    monkeypatch.setattr(D, "catalysts", lambda: [{"ts": d.clock[0] + 600, "name": "CPI"}])
    with pytest.raises(D.Refused, match="CPI"): rk(d, idea(d), 95.0)


def test_log_tamper_and_delete_detected(d):
    opened(d); lines = d.log.read_text().splitlines()
    d.log.write_text("\n".join(lines[:3] + lines[4:]) + "\n")
    with pytest.raises(D.Refused, match="altered"): d.post("desk-lead", "say", "x")


def test_key_and_mode(tmp_path):
    assert D.check_key(["read", "trade"])
    for p in (["trade", "Withdraw"], ["trade", "enableWithdrawals"], [], ["trade", "admin"]):
        with pytest.raises(D.Refused): D.check_key(p)
    with pytest.raises(D.Refused): D.Desk(tmp_path, limits={"mode": "LIVE"})


def test_weekly_report_once_monday_9(d):
    import datetime as dt
    mon = dt.datetime(2026, 12, 28, 8, 59, tzinfo=D.AMS).timestamp()
    d.clock[0] = mon; assert d.report(True) is None
    d.clock[0] = mon + 120; assert d.report(True); assert d.report(True) is None


def test_feed_parsing(monkeypatch):
    def http(url, body=None):
        if body and body["type"] == "metaAndAssetCtxs":
            return [{"universe": [{"name": "kPEPE"}]}, [{"markPx": "0.01", "funding": "0.0001", "openInterest": "1000"}]]
        if body: return {"time": time.time() * 1000, "levels": [[{"px": "0.0099"}], [{"px": "0.0101"}]]}
        if "ticker" in url: return {"data": [{"last": "0.00001"}]}
        return {"data": [{"fundingRate": "0.0001", "fundingTime": "0", "nextFundingTime": "28800000"}]}
    monkeypatch.setattr(F, "_http", http)
    q = F.LiveFeed().quote("1000PEPEUSDT")
    assert q["price"] == pytest.approx(.01) and q["funding_ann"] == pytest.approx(.876) and time.time() - q["ts"] < 5
    s = F.LiveFeed().second_source("1000PEPEUSDT")
    assert s["price"] == pytest.approx(.01) and s["funding_ann"] == pytest.approx(.1095)


def test_second_source_falls_back_to_kraken(monkeypatch):
    import datetime as dt
    age = [0]
    def http(url, body=None):
        if "okx" in url: return {"code": "51001", "data": []}
        assert "PF_XMRUSD" in url
        if "tickers" in url: return {"ticker": {"last": 386.0, "suspended": False}}
        t = dt.datetime.fromtimestamp(time.time() - age[0], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"rates": [{"timestamp": t, "relativeFundingRate": x} for x in [9.0] + [0.0001] * 7 + [0.0003]]}
    monkeypatch.setattr(F, "_http", http)
    s = F.LiveFeed().second_source("XMRUSDT")
    assert s["source"] == "kraken" and s["price"] == 386.0
    assert s["funding_ann"] == pytest.approx(.000125 * 8760) and s["funding_ann_last_hour"] == pytest.approx(.0003 * 8760)
    age[0] = 9000
    with pytest.raises(F.FeedError, match="stale"): F.LiveFeed().second_source("XMRUSDT")
    def down(url, body=None): raise F.FeedError("okx down")
    monkeypatch.setattr(F, "_http", down)
    with pytest.raises(F.FeedError, match="okx down"): F.LiveFeed().second_source("XMRUSDT")


def test_scan(d):
    f = d.feed
    f.market = lambda: {"XYZ": {"funding_ann": .5, "open_interest": 1e7, "open_interest_usd": 1e7}, "BTC": {"funding_ann": .1, "open_interest": 1e4, "open_interest_usd": 1e9}}
    f.depth_usd = lambda c: 1e6
    assert len(d.scan()) == 1 and d.scan() == []
    f.depth_usd = lambda c: 4e5
    assert len(d.scan()) == 6


def test_open_interest_is_compared_in_coins(d):
    d.feed.depth_usd = lambda c: 1e6
    def market(coins, px): d.feed.market = lambda: {"XYZ": {"funding_ann": .1, "open_interest": coins, "open_interest_usd": coins * px}}
    d.post("market-analyst", "snapshot", "old format", oi={"XYZ": 1e7}, depth={})
    market(2e7, 1); assert d.scan() == []                    # old snapshot has no coin count: only sets the baseline
    market(2e7, 1.5); assert d.scan() == []                  # price +50%, same coins
    market(2.4e7, 1); assert len(d.scan()) == 1              # coins +20%, dollars -20%
    assert d.of("flag")[-1]["data"]["value"] == "+20%"


def test_scan_due_goes_by_age_of_last_scan(d):
    d.feed.market, d.feed.depth_usd = (lambda: {}), (lambda c: 1e6)
    assert d.scan_due()
    d.scan(); assert not d.scan_due()
    d.clock[0] += 4 * 3600; assert not d.scan_due()
    d.clock[0] += 1; assert d.scan_due()


def test_kill_switch_until_reset(d):
    d.L = {**d.L, "max_total_exposure": 1.0, "max_risk_per_trade": .5}
    opened(d, stop=50.0); d.feed.px = 80; d.feed.bar(80, 100); d.watch()
    d.clock[0] += 3 * 86400
    assert d.paused() == "kill switch"
    d.human("RESET KILL SWITCH"); assert d.paused() is None
    d.watch(); assert d.paused() is None


def test_refresh_topup(tmp_path, monkeypatch):
    import datetime as dt, io, zipfile, pandas as pd
    from trading_floor import refresh as R
    (tmp_path / "clean").mkdir()
    base = pd.date_range("2026-11-30", periods=24, freq="h", tz="UTC")
    pd.DataFrame({"open_time": base, "close": 1.0}).to_parquet(tmp_path / "clean" / "BTCUSDT_1h.parquet")
    (tmp_path / "universe.csv").write_text("month,rank,symbol,quote_volume_usdt\n2026-11,1,BTCUSDT,1\n")
    def fetch(url, dest):
        day = url[-14:-4]
        if day == "2026-12-03": return "missing"
        t0 = int(pd.Timestamp(day, tz="UTC").timestamp() * 1000)
        rows = "\n".join(f"{t0 + h * 3600000},1,2,0.5,1.5,10,{t0},15,3,5,7,0" for h in range(24))
        import os; os.makedirs(os.path.dirname(dest), exist_ok=True)
        with zipfile.ZipFile(dest, "w") as z: z.writestr("x.csv", rows)
        return "ok"
    monkeypatch.setattr(R.fd, "fetch", fetch)
    assert R.refresh(tmp_path, dt.date(2026, 12, 4)) == {"ok": 4, "missing": 2}
    t = pd.read_parquet(tmp_path / "topup" / "BTCUSDT_1h.parquet")
    assert len(t) == 48 and t.open_time.min() == pd.Timestamp("2026-12-01", tz="UTC") and t.high.max() == 2


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0, -5])
def test_bad_stop_refused(d, bad):
    with pytest.raises(D.Refused): rk(d, idea(d), bad)
    assert not d.of("ticket")


def two(d):
    a = opened(d, stop=72.0, asset="AUSDT")
    d.L = {**d.L, "max_total_exposure": .3}
    return a, opened(d, stop=72.0, asset="BUSDT")


def test_dead_feed_does_not_block_other_stops(d):
    a, b = two(d); d.feed.dead = {"AUSDT"}; d.feed.bar(20, 101)
    assert len(d.watch()) == 1 and [p["ticket"] for p in d.positions()] == [a]
    d.watch(); assert len([e for e in d.of("say") if "No live data" in e["text"]]) == 1


def test_loss_checked_before_ticket_without_watch(d):
    d.L = {**d.L, "max_total_exposure": .3}
    i, _ = idea(d), opened(d, stop=80.0); d.feed.px = 60
    with pytest.raises(D.Refused, match="paused"): rk(d, i, 50.0)
    assert not d.positions()


def test_day_baseline_includes_open_profit(d):
    d.clock[0] = d.day_start() + 23 * 3600
    d.L = {**d.L, "max_total_exposure": .5}
    opened(d, stop=5.0, asset="AUSDT"); d.feed.pxs = {"AUSDT": 170}; d.watch()
    opened(d, asset="BUSDT"); d.clock[0] += 7200
    assert d.day_open_equity() > 10200


def test_interrupted_flatten_and_close_are_finished(d, monkeypatch):
    two(d); d.post("risk-manager", "pause", "x", scope="day"); d.clock[0] += 60
    d.watch(); assert not d.positions()
    d.clock[0] += 86400; opened(d); d.feed.bar(94, 101)
    pm = d._postmortem
    monkeypatch.setattr(d, "_postmortem", lambda t: 1 / 0)
    with pytest.raises(ZeroDivisionError): d.watch()
    monkeypatch.setattr(d, "_postmortem", pm)
    assert len(d.watch()) == 1 and len(d.of("postmortem")) == 3 and d.watch() == []


def test_trim_keeps_cap_and_books_all_pnl(d):
    opened(d, stop=72.0); d.feed.px = 120; d.feed.bar(100, 121); d.watch()
    assert d.of("trim") and d.exposure({"BTCUSDT": 120}) <= .1 * d.equity({"BTCUSDT": 120})
    d.feed.bar(70, 121); d.watch()
    assert d.equity() == pytest.approx(10000 + d.of("close")[0]["data"]["net"])


def test_r_matches_backtest_and_exit_time(d):
    t = rk(d, idea(d), 99.0); d.human(f"APPROVE {t}"); d.feed.px = 100.9; d.execute(t); d.feed.bar(98, 101)
    d.clock[0] += 48 * 3600; d.watch(); c = d.of("close")[0]["data"]
    assert -1.2 < c["r"] < -1 and "after 0.2h" in d.of("postmortem")[0]["text"] and c["funding_est"] < .1


def test_time_exit_beats_stop_in_same_candle(d):
    opened(d); d.clock[0] += 120 * 3600; d.feed.bar(94, 101, o=100)
    assert d.watch() == [] and d.of("close")[0]["data"]["why"] == "time"


def test_tail_removal_and_odd_characters(d):
    d.post("desk-lead", "say", "a\u2028b\u0085c"); d.post("desk-lead", "say", "x")
    d.log.write_text("\n".join(d.log.read_text().split("\n")[:1]) + "\n")
    with pytest.raises(D.Refused, match="removed"): d.verify_log()


def test_report_covers_since_last_weekly(d):
    import datetime as dt
    d.clock[0] = dt.datetime(2026, 12, 28, 9, 5, tzinfo=D.AMS).timestamp(); d.report(True)
    d.clock[0] += 1800; opened(d); d.feed.bar(94, 101); d.watch()
    d.clock[0] = dt.datetime(2027, 1, 4, 12, 5, tzinfo=D.AMS).timestamp()
    assert "0/1 won" in d.report(True)["text"]


def test_no_ticket_without_live_signal(d):
    with pytest.raises(D.Refused, match="not firing"): rk(d, idea(d), None)
    assert not d.of("ticket") and not d.of("veto")


def bars(n=600, last_close=110, last_vol=100.0):
    import pandas as pd
    x = pd.DataFrame({"open_time": pd.date_range("2026-11-01", periods=n, freq="h", tz="UTC"), "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 10.0})
    x.loc[n - 1, ["close", "high", "volume"]] = [last_close, last_close + 1, last_vol]
    return x


def test_live_setup():
    s = bt.make_spec("breakout")
    assert bt.live_setup(s, bars(), 0) > 0
    assert bt.live_setup(s, bars(last_vol=11.0), 0) is None and bt.live_setup(s, bars(last_close=100.5), 0) is None


def test_oos_reuse_blocked_after_refresh(d):
    idea(d); d.clock[0] += 30 * 86400
    i = d.flag("BTCUSDT", "v", "1", "binance"); d.verify(i, "okx", True, ""); d.rules(i, "breakout", {"vol_x": 3.0})
    assert d.test(i) is False


def test_backtest_trade_by_hand(monkeypatch):
    import numpy as np, pandas as pd
    x = bars(600); more = bars(600).iloc[:30].copy()
    more["open_time"] = x.open_time.iloc[-1] + pd.to_timedelta(range(1, 31), unit="h")
    more[["open", "high", "low", "close"]] = [110.0, 111.0, 109.5, 110.0]
    more.loc[more.index[5], "low"] = 50.0                       # stop hit six bars after entry
    d = bt.prepare(pd.concat([x, more], ignore_index=True))
    monkeypatch.setattr(bt, "load", lambda s: d); monkeypatch.setattr(bt, "universe", lambda: {m: {"X"} for m in ("2026-11", "2026-12")})
    s = bt.make_spec("breakout")
    a, b = d.open_time.iloc[500], d.open_time.iloc[-1] + pd.Timedelta(days=30)
    (sym, t, r, net, why, h), = bt.run_symbol("X", s, a, b)
    px = 110 * 1.0005; stop = px - 2 * d.atr.iloc[599]; ex = stop * .9995
    assert why == "stop" and h == 6 and net == pytest.approx(ex / px - 1 - .0005 * (1 + ex / px)) and r == pytest.approx(net / ((px - stop) / px))
    d.loc[605, "low"] = 109.5                                   # no stop: file ends early, so exit at the last price
    (_, _, _, _, why, h), = bt.run_symbol("X", s, a, b)
    assert why == "time" and h == 30
