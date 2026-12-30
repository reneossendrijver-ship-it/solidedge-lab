import numpy as np
from ._common import out
CARD = dict(id="ND-003", name="Round-number rejection", family="round_number", calendar=False, coins="top30",
  behavior="Price pokes through a round number and falls back within the hour.",
  why="People place orders and take-profits at round prices, so stops bunch just behind them.",
  trigger="First touch in 72 hours of a round level (half a power of ten), candle closes back on the old side.",
  window="24 hours", disproof="Price breaks through the round number after all.")
SETTINGS = dict(quiet_h=72, stop_atr=1.5, hold_h=24)
def signals(d, btc, s):
    step = 10.0 ** np.floor(np.log10(d.close.shift())) / 2
    up, dn = np.ceil(d.close.shift() / step) * step, np.floor(d.close.shift() / step) * step
    q = int(s["quiet_h"])
    ph, pl = d.high.rolling(q).max().shift(), d.low.rolling(q).min().shift()
    short = (d.high >= up) & (d.close < up) & (ph < up)
    long = (d.low <= dn) & (d.close > dn) & (pl > dn) & (dn > 0)
    return out(d, long, short & ~long, d.vol_n)
