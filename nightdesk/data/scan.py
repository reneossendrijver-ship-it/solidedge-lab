"""Live market scan for the researcher: next 24 hours of events, last 24 hours of behavior. Facts only, no advice.
    python -m nightdesk.data.scan"""
import datetime as dt, json
from ..engine.feed import Feed
from .. import paths

def main():
    now, f = dt.datetime.now(dt.timezone.utc), Feed()
    ev = json.loads((paths.ROOT.parent / "trading_floor" / "catalysts.json").read_text())
    nxt = [e for e in ev if 0 <= (dt.datetime.fromisoformat(e["utc"]) - now).total_seconds() <= 86400]
    print(f"Scan {now:%Y-%m-%d %H:%M} UTC | events next 24h: {[e['name'] for e in nxt] or 'none (CPI and Fed only)'}")
    print("Missing sources: token unlocks, index changes, liquidations")
    rows, bad = [], []
    for y in sorted(set(f.universe()) | {"BTCUSDT"}):
        try: d = f.frame(y)
        except Exception as e: bad.append(y); continue
        c = d.close
        rows.append((y, c.iloc[-1], c.iloc[-1] / c.iloc[-25] - 1, c.iloc[-1] / c.iloc[-169] - 1, d.f.tail(24).mean() * 8760, d.volume.tail(24).sum() / (d.volume.tail(24 * 21).sum() / 21)))
    print(f"{'coin':14}{'price':>12}{'24h':>8}{'7d':>8}{'funding/yr':>12}{'volume x':>10}")
    for r in sorted(rows, key=lambda r: r[2]): print(f"{r[0]:14}{r[1]:12.5g}{r[2]:8.1%}{r[3]:8.1%}{r[4]:12.1%}{r[5]:10.1f}")
    if bad: print("No data:", ", ".join(bad))

if __name__ == "__main__": main()
