"""Export JSON files ({rows, meta}) for the Claude dashboard from the latest forecast run."""
import os, sys, json, glob
import numpy as np, pandas as pd
import confidence

HERE = os.path.dirname(os.path.abspath(__file__))
FC, REP, DATA, DST = (os.path.join(HERE, d) for d in ("forecasts", "report", "data", "dashboard"))
os.makedirs(DST, exist_ok=True)
CODE = open(os.path.abspath(__file__)).read()
day = sys.argv[1]
NAMES = {"block": "15-min block (1-96)", "hour": "Hour of day", "dow": "Day of week", "month": "Month", "doy": "Day of year",
         "holiday": "National holiday", "dam_l0": "DAM price, same day (known)", "dam_l1": "DAM price, 1 day before",
         "dam_l2": "DAM price, 2 days before", "dam_l7": "DAM price, 7 days before", "rtm_l2": "RTM price, 2 days before",
         "rtm_l7": "RTM price, 7 days before", "dam_mean7_blk": "DAM 7-day average for the block",
         "dam_max7_blk": "DAM 7-day max for the block", "dam_day_l1": "DAM daily average, 1 day before",
         "dam_day_l0": "DAM daily average, same day", "dam_capshare7": "Share of last 7 days at price cap",
         "rtm_day_l2": "RTM daily average, 2 days before", "rtm_minus_dam_l2": "RTM minus DAM gap, 2 days before",
         "dam_buy_l1": "DAM buy bids, 1 day before", "dam_sell_l1": "DAM sell bids, 1 day before",
         "dam_tight_l1": "DAM buy/sell ratio, 1 day before", "dam_buy_l7": "DAM buy bids, 7 days before",
         "rtm_tight_l2": "RTM buy/sell ratio, 2 days before",
         "wx_temp_demand_d1": "Temperature change vs yesterday", "wx_heat_index_d1": "Cooling-demand change vs yesterday",
         "wx_solar_rad_d1": "Solar radiation change vs yesterday", "wx_cloud_d1": "Cloud cover change vs yesterday",
         "wx_wind_100m_d1": "Wind speed change vs yesterday", "wx_temp_demand_daychg": "Daily temperature change",
         "wx_heat_index_daychg": "Daily cooling-demand change", "wx_solar_rad_daychg": "Daily solar change",
         "wx_cloud_daychg": "Daily cloud change", "wx_wind_100m_daychg": "Daily wind change"}

def clean(v):
    if isinstance(v, (np.floating, float)): return None if not np.isfinite(v) else float(v)
    if isinstance(v, np.integer): return int(v)
    return v

def dump(name, df, src):
    rows = [{k: clean(v) for k, v in r.items()} for r in df.to_dict("records")]
    meta = [{"label": "export_dashboard.py", "value": CODE, "type": "code", "lang": "python"},
            {"label": "Input", "value": src}, {"label": "Forecast day", "value": day}]
    json.dump({"rows": rows, "meta": meta}, open(os.path.join(DST, f"{name}.json"), "w"))

f = pd.read_csv(os.path.join(FC, f"forecast_{day}.csv"))
f.insert(0, "day", day)
# RTM vs DAM behaviour per block over the last 30 days, for the bidding tool (used when no RTM forecast yet)
_d = pd.read_csv(os.path.join(DATA, "iex_dam.csv"), parse_dates=["date"])[["date", "block", "mcp"]]
_r = pd.read_csv(os.path.join(DATA, "iex_rtm.csv"), parse_dates=["date"])[["date", "block", "mcp"]]
_s = _d.merge(_r, on=["date", "block"], suffixes=("_dam", "_rtm"))
_s = _s[_s.date >= _s.date.max() - pd.Timedelta(days=29)]
_s["gap"] = _s.mcp_rtm - _s.mcp_dam
_g = _s.groupby("block").agg(rtm_gap_med=("gap", "median"), rtm_gap_p10=("gap", lambda x: x.quantile(.1)),
                             rtm_gap_p90=("gap", lambda x: x.quantile(.9)), rtm_above_pct=("gap", lambda x: 100 * (x > 0).mean()))
f = f.merge(_g.round(0).reset_index(), on="block", how="left")
dump("latest", f, f"forecasts/forecast_{day}.csv")

def summ(m):
    s = f[f"{m}_likely"]; i, j = s.idxmax(), s.idxmin()
    r = dict(market=m.upper(), day=day, avg_likely=round(s.mean()), avg_low=round(f[f"{m}_low"].mean()),
             avg_high=round(f[f"{m}_high"].mean()), peak_time=f.time[i], peak_price=round(s[i]),
             low_time=f.time[j], low_price=round(s[j]),
             cap_blocks=int((s >= 9990).sum()))
    r["dam_cleared_avg"] = round(f.dam_actual.mean()) if "dam_actual" in f and f.dam_actual.notna().all() else None
    return r
CONF = confidence.assess(f, day, confidence.dam_daily(_d))
dump("summary", pd.DataFrame([{**summ(m), **CONF} for m in ("dam", "rtm") if f"{m}_likely" in f]), f"forecasts/forecast_{day}.csv")

tp = os.path.join(REP, "track_record.csv")
t = pd.read_csv(tp) if os.path.exists(tp) else pd.DataFrame(columns=["date", "market", "mae", "inside", "actual_avg", "forecast_avg"])
t = t.assign(mae=t.mae.round(0), inside_pct=(100 * t.inside).round(0), actual_avg=t.actual_avg.round(0),
             forecast_avg=t.forecast_avg.round(0)).drop(columns="inside")
dump("track", t, "report/track_record.csv (saved forecasts scored against cleared prices)")

imp = []
for m in ("dam", "rtm"):
    p = os.path.join(FC, f"importance_{m}.csv")
    if os.path.exists(p):
        d = pd.read_csv(p).head(8); d["market"] = m.upper(); d["label"] = d.feature.map(NAMES).fillna(d.feature); imp.append(d)
dump("importance", pd.concat(imp) if imp else pd.DataFrame(columns=["market", "feature", "label", "share_pct"]),
     "forecasts/importance_*.csv (LightGBM gain of the 'likely' model)")

rows = []
for m in ("dam", "rtm"):
    d = pd.read_csv(os.path.join(DATA, f"iex_{m}.csv"), parse_dates=["date"])
    d = d[d.date >= d.date.max() - pd.Timedelta(days=59)]
    g = d.groupby("date").mcp.agg(["mean", "max", "min"]).round(0).reset_index()
    g["market"] = m.upper(); g["date"] = g.date.dt.strftime("%Y-%m-%d"); rows.append(g)
dump("recent", pd.concat(rows).rename(columns={"mean": "avg", "max": "max", "min": "min"}), "data/iex_dam.csv, data/iex_rtm.csv (last 60 days)")
print("exported", day, os.listdir(DST))
