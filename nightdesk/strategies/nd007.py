from ._common import out, first_in
CARD = dict(id="ND-007", name="Pump-day hangover", family="hype", calendar=False, coins="alts",
  behavior="Coins that jump 30% in a day give a large part back within two days.",
  why="Late buyers chase the move with leverage; early holders sell to them, and the late buyers must then get out.",
  trigger="Up more than `thr` in 24 hours at any point in the last 24 hours, then the first close under the low of the previous 6 hours.",
  window="48 hours", disproof="The coin makes a new high after the first break.")
SETTINGS = dict(thr=0.30, stop_atr=1.5, hold_h=48)
def signals(d, btc, s):
    up = d.close / d.close.shift(24) - 1
    hot = (up > s["thr"]).shift(fill_value=False).rolling(24, min_periods=1).max().astype(bool)
    return out(d, hot & False, first_in(hot & (d.close < d.low.shift().rolling(6).min()), 48), up.rolling(24).max())
