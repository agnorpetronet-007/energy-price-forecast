"""Daily forecast confidence: High / Normal / Low.

Based on two things known when the forecast is made:
  width   = average DAM forecast range (high - low) / average DAM likely price
  lastchg = how much the daily average DAM price moved between the two latest cleared days
Back-test Jun-Dec 2026 (199 days), average DAM error per block:
  High   (width < 0.29 and lastchg < 8%)  ~22% of days, Rs 343
  Normal                                  ~51% of days, Rs 524
  Low    (width > 0.60)                   ~27% of days, Rs 755 (the simple rule was worse still: Rs 1,156)
Festival/holiday proximity was tested and did not predict misses, so it is not used.
"""
import numpy as np, pandas as pd

WIDE, CALM_W, CALM_CHG = 0.60, 0.29, 0.08
BACKTEST_ERR = {"High": 343, "Normal": 524, "Low": 755}


def level(width, lastchg):
    if width is None or not np.isfinite(width): return None
    if width > WIDE: return "Low"
    if width < CALM_W and lastchg is not None and np.isfinite(lastchg) and lastchg < CALM_CHG: return "High"
    return "Normal"


def dam_daily(dam):
    """Daily average DAM price indexed by Timestamp, from a frame with date, mcp."""
    d = dam.assign(date=pd.to_datetime(dam["date"]))
    return d.groupby("date").mcp.mean()


def assess(fc, day, daily):
    """fc: rows of one day with dam_low/dam_likely/dam_high. Returns dict for that day."""
    day = pd.Timestamp(day)
    if not {"dam_low", "dam_likely", "dam_high"} <= set(fc) or fc.dam_likely.isna().all():
        return {"confidence": None}
    width = float((fc.dam_high - fc.dam_low).mean() / fc.dam_likely.mean())
    prev = daily[daily.index < day]
    lastchg = float(abs(prev.iloc[-1] - prev.iloc[-2]) / prev.iloc[-2]) if len(prev) >= 2 else None
    lv = level(width, lastchg)
    why = []
    if width > WIDE: why.append(f"wide forecast range ({round(100 * width)}% of the likely price)")
    if lastchg is not None and lastchg >= 0.15: why.append(f"prices moved {round(100 * lastchg)}% on the last cleared day")
    note = {"Low": "Low confidence: expect bigger misses than usual. Prefer safe bids or a smaller quantum.",
            "Normal": "Normal confidence.",
            "High": "High confidence: recent prices are steady and the range is narrow."}[lv]
    return {"confidence": lv, "confidence_note": note + (" Why: " + "; ".join(why) + "." if why else ""),
            "range_width_pct": round(100 * width), "last_move_pct": None if lastchg is None else round(100 * lastchg),
            "typical_error": BACKTEST_ERR[lv]}
