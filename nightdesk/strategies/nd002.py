from ._common import out, first_in
CARD = dict(id="ND-002", name="Stop sweep of the weekly low/high", family="stop_sweep", calendar=False, coins="top30",
  behavior="Price dips through the 7-day low, triggers stops, then closes back above it.",
  why="Traders keep placing stops just past obvious highs and lows. When those are used up, the forced orders stop.",
  trigger="Candle breaks the previous 168-hour low (high) but closes back inside, on more than `vol_x` times normal volume.",
  window="24 hours", disproof="Price keeps breaking in the same direction after the sweep.")
SETTINGS = dict(vol_x=2.0, stop_atr=1.5, hold_h=24)
def signals(d, btc, s):
    lo, hi = d.low.rolling(168).min().shift(), d.high.rolling(168).max().shift()
    v = d.vol_n > s["vol_x"]
    return out(d, first_in((d.low < lo) & (d.close > lo) & v, 24), first_in((d.high > hi) & (d.close < hi) & v, 24), d.vol_n)
