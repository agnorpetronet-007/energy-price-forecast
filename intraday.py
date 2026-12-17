"""Intraday RTM update for today: shift the remaining blocks by the recent forecast error.

RTM forecast for today (made yesterday at ~1:30 PM) + 0.4 x (average error of the last 8 cleared RTM blocks),
fading with horizon (time constant 4 hours). Back-test Jun-Dec 2026: cuts the error over the next 4 hours by
about 4-5% (Rs 1036 -> 986 Jun-Sep, Rs 957 -> 920 Oct-Dec).
Writes forecasts/intraday_<date>.csv and dashboard/intraday.json.
"""
import os, json, datetime as dt
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
A, TAU, CAP = 0.4, 16, 10000.0
today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
fp = os.path.join(HERE, "forecasts", f"forecast_{today}.csv")
out_json = os.path.join(HERE, "dashboard", "intraday.json")
if not os.path.exists(fp) or "rtm_likely" not in pd.read_csv(fp, nrows=1):
    print("No RTM forecast saved for", today); raise SystemExit(0)
f = pd.read_csv(fp)
r = pd.read_csv(os.path.join(HERE, "data", "iex_rtm.csv"), parse_dates=["date"])
r = r[r.date == pd.Timestamp(today)].set_index("block").mcp
f["rtm_actual"] = f.block.map(r)
known = f[f.rtm_actual.notna()]
last = int(known.block.max()) if len(known) else 0
obs = (known.tail(8).rtm_actual - known.tail(8).rtm_likely).mean() if len(known) else 0.0
h = (f.block - last - 1).clip(lower=0)
shift = np.where(f.block > last, A * obs * np.exp(-h / TAU), 0.0)
for k in ("low", "likely", "high"):
    f[f"rtm_now_{k}"] = (f[f"rtm_{k}"] + shift).clip(0, CAP).round(0)
f.loc[f.block <= last, ["rtm_now_low", "rtm_now_likely", "rtm_now_high"]] = np.nan
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%H:%M IST")
f["day"] = str(today); f["updated"] = now; f["last_cleared_block"] = last; f["recent_error"] = round(float(obs or 0))
cols = ["day", "updated", "block", "time", "dam_actual", "rtm_low", "rtm_likely", "rtm_high", "rtm_actual",
        "rtm_now_low", "rtm_now_likely", "rtm_now_high", "last_cleared_block", "recent_error"]
f = f[[c for c in cols if c in f]]
f.to_csv(os.path.join(HERE, "forecasts", f"intraday_{today}.csv"), index=False)
clean = lambda v: None if isinstance(v, float) and not np.isfinite(v) else v
meta = [{"label": "intraday.py", "value": open(os.path.abspath(__file__)).read(), "type": "code", "lang": "python"}]
json.dump({"rows": [{k: clean(v) for k, v in x.items()} for x in f.to_dict("records")], "meta": meta}, open(out_json, "w"))
print(f"intraday {today} {now}: {last} blocks cleared, recent RTM error {obs:+.0f}")
