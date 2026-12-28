"""Builds the Trading Floor dashboard files from the desk's own log, live funding and the backtests. Never writes to the desk.

TF_STATE=<floor-state clone> TF_DATA=<data clone> python3 -m trading_floor.dashboard <output folder>
"""
import json, os, re, subprocess, sys, time, datetime as dt
from pathlib import Path
from . import backtest as bt, desk, feed
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
d = desk.Desk(); d.verify_log()
now, L, ev = time.time(), d.L, d.events()
iso = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def verdict(idea):
    v = d.of("verify", idea=idea)
    return "gesloten" if d.of("kill", idea=idea) else "open" if not v else "bevestigd" if v[-1]["data"]["confirmed"] else "niet bevestigd"

market, flags, seen = d.feed.market(), [], set()
for e in reversed(d.of("flag")):                     # newest funding flag per coin, last 14 days, at most 12
    if e["data"]["signal"] != "funding annualised" or e["data"]["asset"] in seen or now - e["ts"] > 14 * 86400 or len(flags) == 12:
        continue
    seen.add(e["data"]["asset"])
    f = e["data"]; coin = f["asset"].removesuffix("USDT").removeprefix("1000")
    hl, v = market.get(feed._hl(f["asset"])), d.of("verify", idea=f["idea"])
    try:
        s = d.feed.second_source(f["asset"])
    except feed.FeedError:
        s = None                                     # shown as a dash, never as zero
    status = verdict(f["idea"])
    flags.append(dict(idea=f["idea"], coin=coin, at_flag=int(f["value"].strip("%+").replace("−", "-")), hl_now=round(hl["funding_ann"] * 100) if hl else None,
                      second=round(s["funding_ann"] * 100) if s else None, second_source={"okx": "OKX", "kraken": "Kraken"}[s["source"]] if s else "Tweede beurs", status=status,
                      flagged_at=iso(e["ts"]), checked_at=iso(v[-1]["ts"]) if v else None))
flags.sort(key=lambda r: (r["status"] != "bevestigd", -abs(r["at_flag"])))

setups = []
for name in bt.FAMILIES:
    r = bt.in_sample(bt.make_spec(name))
    setups.append(dict(setup=name, trades=r["trades"], avg_r=r.get("avg_r"), passed=bool(r["pass"]), van=str(r["from"])[:10], tot=str(r["to"])[:10]))

runs = json.loads(subprocess.run(["gh", "run", "list", "-R", "reneossendrijver-ship-it/solidedge-lab", "-w", "trading-floor.yml", "-L", "100",
                                  "--json", "event,conclusion,createdAt"], capture_output=True, text=True, check=True).stdout)
sched = [r for r in runs if r["event"] == "schedule"]
pos, eq = d.positions(), d.equity(d.prices())
day0 = d.day_open_equity()
stat = [dict(as_of=iso(now), equity=round(eq, 2), start=L["paper_equity_eur"], result=round(eq - L["paper_equity_eur"], 2), positions=len(pos), exposure=round(d.exposure(d.prices()), 2),
             exposure_max=round(L["max_total_exposure"] * eq), day_loss=round(max(0, day0 - eq), 2), day_loss_max=round(L["daily_loss_limit"] * day0),
             trade_risk=round(max([p["risk_eur"] for p in pos], default=0), 2), trade_risk_max=round(L["max_risk_per_trade"] * eq),
             tickets_open=sum(1 for t in d.of("ticket") if not d.of("decision", ticket=t["data"]["ticket"]) and t["data"]["expires"] > now),
             flags=len(d.of("flag")), confirmed=sum(verdict(e["data"]["idea"]) == "bevestigd" for e in d.of("flag")), paused=d.paused() or "nee", log_entries=len(ev),
             scheduled_runs=len(sched), last_scheduled=sched[0]["createdAt"] if sched else None, last_run=runs[0]["createdAt"], mode=L["mode"])]
chat = [dict(seq=e["seq"], at=iso(e["ts"]), role=e["actor"], text=e["text"]) for e in ev if e["kind"] not in ("mark", "logged", "snapshot")][-200:]
nm = {"CPI release": "Amerikaanse inflatie (CPI)", "FOMC decision": "Rentebesluit Fed (FOMC)"}
agenda = [dict(at=iso(c["ts"]), wat=nm.get(c["name"], c["name"])) for c in desk.catalysts() if c["ts"] > now][:5]

meta = lambda *src: [{"label": "dashboard.py", "value": Path(__file__).read_text(), "type": "code", "lang": "python"}] + [{"label": "Bron", "value": s} for s in src]
for n, rows, src in (("flags", flags, ["floor.jsonl", "Hyperliquid, OKX en Kraken, " + iso(now)]), ("setups", setups, ["labdata, data-branch"]),
                     ("desk", stat, ["floor.jsonl, limits.json, GitHub Actions"]), ("chat", chat, ["floor.jsonl"]), ("agenda", agenda, ["catalysts.json"])):
    (OUT / f"{n}.json").write_text(json.dumps({"rows": rows, "meta": meta(*src)}, ensure_ascii=False, allow_nan=False))
    print(n, json.dumps(rows if n != "chat" else len(rows), ensure_ascii=False))
