from ._common import out, first_in
CARD = dict(id="ND-006", name="Rebound after a market-wide cascade", family="liquidation", calendar=False, coins="alts",
  behavior="After a market-wide forced sell-off the hardest-hit coins bounce.",
  why="Exchanges close leveraged longs at any price. When that selling ends, nobody is left to push price down.",
  trigger="Bitcoin fell more than `thr` in 4 hours within the last 12 hours, and has its first green hour on high volume; buy the coin that fell most for its normal daily range.",
  window="24 hours", disproof="Coins keep falling after the first green hour.")
SETTINGS = dict(thr=0.04, stop_atr=2.0, hold_h=24)
def signals(d, btc, s):
    drop = (btc.close / btc.close.shift(4) - 1 < -s["thr"]).shift(fill_value=False).rolling(12, min_periods=1).max().astype(bool)
    fell = (d.close / d.close.shift(24) - 1) / (d.atr / d.close)
    x = first_in(drop & (btc.close > btc.open) & (btc.vol_n > 2), 24)
    return out(d, x & (fell < 0), x & False, -fell)
