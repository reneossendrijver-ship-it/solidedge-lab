from ._common import out
CARD = dict(id="ND-008", name="Funding flips negative after a long-crowded week", family="funding_crowd", calendar=False, coins="top30",
  behavior="When longs stop paying after a crowded week, the clean-out is mostly done and price recovers.",
  why="Funding is the fee crowded longs pay. A flip below zero shows they were closed out and late shorts now pay.",
  trigger="7-day average funding above `ann` a year, latest settled rate below zero for the first time in 7 days.",
  window="48 hours", disproof="Price keeps sliding after the flip.")
SETTINGS = dict(ann=0.10, stop_atr=2.0, hold_h=48)
def signals(d, btc, s):
    f = d.fann
    neg = f < 0
    x = neg & (neg.shift(fill_value=False).rolling(168).max() == 0) & (f.shift().rolling(168, min_periods=150).mean() > s["ann"])
    return out(d, x, x & False, f.shift().rolling(168, min_periods=150).mean())
