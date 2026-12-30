from ._common import out, first_in
CARD = dict(id="ND-009", name="Low-volume shock fades", family="thin_shock", calendar=False, coins="top30",
  behavior="A big one-hour jump on ordinary volume is mostly undone.",
  why="One impatient order in an empty book moves price without new information; market makers refill and price returns.",
  trigger="One-hour move over `thr` daily ranges while volume is below 1.5 times normal.",
  window="12 hours", disproof="Quiet jumps keep going, because somebody knew something.")
SETTINGS = dict(thr=0.5, stop_atr=1.5, hold_h=12)
def signals(d, btc, s):
    mv = (d.close - d.open) / d.atr
    q = d.vol_n < 1.5
    return out(d, first_in(q & (mv < -s["thr"]), 12), first_in(q & (mv > s["thr"]), 12), mv.abs())
