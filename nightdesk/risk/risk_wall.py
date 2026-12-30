"""The risk wall. Plain Python, no AI. Every paper entry must pass here; exits never need permission."""
import datetime as dt, json, math, statistics
from pathlib import Path
from .. import paths

LIMITS = json.loads((Path(__file__).parent / "limits.json").read_text())
COST = 0.0005 * 2 + 0.0005 * 2                    # fees and slippage, both sides


def refuse(order, why):
    paths.REPORTS.mkdir(parents=True, exist_ok=True)
    with (paths.REPORTS / "risk.log").open("a") as f:
        f.write(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} {order['id']} REFUSED {why}\n")
    return None, why


def locks(acc, now):
    """Account-wide reasons to refuse any entry. acc: equity, peak, day_start, week_start."""
    if not all(math.isfinite(acc[k]) and acc[k] > 0 for k in ("equity", "peak", "day_start", "week_start")):
        return "account figures are not valid"
    if acc["equity"] <= acc["peak"] * (1 - LIMITS["drawdown_stop"]) + 1e-9 and not paths.STOP.exists():
        paths.STOP.parent.mkdir(parents=True, exist_ok=True)
        paths.STOP.write_text(f"{now.isoformat()} equity {acc['equity']:.2f} is 5% below the peak {acc['peak']:.2f}\n")
    if paths.STOP.exists(): return "STOP.flag exists"
    if acc["equity"] <= acc["day_start"] * (1 - LIMITS["daily_loss"]) + 1e-9: return "daily loss limit reached"
    if acc["equity"] <= acc["week_start"] * (1 - LIMITS["weekly_loss"]) + 1e-9: return "weekly loss limit reached"
    return None


def check(order, acc, open_trades, now):
    """order: id, family, side, entry, stop, spread, spreads (history), price_time. Returns (notional in EUR, None) or (None, reason)."""
    why = locks(acc, now)
    if why: return refuse(order, why)
    if not all(math.isfinite(order[k]) and order[k] > 0 for k in ("entry", "stop")): return refuse(order, "price or stop is not valid")
    if (order["entry"] - order["stop"]) * order["side"] <= 0: return refuse(order, "stop is on the wrong side")
    age = now.timestamp() - order["price_time"]
    if not -5 <= age <= LIMITS["max_price_age_sec"]: return refuse(order, f"price is {age:.0f} seconds old")
    h = order["spreads"]
    top = LIMITS["spread_times_median"] * statistics.median(h) if len(h) >= 24 else LIMITS["max_spread_without_history"]
    if not 0 <= order["spread"] <= max(top, 1e-9): return refuse(order, "spread is too wide")
    if len(open_trades) >= LIMITS["max_open_trades"]: return refuse(order, "already 4 open trades")
    eq = acc["equity"]
    fam = sum(t["risk_eur"] for t in open_trades if t["family"] == order["family"])
    total = sum(t["risk_eur"] for t in open_trades)
    room = min(LIMITS["per_trade"] * eq, LIMITS["same_family"] * eq - fam, LIMITS["all_open"] * eq - total)
    if LIMITS["same_family"] * eq - fam < 0.001 * eq: return refuse(order, "family limit: same behavior already has 0.5% at risk")
    if room < 0.001 * eq: return refuse(order, "all open trades together already risk 1.5%")
    loss = abs(order["entry"] - order["stop"]) / order["entry"] + COST
    cash = LIMITS["max_total_notional"] * eq - sum(t["notional"] for t in open_trades)
    size = min(room / loss, cash)
    if size < 10: return refuse(order, "no cash left without borrowing")
    return size, None
