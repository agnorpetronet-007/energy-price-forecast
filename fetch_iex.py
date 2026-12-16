"""Download IEX DAM and RTM 15-minute market snapshot data (MCP, MCV, bids) into CSVs.

Usage: python fetch_iex.py [start YYYY-MM-DD] [end YYYY-MM-DD]
Re-running only fetches missing days (appends to data/iex_dam.csv and data/iex_rtm.csv).
"""
import sys, os, time, datetime as dt
import requests, pandas as pd

BASE = "https://www.iexindia.com/api/v1"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
HDR = {"User-Agent": "Mozilla/5.0"}


def fetch(market, start, end):
    r = requests.get(f"{BASE}/{market}/market-snapshot", headers=HDR, timeout=120, params={
        "interval": "ONE_FOURTH_HOUR",
        "fromDate": start.strftime("%d-%m-%Y"), "toDate": end.strftime("%d-%m-%Y")})
    r.raise_for_status()
    rows = r.json().get("data") or []
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y")
    start_t = df["period"].str.replace(" ", "").str.split("-").str[0]
    hh = start_t.str.split(":").str[0].astype(int)
    mm = start_t.str.split(":").str[1].astype(int)
    df["block"] = hh * 4 + mm // 15 + 1          # 1..96
    df["ts"] = df["date"] + pd.to_timedelta(hh * 60 + mm, unit="min")
    for c in ["purchase_bid", "sell_bid", "mcv", "final_scheduled_volume", "mcp"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df[["ts", "date", "block", "purchase_bid", "sell_bid", "mcv", "final_scheduled_volume", "mcp"]]


def update(market, start, end):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, f"iex_{market}.csv")
    old = pd.read_csv(path, parse_dates=["ts", "date"]) if os.path.exists(path) else pd.DataFrame()
    if len(old):
        start = max(start, old["date"].max().date() - dt.timedelta(days=2))  # refresh last days
    parts = [old]
    cur = start
    while cur <= end:
        chunk_end = min(cur + dt.timedelta(days=59), end)
        for attempt in range(3):
            try:
                parts.append(fetch(market, cur, chunk_end)); break
            except Exception as e:
                print(market, cur, "retry", e); time.sleep(5)
        print(market, cur, "->", chunk_end, flush=True)
        cur = chunk_end + dt.timedelta(days=1)
    df = pd.concat(parts).drop_duplicates("ts", keep="last").sort_values("ts")
    df.to_csv(path, index=False)
    print(market, len(df), "rows", df["ts"].min(), "->", df["ts"].max())


if __name__ == "__main__":
    start = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date(2023, 1, 1)
    end = dt.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else dt.date.today() + dt.timedelta(days=1)
    for m in ["dam", "rtm"]:
        update(m, start, end)
