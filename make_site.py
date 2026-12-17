"""Build the public website (site/index.html + Excel download) from the dashboard JSON files."""
import os, sys, json, html, datetime as dt
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = os.path.join(HERE, "dashboard"), os.path.join(HERE, "site")
os.makedirs(OUT, exist_ok=True)
rows = lambda n: json.load(open(os.path.join(SRC, f"{n}.json")))["rows"]
latest, summary, track, recent, imp, hist = (rows(n) for n in ("latest", "summary", "track", "recent", "importance", "history"))
day = latest[0]["day"]
f = pd.DataFrame(latest)

# Excel download
xl = os.path.join(OUT, f"iex_forecast_{day}.xlsx")
with pd.ExcelWriter(xl, engine="openpyxl") as w:
    cols = [c for c in ["time", "block", "dam_low", "dam_likely", "dam_high", "dam_actual", "rtm_low", "rtm_likely", "rtm_high"] if c in f]
    f[cols].to_excel(w, sheet_name="Forecast 15-min", index=False)
    pd.DataFrame(summary).to_excel(w, sheet_name="Summary", index=False)
    pd.DataFrame(hist).to_excel(w, sheet_name="History daily", index=False)
    pd.read_csv(os.path.join(OUT, "history_15min.csv")).to_excel(w, sheet_name="History 15-min", index=False)
    for ws in w.book.worksheets:
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(10, min(18, max(len(str(c.value or "")) for c in col) + 2))
        ws.freeze_panes = "A2"
import shutil; shutil.copy(xl, os.path.join(OUT, "iex_forecast_latest.xlsx"))
shutil.copy(os.path.join(HERE, "web", "bidding.js"), os.path.join(OUT, "bidding.js"))

S = {r["market"]: r for r in summary}
n = lambda v: "–" if v is None else f"{v:,.0f}"
def tile(label, val, sub=""):
    return f'<div class="tile"><div class="lbl">{html.escape(label)}</div><div class="big">{val}</div><div class="sub">{sub}</div></div>'
tiles = ""
if "DAM" in S:
    d = S["DAM"]
    tiles += tile("DAM likely average", n(d["avg_likely"]), f'range {n(d["avg_low"])} – {n(d["avg_high"])}')
    tiles += tile("DAM highest block", n(d["peak_price"]), "at " + d["peak_time"])
    tiles += tile("DAM cheapest block", n(d["low_price"]), "at " + d["low_time"])
if "RTM" in S:
    r = S["RTM"]
    tiles += tile("RTM likely average", n(r["avg_likely"]), f'DAM cleared avg {n(r["dam_cleared_avg"])}' if r.get("dam_cleared_avg") else "")
else:
    tiles += tile("RTM forecast", "–", "appears after DAM results (1:30 PM run)")

def table(df, cols, names):
    h = "".join(f"<th>{names[c]}</th>" for c in cols)
    body = ""
    for _, r in df.iterrows():
        tds = ""
        for c in cols:
            v = r[c]
            cls = ' class="cap"' if isinstance(v, (int, float)) and not pd.isna(v) and v >= 9900 and c != "block" else ""
            tds += f"<td{cls}>{html.escape(str(v)) if isinstance(v, str) else n(None if pd.isna(v) else v)}</td>"
        body += f"<tr>{tds}</tr>"
    return f"<table><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>"
NM = {"time": "Time", "dam_low": "DAM low", "dam_likely": "DAM likely", "dam_high": "DAM high", "dam_actual": "DAM cleared",
      "rtm_low": "RTM low", "rtm_likely": "RTM likely", "rtm_high": "RTM high"}
bcols = [c for c in NM if c in f and f[c].notna().any()]
tr = pd.DataFrame(track)
track_html = "<p class='sub'>Scores appear once actual prices are out for a forecast day.</p>"
if len(tr):
    tr = tr.sort_values("date", ascending=False).head(30)
    track_html = table(tr, ["date", "market", "forecast_avg", "actual_avg", "mae", "inside_pct"],
                       {"date": "Date", "market": "Market", "forecast_avg": "Forecast avg", "actual_avg": "Actual avg",
                        "mae": "Avg error / block", "inside_pct": "% inside range"})

HN = {"date": "Date", "source": "Type", "dam_forecast": "DAM forecast", "iex_dam": "IEX DAM", "dam_mae": "DAM avg block error",
      "rtm_forecast": "RTM forecast", "iex_rtm": "IEX RTM", "rtm_mae": "RTM avg block error"}
hist_html = table(pd.DataFrame(hist), list(HN), HN)
data = json.dumps({"latest": latest, "recent": recent})
updated = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).strftime("%d %b %Y, %H:%M IST")
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>IEX price forecast – {day}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script src="bidding.js"></script>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f6f7f9;color:#1d2330}}
.wrap{{max-width:1100px;margin:0 auto;padding:20px}}
h1{{font-weight:500;margin:0 0 4px}} h2{{font-size:18px;font-weight:600;margin:0 0 8px}}
.sub{{color:#667085;font-size:13px}} .card{{background:#fff;border:1px solid #e4e7ec;border-radius:10px;padding:16px;margin-top:16px}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-top:16px}}
.tile{{background:#fff;border:1px solid #e4e7ec;border-radius:10px;padding:14px}} .lbl{{color:#667085;font-size:13px}}
.big{{font-size:30px;font-variant-numeric:tabular-nums;margin:4px 0}}
.scroll{{max-height:460px;overflow:auto}} table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:14px}}
th,td{{padding:6px 8px;border-bottom:1px solid #eef0f3;text-align:right;white-space:nowrap}} th:first-child,td:first-child{{text-align:left}}
th{{position:sticky;top:0;background:#fff;color:#667085;font-weight:500}} .cap{{color:#c0362c;font-weight:600}}
a.btn{{display:inline-block;background:#2f6fd0;color:#fff;text-decoration:none;padding:8px 14px;border-radius:8px;margin-top:10px}}
.chart{{position:relative;height:340px}}
.form{{display:flex;flex-wrap:wrap;gap:12px;margin:12px 0;font-size:13px;color:#667085}} .form label{{display:flex;flex-direction:column;gap:4px}}
.form input,.form select{{font:inherit;color:#1d2330;padding:6px 8px;border:1px solid #d0d5dd;border-radius:8px;background:#fff}} .form input{{width:110px}}
tr.dim td{{opacity:.45}}
</style></head><body><div class="wrap">
<h1>IEX price forecast for {pd.Timestamp(day):%A %d %B %Y}</h1>
<div class="sub">Prices in Rs/MWh, 15-minute blocks. Updated {updated}. Ranges: about 8 in 10 days fall between low and high. Forecasts are estimates, not advice.</div>
<a class="btn" href="iex_forecast_latest.xlsx">Download Excel</a>
<div class="tiles">{tiles}</div>
<div class="card"><h2>Bidding planner</h2><div class="sub">Enter your quantum and the hours you can trade. It picks the best blocks, the better market (DAM or RTM) and a bid price from the forecast range.</div>
<div class="form"><label>Side<select id="bp-side"><option value="sell">Sell</option><option value="buy">Buy</option></select></label>
<label>Quantum (MW)<input id="bp-mw" type="number" min="0" step="0.1" value="10"></label>
<label>From<select id="bp-from"><option value="1">00:00</option><option value="5">01:00</option><option value="9">02:00</option><option value="13">03:00</option><option value="17">04:00</option><option value="21">05:00</option><option value="25">06:00</option><option value="29">07:00</option><option value="33">08:00</option><option value="37">09:00</option><option value="41">10:00</option><option value="45">11:00</option><option value="49">12:00</option><option value="53">13:00</option><option value="57">14:00</option><option value="61">15:00</option><option value="65">16:00</option><option value="69">17:00</option><option value="73">18:00</option><option value="77">19:00</option><option value="81">20:00</option><option value="85">21:00</option><option value="89">22:00</option><option value="93">23:00</option></select></label><label>To<select id="bp-to"><option value="4">01:00</option><option value="8">02:00</option><option value="12">03:00</option><option value="16">04:00</option><option value="20">05:00</option><option value="24">06:00</option><option value="28">07:00</option><option value="32">08:00</option><option value="36">09:00</option><option value="40">10:00</option><option value="44">11:00</option><option value="48">12:00</option><option value="52">13:00</option><option value="56">14:00</option><option value="60">15:00</option><option value="64">16:00</option><option value="68">17:00</option><option value="72">18:00</option><option value="76">19:00</option><option value="80">20:00</option><option value="84">21:00</option><option value="88">22:00</option><option value="92">23:00</option><option value="96" selected>24:00</option></select></label>
<label>Hours to trade<input id="bp-hours" type="number" min="0.25" step="0.25" placeholder="all"></label>
<label>Risk<select id="bp-risk"><option value="safe">Safe: high chance to clear</option><option value="balanced" selected>Balanced</option><option value="bold">Bold: best price, may not clear</option></select></label></div>
<p id="bp-sum"></p><div class="scroll"><table><thead><tr><th>Time</th><th>Market</th><th>Bid price</th><th>Expected</th><th>Likely range</th><th>Other market</th><th>MWh</th><th>Expected value (Rs)</th></tr></thead><tbody id="bp-body"></tbody></table></div>
<div class="sub">Sell bids are floor prices and buy bids are ceiling prices. Once the DAM has cleared, only RTM is offered. Before the RTM forecast is out, RTM is estimated from the last 30 days of RTM-vs-DAM gaps. Suggestions, not guarantees.</div></div>
<div class="card"><h2>Forecast by 15-minute block</h2><div class="chart"><canvas id="c1"></canvas></div></div>
<div class="card"><h2>All 96 blocks</h2><div class="sub">Red values are at or near the Rs 10,000/MWh cap.</div><div class="scroll">{table(f, bcols, NM)}</div></div>
<div class="card"><h2>Live track record</h2><div class="scroll">{track_html}</div></div>
<div class="card"><h2>History: our forecast vs IEX (daily average, Rs/MWh)</h2>
<div class="sub">"live" rows are forecasts saved by the daily runs; "back-test" rows come from a model trained before 1 June 2026 that never saw those days. Every 15-minute block is in the <a href="history_15min.csv">history CSV</a> and the Excel download.</div>
<div class="scroll">{hist_html}</div></div>
<div class="card"><h2>Last 60 days: daily average price</h2><div class="chart"><canvas id="c2"></canvas></div></div>
<p class="sub">Model: LightGBM quantile regression on IEX prices since 2023, exchange bid volumes and weather forecasts. Source data: IEX, Open-Meteo.</p>
</div><script>
const D={data};
const L=D.latest, lab=L.map(r=>r.time.slice(0,5));
const ds=[];
const band=(k,c)=>{{if(L[0][k+'_likely']==null)return;ds.push({{label:k.toUpperCase()+' high',data:L.map(r=>r[k+'_high']),borderWidth:0,pointRadius:0,backgroundColor:c+'22',fill:'+1'}});
ds.push({{label:k.toUpperCase()+' low',data:L.map(r=>r[k+'_low']),borderWidth:0,pointRadius:0,fill:false}});
ds.push({{label:k.toUpperCase()+' likely',data:L.map(r=>r[k+'_likely']),borderColor:c,borderWidth:2,pointRadius:0}});}};
band('dam','#2f6fd0'); band('rtm','#d0702f');
if(L.some(r=>r.dam_actual!=null)) ds.push({{label:'DAM cleared',data:L.map(r=>r.dam_actual),borderColor:'#111',borderDash:[4,3],borderWidth:1.3,pointRadius:0}});
new Chart(c1,{{type:'line',data:{{labels:lab,datasets:ds}},options:{{maintainAspectRatio:false,interaction:{{mode:'index',intersect:false}},
plugins:{{legend:{{labels:{{filter:i=>!/ (high|low)$/.test(i.text)}}}}}},scales:{{y:{{min:0,max:10500}},x:{{ticks:{{maxTicksLimit:12}}}}}}}}}});
const R=D.recent, dates=[...new Set(R.map(r=>r.date))];
const ser=m=>dates.map(d=>(R.find(r=>r.date===d&&r.market===m)||{{}}).avg??null);
new Chart(c2,{{type:'line',data:{{labels:dates,datasets:[{{label:'DAM',data:ser('DAM'),borderColor:'#2f6fd0',pointRadius:0}},{{label:'RTM',data:ser('RTM'),borderColor:'#d0702f',pointRadius:0}}]}},
options:{{maintainAspectRatio:false,interaction:{{mode:'index',intersect:false}},scales:{{x:{{ticks:{{maxTicksLimit:8}}}}}}}}}});

const $=id=>document.getElementById(id), F=v=>Math.round(v).toLocaleString('en-IN');
function plan(){{const o={{side:$('bp-side').value,mw:+$('bp-mw').value||0,fromBlock:+$('bp-from').value,toBlock:+$('bp-to').value,hours:$('bp-hours').value?+$('bp-hours').value:null,risk:$('bp-risk').value}};
const p=pxPlan(L,o), b=$('bp-body'); b.replaceChildren();
if(!p.picked.length){{$('bp-sum').textContent='No blocks in that window. Widen the hours.';return;}}
const mk=[...new Set(p.picked.map(r=>r.market))].join(' and ');
$('bp-sum').textContent=(p.side==='sell'?'Sell ':'Buy ')+F(p.mwh)+' MWh in '+p.picked.length+' blocks via '+mk+' at an expected average of Rs '+F(p.avg)+'/MWh, about Rs '+F(p.value)+' in total.'+(p.uplift!=null?' About Rs '+F(Math.abs(p.uplift))+(p.uplift>=0?' better':' worse')+' than spreading it evenly at the DAM price.':'');
p.rows.forEach(r=>{{const tr=document.createElement('tr'); if(!r.pick)tr.className='dim';
[r.time,r.pick?r.market:'skip',r.pick?F(r.price):'',F(r.expected),F(r.low)+'–'+F(r.high),r.other,r.pick?r.mwh.toFixed(2):'',r.pick?F(r.value):''].forEach(v=>{{const td=document.createElement('td');td.textContent=v;tr.appendChild(td);}});b.appendChild(tr);}});}}
['bp-side','bp-mw','bp-from','bp-to','bp-hours','bp-risk'].forEach(id=>$(id).addEventListener('input',plan)); plan();
</script></body></html>"""
open(os.path.join(OUT, "index.html"), "w").write(page)
open(os.path.join(OUT, ".nojekyll"), "w").write("")
print("site built for", day, os.listdir(OUT))
