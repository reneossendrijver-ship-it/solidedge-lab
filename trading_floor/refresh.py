"""Add the days after the last monthly Binance file, so 'the last 90 days' really is the last 90 days."""
import datetime as dt, os, sys, tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))
import fetch_data as fd


def refresh(data, today=None):
    data, today = Path(data), today or dt.datetime.now(dt.timezone.utc).date()
    u = pd.read_csv(data / "universe.csv")
    syms = sorted(set(u[u.month.isin(sorted(u.month.unique())[-4:])].symbol) | {"BTCUSDT", "ETHUSDT"})
    first = pd.read_parquet(data / "clean" / "BTCUSDT_1h.parquet", columns=["open_time"]).open_time.max().date() + dt.timedelta(days=1)
    days = [first + dt.timedelta(days=i) for i in range((today - first).days)]
    (data / "topup").mkdir(exist_ok=True)
    stats = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        def get(job):
            s, d = job
            dest = os.path.join(tmp, s, f"{d}.zip")
            return s, dest, fd.fetch(f"{fd.BASE}data/futures/um/daily/klines/{s}/1h/{s}-1h-{d}.zip", dest)
        with ThreadPoolExecutor(12) as ex:
            got = list(ex.map(get, [(s, d) for s in syms for d in days]))
        for s in syms:
            parts = []
            for y, dest, res in got:
                if y == s:
                    stats[res] += 1
                    if res in ("ok", "cached"):
                        parts.append(fd.read_zip_csv(dest, fd.KCOLS))
            if parts:
                df = pd.concat(parts, ignore_index=True).drop(columns=["ignore", "close_time"], errors="ignore")
                df["open_time"] = fd.to_utc(df["open_time"])
                num = [c for c in df if c != "open_time"]
                df[num] = df[num].apply(pd.to_numeric, errors="coerce")
                fd.check_klines(s, df).to_parquet(data / "topup" / f"{s}_1h.parquet", index=False)
    return dict(stats)


if __name__ == "__main__":
    print(refresh(sys.argv[1]))
