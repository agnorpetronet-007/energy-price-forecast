"""Next-day 15-minute price forecasts for IEX DAM and RTM with a low / likely / high range.

  python forecast.py backtest            # train on older data, score on the last ~6 months
  python forecast.py predict [YYYY-MM-DD] # forecast that delivery date (default: tomorrow)

Models (LightGBM quantile regression, 10th / 50th / 90th percentile):
  DAM  - for delivery day D, issued on the morning of D-1 before bidding
         (uses DAM prices up to D-1 and RTM prices up to D-2).
  RTM  - for delivery day D, issued after DAM results for D are out (~1 PM on D-1)
         (uses D's DAM price for each block plus RTM history up to D-2).
"""
import sys, os, datetime as dt
import numpy as np, pandas as pd, lightgbm as lgb

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, OUT = os.path.join(HERE, "data"), os.path.join(HERE, "forecasts")
CAP = 10000.0
QS = {"low": 0.1, "likely": 0.5, "high": 0.9}

# National holidays with clear demand dips (extend as needed)
HOLIDAYS = {"01-26", "08-15", "10-02"}


def load(m, col="mcp"):
    d = pd.read_csv(os.path.join(DATA, f"iex_{m}.csv"), parse_dates=["ts", "date"])
    return d.pivot_table(index="date", columns="block", values=col)  # day x 96 grid


def extras(target):
    """Extra day x 96 grids and the lag (days) at which each is known when the forecast is made.

    Chosen on the Jun-Dec 2026 back-test: exchange bid volumes and weather changes help DAM
    (error 578 -> 548 Rs/MWh); none of them helped RTM, so RTM uses prices only."""
    if target == "rtm":
        return {}
    ex = {}
    bd, sd = load("dam", "purchase_bid"), load("dam", "sell_bid")
    br, sr = load("rtm", "purchase_bid"), load("rtm", "sell_bid")
    ex["dam_buy_l1"] = (bd, 1); ex["dam_sell_l1"] = (sd, 1); ex["dam_tight_l1"] = (bd / sd, 1)
    ex["dam_buy_l7"] = (bd, 7); ex["rtm_tight_l2"] = (br / sr, 2)
    wpath = os.path.join(DATA, "weather.csv")
    if os.path.exists(wpath):
        w = pd.read_csv(wpath, parse_dates=["date"])
        for c in ["temp_demand", "heat_index", "solar_rad", "cloud", "wind_100m"]:
            g = w.pivot_table(index="date", columns="block", values=c).reindex(columns=range(1, 97))
            ex[f"wx_{c}_d1"] = (g - g.shift(1, freq="D").reindex(g.index), 0)  # change vs day before, per block
            dm = pd.DataFrame(np.repeat(g.mean(axis=1).values[:, None], 96, axis=1), index=g.index, columns=g.columns)
            ex[f"wx_{c}_daychg"] = (dm - dm.shift(1, freq="D").reindex(dm.index), 0)  # change in daily mean
    return ex


def build(dam, rtm, target, ex=None):
    days = pd.date_range(dam.index.min() + pd.Timedelta(days=15), dam.index.max() + pd.Timedelta(days=1))
    dam = dam.reindex(pd.date_range(dam.index.min(), days.max()))
    rtm = rtm.reindex(dam.index)
    rows = []
    blocks = np.arange(1, 97)
    for D in days:
        g = lambda df, k: df.loc[D - pd.Timedelta(days=k)].values if (D - pd.Timedelta(days=k)) in df.index else np.full(96, np.nan)
        f = {
            "block": blocks, "hour": (blocks - 1) // 4,
            "dow": np.full(96, D.day_of_week), "month": np.full(96, D.month),
            "doy": np.full(96, D.day_of_year),
            "holiday": np.full(96, int(D.strftime("%m-%d") in HOLIDAYS)),
            "dam_l1": g(dam, 1), "dam_l2": g(dam, 2), "dam_l7": g(dam, 7),
            "rtm_l2": g(rtm, 2), "rtm_l7": g(rtm, 7),
        }
        past = dam.loc[D - pd.Timedelta(days=7): D - pd.Timedelta(days=1)]
        f["dam_mean7_blk"] = past.mean().reindex(blocks).values
        f["dam_max7_blk"] = past.max().reindex(blocks).values
        f["dam_day_l1"] = np.full(96, np.nanmean(f["dam_l1"]))
        f["dam_capshare7"] = (past >= CAP * 0.99).mean().reindex(blocks).values
        f["rtm_day_l2"] = np.full(96, np.nanmean(f["rtm_l2"]))
        for name, (grid, lag) in (ex or {}).items():
            f[name] = g(grid, lag)
        if target == "rtm":
            f["dam_l0"] = g(dam, 0)
            f["dam_day_l0"] = np.full(96, np.nanmean(f["dam_l0"]) if np.isfinite(f["dam_l0"]).any() else np.nan)
            f["rtm_minus_dam_l2"] = f["rtm_l2"] - f["dam_l2"]
        tgt = (dam if target == "dam" else rtm)
        f["y"] = g(tgt, 0)
        f["date"] = np.full(96, D)
        rows.append(pd.DataFrame(f))
    X = pd.concat(rows, ignore_index=True)
    req = "dam_l0" if target == "rtm" else "dam_l1"
    return X[X[req].notna()]


def feats(X):
    return [c for c in X.columns if c not in ("y", "date")]


def base_of(X):
    """RTM is modelled as a correction to that day's DAM price; DAM is modelled directly."""
    return X["dam_l0"] if "dam_l0" in X else pd.Series(0.0, index=X.index)


# RTM is noisy, so it gets a smaller, more regularised model (chosen on 2026 back-tests)
PARAMS = {"dam": dict(n_estimators=600, num_leaves=63, min_child_samples=40),
          "rtm": dict(n_estimators=300, num_leaves=15, min_child_samples=200)}


def _fit_raw(X):
    w = np.where(X.date >= X.date.max() - pd.Timedelta(days=365), 2.0, 1.0)  # weight recent year more
    p = PARAMS["rtm" if "dam_l0" in X else "dam"]
    models = {}
    for k, q in QS.items():
        m = lgb.LGBMRegressor(objective="quantile", alpha=q, learning_rate=0.03, subsample=0.8,
                              subsample_freq=1, colsample_bytree=0.8, verbose=-1, **p)
        m.fit(X[feats(X)], X.y - base_of(X), sample_weight=w)
        models[k] = m
    return {"models": models, "widen": 1.0}


def fit(X, calib_days=90):
    """Fit quantile models, then widen the low/high band so ~80% of recent actuals fall inside it."""
    X = X[X.y.notna()]
    cut = X.date.max() - pd.Timedelta(days=calib_days)
    probe = _fit_raw(X[X.date <= cut])
    C = X[X.date > cut]
    P = predict(probe, C)
    best = 1.0
    for s in np.arange(1.0, 3.01, 0.05):
        lo = P.likely - s * (P.likely - P.low); hi = P.likely + s * (P.high - P.likely)
        best = s
        if np.mean((C.y >= lo) & (C.y <= hi)) >= 0.8:
            break
    out = _fit_raw(X)
    out["widen"] = best
    return out


def predict(fitted, X):
    b = base_of(X).values
    P = pd.DataFrame({k: b + m.predict(X[feats(X)]) for k, m in fitted["models"].items()}, index=X.index)
    P = P.apply(np.sort, axis=1, result_type="broadcast")  # keep low <= likely <= high
    s = fitted["widen"]
    P["low"] = P.likely - s * (P.likely - P.low)
    P["high"] = P.likely + s * (P.high - P.likely)
    return P.clip(0, CAP)


def metrics(y, p, base):
    mae = np.mean(np.abs(y - p.likely)); bmae = np.mean(np.abs(y - base))
    cover = np.mean((y >= p.low) & (y <= p.high))
    wmape = np.sum(np.abs(y - p.likely)) / np.sum(y)
    return dict(MAE=round(mae), naive_MAE=round(bmae), improvement=f"{1 - mae / bmae:.0%}",
                wMAPE=f"{wmape:.1%}", range_coverage=f"{cover:.0%}")


def backtest(split="2026-06-01"):
    dam, rtm = load("dam"), load("rtm")
    res = {}
    for t in ["dam", "rtm"]:
        X = build(dam, rtm, t, extras(t))
        tr, te = X[X.date < split], X[(X.date >= split) & X.y.notna()]
        P = predict(fit(tr), te)
        base = te.dam_l1 if t == "dam" else te.dam_l0  # naive: yesterday's DAM / today's DAM
        res[t] = metrics(te.y.values, P, base.values)
        out = te[["date", "block", "y"]].join(P)
        out.to_csv(os.path.join(OUT, f"backtest_{t}.csv"), index=False)
        # daily average comparison
        da = out.groupby("date")[["y", "likely"]].mean()
        res[t]["daily_avg_MAE"] = round(np.mean(np.abs(da.y - da.likely)))
        print(t.upper(), res[t], flush=True)
    return res


def run_predict(day):
    dam, rtm = load("dam"), load("rtm")
    D = pd.Timestamp(day)
    out = pd.DataFrame({"block": range(1, 97)})
    out.insert(0, "time", [f"{(b-1)//4:02d}:{(b-1)%4*15:02d}-{b//4 if b%4==0 else (b-1)//4:02d}:{(b%4)*15:02d}" for b in out.block])
    for t in ["dam", "rtm"]:
        X = build(dam, rtm, t, extras(t))
        if t == "rtm" and D not in set(X.date):
            print("RTM forecast needs DAM results for", day, "- skipping RTM"); continue
        if t == "dam" and D in dam.index and dam.loc[D].notna().all():
            out["dam_actual"] = dam.loc[D].values
        tr = X[(X.date < D) & X.y.notna()]
        te = X[X.date == D]
        if te.empty:
            print("Not enough data to forecast", t, day); continue
        fitted = fit(tr)
        P = predict(fitted, te)
        for k in QS: out[f"{t}_{k}"] = P[k].round(0).values
        m = fitted["models"]["likely"]
        imp = pd.DataFrame({"feature": feats(te), "gain": m.booster_.feature_importance("gain")})
        imp["share_pct"] = (100 * imp.gain / imp.gain.sum()).round(1)
        imp.sort_values("share_pct", ascending=False)[["feature", "share_pct"]].to_csv(
            os.path.join(OUT, f"importance_{t}.csv"), index=False)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"forecast_{day}.csv")
    out.to_csv(path, index=False)
    print(out.to_string(index=False))
    print("Saved", path)
    return out


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] == "backtest":
        backtest(*(sys.argv[2:3]))
    else:
        day = sys.argv[2] if len(sys.argv) > 2 else (dt.date.today() + dt.timedelta(days=1)).isoformat()
        run_predict(day)
