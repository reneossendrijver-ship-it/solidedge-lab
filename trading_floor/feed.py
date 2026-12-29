"""Public market data, no keys. Primary: Hyperliquid. Independent second source: OKX, or Kraken for coins OKX does not list."""
import datetime, json, time, urllib.request


class FeedError(RuntimeError):
    pass


def _http(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "trading-floor"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as e:
        raise FeedError(f"no live data from {url.split('/')[2]}: {e}") from e


def _hl(sym):
    b = sym.removesuffix("USDT")
    return "k" + b[4:] if b.startswith("1000") else b


class LiveFeed:
    HL = "https://api.hyperliquid.xyz/info"

    def market(self):
        """{coin: {price, funding_ann, open_interest, open_interest_usd, ts}} for every listed perp."""
        meta, ctx = _http(self.HL, {"type": "metaAndAssetCtxs"})
        now, out = time.time(), {}
        for m, c in zip(meta["universe"], ctx):
            if m.get("isDelisted") or not c.get("markPx"):
                continue
            px = float(c["markPx"])
            out[m["name"]] = {"price": px, "funding_ann": float(c["funding"]) * 8760,   # hourly funding
                              "open_interest": float(c["openInterest"]), "open_interest_usd": float(c["openInterest"]) * px, "ts": now, "source": "hyperliquid"}
        return out

    def quote(self, sym):
        q = self.market().get(_hl(sym))
        if not q:
            raise FeedError(f"{sym} is not listed on Hyperliquid")
        book = _http(self.HL, {"type": "l2Book", "coin": _hl(sym)})          # carries the exchange's own timestamp
        bids, asks = book["levels"]
        if not bids or not asks:
            raise FeedError(f"empty order book for {sym}")
        return {**q, "price": (float(bids[0]["px"]) + float(asks[0]["px"])) / 2, "ts": book["time"] / 1000}

    def depth_usd(self, sym, band=0.005):
        """Resting size within `band` of mid. The API returns 20 levels a side, so this is a lower bound on liquid coins."""
        bids, asks = _http(self.HL, {"type": "l2Book", "coin": _hl(sym)})["levels"]
        mid = (float(bids[0]["px"]) + float(asks[0]["px"])) / 2
        return sum(float(x["px"]) * float(x["sz"]) for x in bids + asks if abs(float(x["px"]) / mid - 1) <= band)

    def candles(self, sym, since):
        """Closed or running 1-minute candles that began at or after `since` (epoch seconds)."""
        rows = _http(self.HL, {"type": "candleSnapshot", "req": {"coin": _hl(sym), "interval": "1m",
                     "startTime": int(since * 1000), "endTime": int(time.time() * 1000)}})
        return [{"t": r["t"] / 1000, **{k: float(r[k]) for k in "ohlc"}} for r in rows if r["t"] >= since * 1000]

    def hourly(self, sym, bars=600):
        """Closed 1-hour candles, in the backtest's column names."""
        import pandas as pd
        now = time.time()
        rows = _http(self.HL, {"type": "candleSnapshot", "req": {"coin": _hl(sym), "interval": "1h",
                     "startTime": int((now - bars * 3600) * 1000), "endTime": int(now * 1000)}})
        d = pd.DataFrame([{"open_time": r["t"], **{n: float(r[k]) for n, k in zip(("open", "high", "low", "close", "volume"), "ohlcv")}}
                          for r in rows if r["T"] < now * 1000])
        if d.empty or now - d.open_time.iloc[-1] / 1000 > 7500:
            raise FeedError(f"no recent hourly candles for {sym}")
        d["open_time"] = pd.to_datetime(d.open_time, unit="ms", utc=True)
        return d

    def second_source(self, sym):
        b = sym.removesuffix("USDT")
        scale = 1000 if b.startswith("1000") else 1
        inst = f"{b[4:] if scale == 1000 else b}-USDT-SWAP"
        t = _http(f"https://www.okx.com/api/v5/market/ticker?instId={inst}")["data"]
        f = _http(f"https://www.okx.com/api/v5/public/funding-rate?instId={inst}")["data"]
        if not t or not f:                                   # an OKX outage raises above; only "not listed" goes to Kraken
            return self._kraken(b[4:] if scale == 1000 else b, scale)
        hrs = (int(f[0]["nextFundingTime"]) - int(f[0]["fundingTime"])) / 3.6e6
        return {"price": float(t[0]["last"]) * scale, "funding_ann": float(f[0]["fundingRate"]) * 8760 / hrs, "source": "okx"}

    def _kraken(self, coin, scale=1):
        """Kraken sets funding every hour and it jumps around, so the figure is the last 8 hours' average, comparable to OKX."""
        url, inst = "https://futures.kraken.com/derivatives/api/v3", f"PF_{'XBT' if coin == 'BTC' else coin}USD"
        t = _http(f"{url}/tickers/{inst}").get("ticker")
        r = _http(f"{url}/historical-funding-rates?symbol={inst}").get("rates") or []
        if not t or t.get("suspended") or len(r) < 8:
            raise FeedError(f"{coin} is not trading on OKX or Kraken")
        if time.time() - datetime.datetime.fromisoformat(r[-1]["timestamp"].replace("Z", "+00:00")).timestamp() > 7500:
            raise FeedError(f"Kraken funding for {coin} is stale")
        h = [x["relativeFundingRate"] * 8760 for x in r[-8:]]
        return {"price": float(t["last"]) * scale, "funding_ann": sum(h) / 8, "funding_ann_last_hour": h[-1],
                "funding_ann_8h_range": [min(h), max(h)], "source": "kraken"}
