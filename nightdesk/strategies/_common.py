"""Helpers for strategies. A strategy file has CARD, SETTINGS (max 3) and signals(d, btc, s) -> (side, strength).
side is +1/-1/0 per CLOSED hourly candle; the trade starts on the next candle."""
import numpy as np
import pandas as pd


def first_in(x, hours):
    """Keep only the first True within `hours`."""
    x = x.fillna(False).astype(bool)
    return x & ~(x.shift(fill_value=False).rolling(hours, min_periods=1).max().astype(bool))


def out(d, long, short, strength):
    side = np.where(long.fillna(False), 1, np.where(short.fillna(False), -1, 0)).astype(int)
    return side, pd.Series(strength, index=d.index).fillna(0).to_numpy(float)
