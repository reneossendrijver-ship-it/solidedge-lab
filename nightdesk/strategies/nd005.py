import numpy as np
from ._common import out, first_in
CARD = dict(id="ND-005", name="Laggards follow Bitcoin", family="btc_lead", calendar=False, coins="alts",
  behavior="Coins that did not move yet follow after a sharp Bitcoin move.",
  why="Attention and market-making capital go to Bitcoin first; smaller coins are repriced later.",
  trigger="Bitcoin moves more than `thr` in 4 hours while the coin did less than a quarter of that.",
  window="12 hours", disproof="Laggards stay behind: they lagged because they are weak or strong on their own.")
SETTINGS = dict(thr=0.02, stop_atr=1.5, hold_h=12)
def signals(d, btc, s):
    b, r = btc.close / btc.close.shift(4) - 1, d.close / d.close.shift(4) - 1
    lag = b.abs() - r * np.sign(b)
    slow = r * np.sign(b) < b.abs() / 4
    return out(d, first_in((b > s["thr"]) & slow, 24), first_in((b < -s["thr"]) & slow, 24), lag / (d.atr / d.close))
