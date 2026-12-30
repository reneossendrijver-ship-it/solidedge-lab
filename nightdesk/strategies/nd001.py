from ._common import out
CARD = dict(id="ND-001", name="Weekend fade", family="weekend", calendar=False, coins="top30",
  behavior="Large weekend moves are partly given back on Monday.",
  why="Order books are thin while desks are closed, so small flows push price too far. Desks return Sunday night and trade it back.",
  trigger="Sunday 21:00-22:00 UTC candle closes; price moved more than `thr` daily ranges since Friday 22:00 UTC.",
  window="24 hours", disproof="Monday continues the weekend move as often as it reverses.")
SETTINGS = dict(thr=1.0, stop_atr=2.0, hold_h=24)
def signals(d, btc, s):
    mv = (d.close - d.close.shift(48)) / d.atr
    t = (d.open_time.dt.dayofweek == 6) & (d.open_time.dt.hour == 21)
    return out(d, t & (mv < -s["thr"]), t & (mv > s["thr"]), mv.abs())
