"""Write report/README section: latest forecast tables + chart, and live track record of past forecasts."""
import os, sys, glob, datetime as dt
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
FC, REP, DATA = (os.path.join(HERE, d) for d in ("forecasts", "report", "data"))
os.makedirs(REP, exist_ok=True)
day = sys.argv[1]
f = pd.read_csv(os.path.join(FC, f"forecast_{day}.csv"))
fmt = lambda v: "" if pd.isna(v) else f"{v:,.0f}"

# Chart
fig, ax = plt.subplots(figsize=(11, 4.2))
x = f.block
ax.fill_between(x, f.dam_low, f.dam_high, alpha=.2, color="#2f6fd0", label="DAM range")
ax.plot(x, f.dam_likely, color="#2f6fd0", lw=2, label="DAM likely")
if "rtm_likely" in f:
    ax.fill_between(x, f.rtm_low, f.rtm_high, alpha=.15, color="#d0702f", label="RTM range")
    ax.plot(x, f.rtm_likely, color="#d0702f", lw=2, label="RTM likely")
if "dam_actual" in f:
    ax.plot(x, f.dam_actual, color="black", lw=1.2, ls="--", label="DAM cleared")
ax.set_xticks(range(1, 97, 8)); ax.set_xticklabels(f.time.str[:5][::8])
ax.set_ylabel("Rs/MWh"); ax.set_title(f"IEX price forecast for {day}"); ax.grid(alpha=.3); ax.legend(ncol=5, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1), frameon=False)
fig.tight_layout(); fig.savefig(os.path.join(REP, "latest.png"), dpi=110); plt.close(fig)

# Hourly table
f["hour"] = (f.block - 1) // 4
cols = [c for c in ["dam_low", "dam_likely", "dam_high", "dam_actual", "rtm_low", "rtm_likely", "rtm_high"] if c in f]
h = f.groupby("hour")[cols].mean()
names = {"dam_low": "DAM low", "dam_likely": "DAM likely", "dam_high": "DAM high", "dam_actual": "DAM cleared",
         "rtm_low": "RTM low", "rtm_likely": "RTM likely", "rtm_high": "RTM high"}
lines = ["| Hour | " + " | ".join(names[c] for c in cols) + " |", "|---|" + "---|" * len(cols)]
for hr, r in h.iterrows():
    lines.append(f"| {hr:02d}:00 | " + " | ".join(fmt(r[c]) for c in cols) + " |")
avg = " · ".join(f"{names[c]} avg **{fmt(f[c].mean())}**" for c in cols if "likely" in c or "actual" in c)

# Live track record: score past saved forecasts against actual prices
dam = pd.read_csv(os.path.join(DATA, "iex_dam.csv"), parse_dates=["date"])
rtm = pd.read_csv(os.path.join(DATA, "iex_rtm.csv"), parse_dates=["date"])
rec = []
for p in sorted(glob.glob(os.path.join(FC, "forecast_*.csv"))):
    d = pd.Timestamp(os.path.basename(p)[9:19]); g = pd.read_csv(p)
    for m, act in (("dam", dam), ("rtm", rtm)):
        if f"{m}_likely" not in g: continue
        a = act[act.date == d].set_index("block").mcp
        if len(a) < 96: continue
        y = a.reindex(g.block).values
        rec.append(dict(date=d.date(), market=m.upper(), mae=np.mean(np.abs(y - g[f"{m}_likely"])),
                        inside=np.mean((y >= g[f"{m}_low"]) & (y <= g[f"{m}_high"])),
                        actual_avg=y.mean(), forecast_avg=g[f"{m}_likely"].mean()))
track = ["No completed days yet: scores appear once actual prices are out for a forecast day."]
if rec:
    t = pd.DataFrame(rec).sort_values("date"); t.to_csv(os.path.join(REP, "track_record.csv"), index=False)
    last = t[t.date >= (pd.Timestamp(day) - pd.Timedelta(days=30)).date()]
    s = last.groupby("market").agg(days=("date", "count"), mae=("mae", "mean"), inside=("inside", "mean"))
    track = ["| Market | Days | Avg error per block (Rs/MWh) | Actual inside range |", "|---|---|---|---|"] + \
            [f"| {m} | {r.days} | {r.mae:,.0f} | {r.inside:.0%} |" for m, r in s.iterrows()]
    track += ["", "| Date | Market | Forecast avg | Actual avg | Avg error |", "|---|---|---|---|---|"] + \
             [f"| {r.date} | {r.market} | {r.forecast_avg:,.0f} | {r.actual_avg:,.0f} | {r.mae:,.0f} |" for r in t.tail(14).itertuples()]

now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %Y %H:%M IST")
md = f"""# IEX price forecast for {pd.Timestamp(day):%a %d %b %Y}

_Updated {now}. Prices in Rs/MWh. Ranges: about 8 in 10 days fall between low and high._

{avg}

![forecast](latest.png)

Full 96-block forecast: [forecasts/forecast_{day}.csv](../forecasts/forecast_{day}.csv)

## Hourly averages
{chr(10).join(lines)}

## Live track record (last 30 days)
{chr(10).join(track)}
"""
open(os.path.join(REP, "README.md"), "w").write(md)
print(md[:600])
