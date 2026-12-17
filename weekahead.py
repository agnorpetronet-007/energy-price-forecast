"""Rough 7-day DAM outlook per 15-minute block (for planning, not bidding).

likely = 0.5 x median of the same weekday over the last 3 weeks + 0.5 x median of the last 7 days (same block)
low/high = 10th / 90th percentile of the last 21 days for that block.
Usage: python weekahead.py [backtest]
"""
import os, sys, json
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
d = pd.read_csv(os.path.join(HERE, "data", "iex_dam.csv"), parse_dates=["date"])
G = d.pivot_table(index="date", columns="block", values="mcp")


def outlook(G, origin, days=7):
    """origin = last date with known DAM prices."""
    hist = G.loc[:origin].tail(28)
    last7, last21 = hist.tail(7), hist.tail(21)
    rows = []
    for k in range(1, days + 1):
        D = origin + pd.Timedelta(days=k)
        same = hist[hist.index.dayofweek == D.dayofweek].tail(3)
        lik = 0.5 * same.median() + 0.5 * last7.median()
        lo, hi = last21.quantile(0.1), last21.quantile(0.9)
        for b in G.columns:
            rows.append(dict(date=D.strftime("%Y-%m-%d"), block=int(b), low=round(min(lo[b], lik[b])), likely=round(lik[b]), high=round(max(hi[b], lik[b]))))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "backtest":
        errs = {k: [] for k in range(1, 8)}; cov = []
        for o in pd.date_range("2026-06-01", G.index.max() - pd.Timedelta(days=7), freq="3D"):
            w = outlook(G, o)
            for k, (D, g) in enumerate(w.groupby("date"), 1):
                y = G.loc[pd.Timestamp(D)].values
                errs[k].append(np.mean(np.abs(y - g.likely.values))); cov.append(np.mean((y >= g.low.values) & (y <= g.high.values)))
        print({k: round(np.mean(v)) for k, v in errs.items()}, "inside", f"{np.mean(cov):.0%}")
    else:
        o = G.dropna().index.max()
        w = outlook(G, o)
        w["time"] = [f"{(b-1)//4:02d}:{(b-1)%4*15:02d}" for b in w.block]
        meta = [{"label": "weekahead.py", "value": open(os.path.abspath(__file__)).read(), "type": "code", "lang": "python"}]
        json.dump({"rows": w.to_dict("records"), "meta": meta}, open(os.path.join(HERE, "dashboard", "weekahead.json"), "w"))
        print("week-ahead from", o.date(), "days", w.date.unique())
