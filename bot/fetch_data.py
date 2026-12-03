"""
SolidEdge Lab - Night 2 data download (draait op Rene's eigen computer).

Wat het doet:
  1. Haalt de lijst van ALLE Binance USDT-M perps op (ook delisted) uit data.binance.vision.
  2. Downloadt per maand 1h-candles en funding rates voor de laatste N jaar.
  3. Controleert elk zipbestand met de officiele SHA256-checksum.
  4. Bepaalt per maand de top-30 op volume (geen survivorship bias).
  5. Integriteitschecks: gaten, dubbele bars, nul-volume, rare prints. Niets wordt verzonnen of opgevuld.
  6. Schrijft data/clean/*.parquet, data/universe.csv, data/integrity_log.md, data/sources.md
  7. Pakt alles in upload_pack_partNN.zip (max 25 MB per deel) om in de chat te uploaden.

Gebruik:
  pip install pandas pyarrow requests
  python fetch_data.py            (standaard 4 jaar)
  python fetch_data.py --years 4 --top 30
Het script kan veilig opnieuw gestart worden: al gedownloade bestanden worden overgeslagen.
"""
import argparse, hashlib, io, os, re, sys, zipfile, datetime as dt
from concurrent.futures import ThreadPoolExecutor, as_completed
import xml.etree.ElementTree as ET

import requests
import pandas as pd

BASE = "https://data.binance.vision/"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # solidedge-lab/
RAW = os.path.join(ROOT, "data", "raw")
CLEAN = os.path.join(ROOT, "data", "clean")
KCOLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
         "quote_volume", "trades", "taker_buy_volume", "taker_buy_quote_volume", "ignore"]
SESSION = requests.Session()
MANUAL_EXCLUDE = ["PAXGUSDT", "SPYUSDT"]  # goud-token en S&P500-ETF: geen crypto-gedrag
LOG = []


def now_utc():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def s3_list(prefix):
    """Lijst 'mappen' onder een prefix in de publieke S3-bucket."""
    out, marker = [], ""
    while True:
        r = SESSION.get(S3, params={"delimiter": "/", "prefix": prefix, "marker": marker}, timeout=30)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        ns = {"s": root.tag.split("}")[0].strip("{")}
        out += [p.find("s:Prefix", ns).text for p in root.findall("s:CommonPrefixes", ns)]
        if root.find("s:IsTruncated", ns).text != "true":
            return out
        marker = out[-1]


def months(years):
    end = dt.date.today().replace(day=1)
    m, res = end, []
    for _ in range(years * 12):
        m = (m - dt.timedelta(days=1)).replace(day=1)
        res.append(m.strftime("%Y-%m"))
    return sorted(res)


def fetch(url, dest):
    """Download + SHA256-check. Return 'ok', 'cached', 'missing' of 'badsum'."""
    if os.path.exists(dest):
        return "cached"
    r = SESSION.get(url, timeout=60)
    if r.status_code == 404:
        return "missing"
    r.raise_for_status()
    c = SESSION.get(url + ".CHECKSUM", timeout=30)
    if c.ok:
        expected = c.text.split()[0].strip().lower()
        if hashlib.sha256(r.content).hexdigest() != expected:
            return "badsum"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".part", "wb") as f:
        f.write(r.content)
    os.replace(dest + ".part", dest)
    return "ok"


def read_zip_csv(path, cols):
    with zipfile.ZipFile(path) as z:
        raw = z.read(z.namelist()[0])
    first = raw.split(b"\n", 1)[0]
    has_header = not first[:1].isdigit()
    df = pd.read_csv(io.BytesIO(raw), header=0 if has_header else None)
    if cols and not has_header:
        df.columns = cols[: df.shape[1]]
    return df


def to_utc(ms):
    ms = pd.to_numeric(ms)
    mx = ms.max()
    unit = "us" if mx > 1e14 else ("ms" if mx > 1e11 else "s")  # Binance gebruikt soms microseconden
    return pd.to_datetime(ms, unit=unit, utc=True)


def check_klines(sym, df):
    """Integriteitschecks. Drop alleen aantoonbaar foute rijen, vul nooit iets op."""
    issues = []
    n0 = len(df)
    df = df.sort_values("open_time")
    dup = df.duplicated("open_time").sum()
    if dup:
        df = df.drop_duplicates("open_time", keep="first")
        issues.append(f"{dup} dubbele bars verwijderd")
    bad = (df.high < df.low) | (df.close > df.high) | (df.close < df.low) | \
          (df.open > df.high) | (df.open < df.low) | (df[["open", "high", "low", "close"]] <= 0).any(axis=1)
    if bad.sum():
        df = df[~bad]
        issues.append(f"{int(bad.sum())} onmogelijke OHLC-bars verwijderd")
    ret = df.close.pct_change().abs()
    spikes = int((ret > 0.5).sum())
    if spikes:
        issues.append(f"{spikes} bars met >50% sprong (gemarkeerd, niet verwijderd)")
    zero = int((df.volume == 0).sum())
    if zero:
        issues.append(f"{zero} bars met nul volume (gemarkeerd)")
    gaps = df.open_time.diff().dt.total_seconds().div(3600).sub(1)
    gap_bars = int(gaps[gaps > 0].sum())
    if gap_bars:
        issues.append(f"{gap_bars} ontbrekende uren in {int((gaps > 0).sum())} gaten (NIET opgevuld)")
    df["flag_spike"] = ret > 0.5
    df["flag_zero_vol"] = df.volume == 0
    if issues:
        LOG.append(f"- **{sym}** ({n0} bars): " + "; ".join(issues))
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=4)
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--no-pack", action="store_true", help="geen upload-zips maken (GitHub Actions)")
    a = ap.parse_args()
    started = now_utc()
    mlist = months(a.years)
    print(f"Periode {mlist[0]} t/m {mlist[-1]} ({len(mlist)} maanden)")

    print("Symbolen ophalen (incl. delisted)...")
    syms = [p.rstrip("/").split("/")[-1] for p in s3_list("data/futures/um/monthly/klines/")]
    syms = [s for s in syms if s.endswith("USDT") and re.fullmatch(r"[A-Z0-9]+", s)]
    print(f"{len(syms)} USDT-perps gevonden")

    jobs = []
    for s in syms:
        for m in mlist:
            jobs.append((s, "k", f"{BASE}data/futures/um/monthly/klines/{s}/1h/{s}-1h-{m}.zip",
                         os.path.join(RAW, "klines", s, f"{s}-1h-{m}.zip")))
            jobs.append((s, "f", f"{BASE}data/futures/um/monthly/fundingRate/{s}/{s}-fundingRate-{m}.zip",
                         os.path.join(RAW, "funding", s, f"{s}-fundingRate-{m}.zip")))
    stats = {}
    print(f"{len(jobs)} bestanden controleren/downloaden (bestaande maanden van niet-bestaande coins geven 404, dat is normaal)...")
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(fetch, u, d): (s, k, u) for s, k, u, d in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            s, k, u = futs[f]
            try:
                res = f.result()
            except Exception as e:
                res = "error"
                LOG.append(f"- Downloadfout {u}: {e}")
            stats[res] = stats.get(res, 0) + 1
            if res == "badsum":
                LOG.append(f"- Checksum klopt niet, overgeslagen: {u}")
            if i % 2000 == 0:
                print(f"  {i}/{len(jobs)} {stats}")
    print("Download klaar:", stats)

    # Inlezen + universe bepalen
    print("Inlezen en controleren...")
    vol = {}
    frames = {}
    for s in syms:
        d = os.path.join(RAW, "klines", s)
        if not os.path.isdir(d):
            continue
        parts = [read_zip_csv(os.path.join(d, f), KCOLS) for f in sorted(os.listdir(d)) if f.endswith(".zip")]
        if not parts:
            continue
        df = pd.concat(parts, ignore_index=True)
        df = df[[c for c in KCOLS if c != "ignore" and c in df.columns]]
        df["open_time"] = to_utc(df["open_time"])
        for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume", "taker_buy_quote_volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.drop(columns=["close_time"])
        frames[s] = df
        vol[s] = df.groupby(df.open_time.dt.strftime("%Y-%m"))["quote_volume"].sum()

    # TradFi-perps (aandelen, ETF's, grondstoffen) uitsluiten: die handelen nauwelijks in het weekend.
    # Regel: gemiddeld weekendvolume < 25% van doordeweeks volume (alleen bars met volume). Plus vaste lijst.
    tradfi = set(MANUAL_EXCLUDE)
    for s, df in frames.items():
        act = df[df.quote_volume > 0]
        if len(act) < 500:
            continue
        wk = act.open_time.dt.weekday >= 5
        if wk.sum() and (~wk).sum() and act.quote_volume[wk].mean() < 0.25 * act.quote_volume[~wk].mean():
            tradfi.add(s)
    with open(os.path.join(ROOT, "data", "excluded_tradfi.txt"), "w") as f:
        f.write("\n".join(sorted(tradfi)) + "\n")
    print(f"{len(tradfi)} TradFi/niet-crypto perps uitgesloten")
    for s in tradfi:
        vol.pop(s, None)
    vt = pd.DataFrame(vol).fillna(0)
    uni = []
    for m, row in vt.iterrows():
        for rank, (s, v) in enumerate(row.sort_values(ascending=False).head(a.top).items(), 1):
            if v > 0:
                uni.append({"month": m, "rank": rank, "symbol": s, "quote_volume_usdt": round(v)})
    uni = pd.DataFrame(uni)
    # BTC en ETH altijd mee
    keep = sorted(set(uni.symbol) | {"BTCUSDT", "ETHUSDT"})
    os.makedirs(CLEAN, exist_ok=True)
    uni.to_csv(os.path.join(ROOT, "data", "universe.csv"), index=False)
    print(f"{len(keep)} symbolen kwamen ooit in de maandelijkse top-{a.top}")

    for s in keep:
        if s not in frames:
            continue
        df = check_klines(s, frames[s])
        fd = os.path.join(RAW, "funding", s)
        if os.path.isdir(fd):
            fr = pd.concat([read_zip_csv(os.path.join(fd, f), None) for f in sorted(os.listdir(fd)) if f.endswith(".zip")])
            tcol = [c for c in fr.columns if "time" in str(c).lower()][0]
            rcol = [c for c in fr.columns if "rate" in str(c).lower() and "interval" not in str(c).lower()][-1]
            fr = pd.DataFrame({"funding_time": to_utc(fr[tcol]), "funding_rate": pd.to_numeric(fr[rcol], errors="coerce")})
            fr = fr.drop_duplicates("funding_time").sort_values("funding_time")
            fr.to_parquet(os.path.join(CLEAN, f"{s}_funding.parquet"), index=False)
        for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume", "taker_buy_quote_volume"]:
            df[c] = df[c].astype("float32")
        df.to_parquet(os.path.join(CLEAN, f"{s}_1h.parquet"), index=False)

    # Logs
    with open(os.path.join(ROOT, "data", "integrity_log.md"), "w", encoding="utf-8") as f:
        f.write(f"# Integrity log\n\nRun: {started} -> {now_utc()}\nDownload: {stats}\n\n")
        f.write("\n".join(LOG) if LOG else "Geen problemen gevonden.")
    with open(os.path.join(ROOT, "data", "sources.md"), "a", encoding="utf-8") as f:
        f.write(f"\n- {now_utc()} | Binance USDT-M futures monthly klines 1h + fundingRate | "
                f"{BASE}data/futures/um/monthly/ | {mlist[0]}..{mlist[-1]} | {len(syms)} symbolen gescand, "
                f"{len(keep)} opgeslagen | SHA256 gecontroleerd\n")

    if a.no_pack:
        print("Klaar (zonder upload-pakket).")
        return
    # Upload-pakket in delen van max 25 MB
    files = [os.path.join(CLEAN, f) for f in sorted(os.listdir(CLEAN))] + \
            [os.path.join(ROOT, "data", x) for x in ("universe.csv", "integrity_log.md", "sources.md", "excluded_tradfi.txt")]
    part, size, z = 1, 0, None
    for p in files:
        fs = os.path.getsize(p)
        if z is None or size + fs > 25e6:
            if z:
                z.close()
            z = zipfile.ZipFile(os.path.join(ROOT, f"upload_pack_part{part:02d}.zip"), "w", zipfile.ZIP_STORED)
            part, size = part + 1, 0
        z.write(p, os.path.relpath(p, os.path.join(ROOT, "data")))
        size += fs
    z.close()
    print(f"\nKlaar. Upload de {part - 1} bestanden 'upload_pack_partNN.zip' uit {ROOT} in de chat.")


if __name__ == "__main__":
    sys.exit(main())
