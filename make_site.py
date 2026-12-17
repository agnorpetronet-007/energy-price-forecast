"""Assemble the public website in site/: static page (web/), data JSON (dashboard/), Excel and history CSV."""
import os, json, glob, shutil, datetime as dt
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT, WEB = (os.path.join(HERE, d) for d in ("dashboard", "site", "web"))
os.makedirs(os.path.join(OUT, "data"), exist_ok=True)
shutil.copytree(os.path.join(WEB, "vendor"), os.path.join(OUT, "vendor"), dirs_exist_ok=True)
for f in ("index.html", "site.js", "bidding.js"):
    shutil.copy(os.path.join(WEB, f), os.path.join(OUT, f))
for f in glob.glob(os.path.join(SRC, "*.json")):
    shutil.copy(f, os.path.join(OUT, "data", os.path.basename(f)))
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %H:%M IST")
open(os.path.join(OUT, "data", "updated.txt"), "w").write(now)
open(os.path.join(OUT, ".nojekyll"), "w").write("")

rows = lambda n: json.load(open(os.path.join(SRC, f"{n}.json")))["rows"] if os.path.exists(os.path.join(SRC, f"{n}.json")) else []
f = pd.DataFrame(rows("latest")); day = f.day.iloc[0]
xl = os.path.join(OUT, "iex_forecast_latest.xlsx")
with pd.ExcelWriter(xl, engine="openpyxl") as w:
    cols = [c for c in ["time", "block", "dam_low", "dam_likely", "dam_high", "dam_actual", "rtm_low", "rtm_likely", "rtm_high"] if c in f]
    f[cols].to_excel(w, sheet_name=f"Forecast {day}", index=False)
    pd.DataFrame(rows("summary")).to_excel(w, sheet_name="Summary", index=False)
    if rows("intraday"): pd.DataFrame(rows("intraday")).to_excel(w, sheet_name="Today live RTM", index=False)
    if rows("weekahead"): pd.DataFrame(rows("weekahead")).to_excel(w, sheet_name="Week ahead (rough)", index=False)
    pd.DataFrame(rows("scorecard")).to_excel(w, sheet_name="Live accuracy", index=False)
    pd.DataFrame(rows("history")).to_excel(w, sheet_name="History daily", index=False)
    hp = os.path.join(OUT, "history_15min.csv")
    if os.path.exists(hp): pd.read_csv(hp).to_excel(w, sheet_name="History 15-min", index=False)
    for ws in w.book.worksheets:
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(10, min(18, max(len(str(c.value or "")) for c in list(col)[:50]) + 2))
        ws.freeze_panes = "A2"
shutil.copy(xl, os.path.join(OUT, f"iex_forecast_{day}.xlsx"))
print("site built for", day, sorted(os.listdir(OUT)))
