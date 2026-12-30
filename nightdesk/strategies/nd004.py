from ._common import out
CARD = dict(id="ND-004", name="New York open follow-through", family="session_open", calendar=False, coins="top30",
  behavior="A strong first move after the US stock open continues through the US session.",
  why="Large funds split orders over the day, so the first push is followed by more of the same.",
  trigger="Weekday (US holidays included) 10:00-11:00 New York candle closes; move since 09:00 is more than `thr` daily ranges.",
  window="5 hours, flat by the US close", disproof="The rest of the session is a coin toss after a strong open.")
SETTINGS = dict(thr=0.5, stop_atr=1.0, hold_h=5)
def signals(d, btc, s):
    ny = d.open_time.dt.tz_convert("America/New_York")
    mv = (d.close - d.open.shift(1)) / d.atr
    t = (ny.dt.hour == 10) & (ny.dt.dayofweek < 5)
    return out(d, t & (mv > s["thr"]), t & (mv < -s["thr"]), mv.abs())
