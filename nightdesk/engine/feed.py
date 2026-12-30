"""Public Hyperliquid prices, no keys. Candles, funding and order book for the paper engine."""
import io, time, urllib.request
import pandas as pd
from trading_floor import feed as tf_feed
from trading_floor.feed import FeedError, LiveFeed, _hl
from trading_floor.backtest import prepare

UNIVERSE = "https://raw.githubusercontent.com/reneossendrijver-ship-it/solidedge-lab/data/universe.csv"


_raw = tf_feed._http


def _http(url, body=None):
    """Same call as Trading Floor, but waits and retries when the exchange says 'too many requests'."""
    for wait in (3, 8, 20, 0):
        try: return _raw(url, body)
        except FeedError as e:
            if "429" not in str(e) or not wait: raise
            time.sleep(wait)


class PatientFeed(LiveFeed):
    def _call(self, name, *a):
        for wait in (3, 8, 20, 0):
            try: return getattr(super(), name)(*a)
            except FeedError as e:
                if "429" not in str(e) or not wait: raise
                time.sleep(wait)
    def hourly(self, *a): return self._call("hourly", *a)
    def candles(self, *a): return self._call("candles", *a)


class Feed:
    def __init__(self): self.f = PatientFeed()

    def universe(self):
        """Top 30 coins of the last complete month, from the verified monthly file."""
        with urllib.request.urlopen(UNIVERSE, timeout=20) as r: u = pd.read_csv(io.BytesIO(r.read()))
        return list(u[u.month == u.month.max()].symbol)

    def frame(self, sym):
        """Closed hourly candles with the same columns as the backtest."""
        d = self.f.hourly(sym, 700)
        rows, since = [], int(d.open_time.iloc[0].timestamp() * 1000)
        while True:                                          # the API returns at most 500 rows a call
            r = _http(LiveFeed.HL, {"type": "fundingHistory", "coin": _hl(sym), "startTime": since})
            rows += r
            if len(r) < 500: break
            since = r[-1]["time"] + 1
        if not rows: raise FeedError(f"no funding history for {sym}")
        f = pd.DataFrame({"funding_time": pd.to_datetime([x["time"] for x in rows], unit="ms", utc=True), "funding_rate": [float(x["fundingRate"]) for x in rows]})
        p = prepare(d, f)
        p["f_long"] = p.f
        eight = p.f.rolling(8).mean() * 8760                 # hourly funding, read every 8 hours like the tested data
        p["fann"] = eight.where(p.open_time.dt.hour % 8 == 0).ffill(limit=8)
        return p

    def book(self, sym):
        b = _http(LiveFeed.HL, {"type": "l2Book", "coin": _hl(sym)})
        bid, ask = (float(b["levels"][k][0]["px"]) for k in (0, 1))
        return dict(bid=bid, ask=ask, mid=(bid + ask) / 2, spread=(ask - bid) / ((ask + bid) / 2), time=b["time"] / 1000)

    def minutes(self, sym, since): return self.f.candles(sym, since)
