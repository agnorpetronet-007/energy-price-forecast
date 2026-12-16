"""Download weather FORECASTS (not actuals) for India's main demand, solar and wind regions from Open-Meteo.

Past days come from the historical-forecast archive (what the forecast said at the time), so the back-test is fair.
Recent and coming days come from the live forecast API. Writes data/weather.csv: date, block (1-96) and
  temp_demand   mean 2 m temperature over 9 big demand cities (C)
  heat_index    mean of max(temp-24, 0) over those cities: cooling demand proxy
  solar_rad     mean shortwave radiation over solar regions (W/m2)
  cloud         mean cloud cover over solar regions (%)
  wind_100m     mean 100 m wind speed over wind regions (km/h)
Usage: python fetch_weather.py [start YYYY-MM-DD]
"""
import os, sys, time, datetime as dt
import numpy as np, pandas as pd, requests

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "data", "weather.csv")
DEMAND = {"Delhi": (28.61, 77.21), "Mumbai": (19.08, 72.88), "Chennai": (13.08, 80.27), "Kolkata": (22.57, 88.36),
          "Lucknow": (26.85, 80.95), "Ahmedabad": (23.02, 72.57), "Hyderabad": (17.39, 78.49),
          "Bengaluru": (12.97, 77.59), "Jaipur": (26.91, 75.79)}
SOLAR = {"Bhadla": (27.54, 71.91), "Charanka": (23.9, 71.2), "Pavagada": (14.1, 77.28), "Kurnool": (15.68, 78.1)}
WIND = {"Kutch": (23.25, 69.67), "Tirunelveli": (8.71, 77.76), "Jaisalmer": (26.91, 70.92), "Chitradurga": (14.23, 76.4)}
VARS = "temperature_2m,shortwave_radiation,cloud_cover,wind_speed_100m"
HIST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
LIVE = "https://api.open-meteo.com/v1/forecast"


def get(url, pts, **params):
    lat = ",".join(str(p[0]) for p in pts.values()); lon = ",".join(str(p[1]) for p in pts.values())
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=120, params={"latitude": lat, "longitude": lon, "hourly": VARS,
                                                       "timezone": "Asia/Kolkata", **params})
            r.raise_for_status(); break
        except Exception as e:
            print("retry", e, flush=True); time.sleep(10 * (attempt + 1))
    else:
        raise RuntimeError("weather download failed")
    js = r.json(); js = js if isinstance(js, list) else [js]
    frames = []
    for name, j in zip(pts, js):
        h = pd.DataFrame(j["hourly"]); h["site"] = name; frames.append(h)
    d = pd.concat(frames); d["time"] = pd.to_datetime(d["time"])
    return d


def summarise(dem, sol, wnd):
    a = dem.groupby("time").agg(temp_demand=("temperature_2m", "mean"))
    a["heat_index"] = dem.assign(h=(dem.temperature_2m - 24).clip(lower=0)).groupby("time").h.mean()
    a["solar_rad"] = sol.groupby("time").shortwave_radiation.mean()
    a["cloud"] = sol.groupby("time").cloud_cover.mean()
    a["wind_100m"] = wnd.groupby("time").wind_speed_100m.mean()
    a = a.reset_index()
    a["date"] = a.time.dt.normalize(); h = a.time.dt.hour
    out = a.loc[a.index.repeat(4)].copy()
    out["block"] = (h.loc[out.index] * 4).values + np.tile(np.arange(1, 5), len(a))
    return out.drop(columns="time")


def window(url, start, end):
    p = dict(start_date=start.isoformat(), end_date=end.isoformat())
    return summarise(get(url, DEMAND, **p), get(url, SOLAR, **p), get(url, WIND, **p))


if __name__ == "__main__":
    today = dt.date.today()
    old = pd.read_csv(PATH, parse_dates=["date"]) if os.path.exists(PATH) else pd.DataFrame()
    start = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date(2023, 1, 1)
    if len(old):
        start = max(start, old.date.max().date() - dt.timedelta(days=5))
    parts = [old]
    cur = start
    hist_end = today - dt.timedelta(days=2)
    while cur <= hist_end:  # archived forecasts, in quarterly chunks (large replies get cut off)
        e = min(cur + dt.timedelta(days=89), hist_end)
        parts.append(window(HIST, cur, e)); print("weather", cur, "->", e, flush=True)
        cur = e + dt.timedelta(days=1)
    try:  # last couple of days + next 2 days from the live forecast
        parts.append(window(LIVE, max(cur, today - dt.timedelta(days=1)), today + dt.timedelta(days=2)))
        print("weather live forecast ok")
    except Exception as e:
        print("live forecast unavailable:", e)
    w = pd.concat(parts).drop_duplicates(["date", "block"], keep="last").sort_values(["date", "block"])
    w.round({c: 2 for c in w.columns if c not in ("date", "block")}).to_csv(PATH, index=False)
    print("weather rows", len(w), w.date.min(), "->", w.date.max())
