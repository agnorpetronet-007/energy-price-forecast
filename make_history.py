"""Build forecast-vs-IEX history: block level (site/history_15min.csv, Excel) and daily (dashboard/history.json).

Rows from data/history_backtest.csv are back-test forecasts (model trained before 1 Jun 2026, never saw those days).
Rows from forecasts/forecast_<date>.csv are live forecasts saved by the daily runs; they replace back-test rows.
"""
import os, glob, json
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(HERE, *a)
COLS = ["dam_low", "dam_likely", "dam_high", "rtm_low", "rtm_likely", "rtm_high"]


def build():
    h = pd.read_csv(P("data", "history_backtest.csv"), parse_dates=["date"])
    live = []
    for f in sorted(glob.glob(P("forecasts", "forecast_*.csv"))):
        g = pd.read_csv(f); g["date"] = pd.Timestamp(os.path.basename(f)[9:19]); g["source"] = "live"
        live.append(g[["date", "block", "source"] + [c for c in COLS if c in g]])
    if live:
        lv = pd.concat(live)
        h = pd.concat([h[~h.date.isin(lv.date.unique())], lv])
    for m in ("dam", "rtm"):
        a = pd.read_csv(P("data", f"iex_{m}.csv"), parse_dates=["date"])[["date", "block", "mcp"]]
        h = h.merge(a.rename(columns={"mcp": f"iex_{m}"}), on=["date", "block"], how="left")
    h = h.sort_values(["date", "block"])
    h.insert(2, "time", [f"{(b-1)//4:02d}:{(b-1)%4*15:02d}" for b in h.block])
    for m in ("dam", "rtm"):
        h[f"{m}_error"] = h[f"{m}_likely"] - h[f"iex_{m}"]
    return h


def daily(h):
    rows = []
    for (d, src), g in h.groupby(["date", "source"]):
        r = {"date": d.strftime("%Y-%m-%d"), "source": src}
        for m in ("dam", "rtm"):
            ok = g[g[f"{m}_likely"].notna() & g[f"iex_{m}"].notna()]
            r[f"{m}_forecast"] = round(g[f"{m}_likely"].mean()) if g[f"{m}_likely"].notna().any() else None
            r[f"iex_{m}"] = round(g[f"iex_{m}"].mean()) if g[f"iex_{m}"].notna().any() else None
            r[f"{m}_mae"] = round((ok[f"{m}_likely"] - ok[f"iex_{m}"]).abs().mean()) if len(ok) else None
            r[f"{m}_blocks"] = int(len(ok))
        rows.append(r)
    return pd.DataFrame(rows).sort_values("date", ascending=False)


if __name__ == "__main__":
    h = build()
    os.makedirs(P("site"), exist_ok=True)
    h.assign(date=h.date.dt.strftime("%Y-%m-%d")).round(0).to_csv(P("site", "history_15min.csv"), index=False)
    d = daily(h)
    clean = lambda v: None if isinstance(v, float) and not np.isfinite(v) else v
    meta = [{"label": "make_history.py", "value": open(os.path.abspath(__file__)).read(), "type": "code", "lang": "python"},
            {"label": "Input", "value": "data/history_backtest.csv (back-test), forecasts/forecast_*.csv (live), data/iex_*.csv (IEX cleared prices)"}]
    os.makedirs(P("dashboard"), exist_ok=True)
    json.dump({"rows": [{k: clean(v) for k, v in r.items()} for r in d.to_dict("records")], "meta": meta},
              open(P("dashboard", "history.json"), "w"))
    print("history", len(h), "blocks,", len(d), "days")
