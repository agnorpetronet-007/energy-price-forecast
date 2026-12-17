// Front end for the public site. Reads data/*.json and history_15min.csv written by the daily runs.
const $ = id => document.getElementById(id);
const F = v => v == null || isNaN(v) ? '–' : Math.round(v).toLocaleString('en-IN');
const BLUE = '#2f6fd0', ORANGE = '#d0702f', GREY = '#111';
const charts = {};
const zoom = {zoom: {wheel: {enabled: true}, pinch: {enabled: true}, mode: 'x'}, pan: {enabled: true, mode: 'x'}};
const get = n => fetch('data/' + n + '.json').then(r => r.ok ? r.json() : {rows: []}).then(j => j.rows || []).catch(() => []);
function chart(id, labels, datasets, extra = {}) {
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart($(id), {type: 'line', data: {labels, datasets}, options: Object.assign({maintainAspectRatio: false, animation: false,
    interaction: {mode: 'index', intersect: false}, scales: {y: {min: 0, suggestedMax: 10000}, x: {ticks: {maxTicksLimit: 12}}},
    plugins: {zoom, legend: {labels: {filter: i => !/ (high|low)$/.test(i.text)}},
      tooltip: {callbacks: {label: c => c.dataset.label + ': ' + F(c.parsed.y)}}}}, extra)});
}
const band = (label, lo, hi, color) => [
  {label: label + ' high', data: hi, borderWidth: 0, pointRadius: 0, backgroundColor: color + '26', fill: '+1'},
  {label: label + ' low', data: lo, borderWidth: 0, pointRadius: 0, fill: false}];
const line = (label, data, color, dash) => ({label, data, borderColor: color, backgroundColor: color, borderWidth: dash ? 1.4 : 2, pointRadius: 0, borderDash: dash ? [4, 3] : [], spanGaps: false});
function table(el, cols, rows, fmt = {}) {
  el.replaceChildren(); const th = el.createTHead().insertRow(); cols.forEach(([k, n]) => { const c = document.createElement('th'); c.textContent = n; th.appendChild(c); });
  const tb = el.createTBody(); rows.forEach(r => { const tr = tb.insertRow(); cols.forEach(([k]) => { const td = tr.insertCell(); const v = r[k];
    td.textContent = fmt[k] ? fmt[k](v, r) : (typeof v === 'number' ? F(v) : (v ?? '')); if (typeof v === 'number' && v >= 9900 && /low|likely|high|actual|iex/.test(k)) td.className = 'cap'; }); });
}
document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('section.card').forEach(s => s.hidden = s.id !== b.dataset.t);
  Object.values(charts).forEach(c => c.resize());
});
document.querySelectorAll('[data-reset]').forEach(b => b.onclick = () => charts[b.dataset.reset] && charts[b.dataset.reset].resetZoom());

Promise.all(['latest', 'summary', 'history', 'scorecard', 'recent', 'weekahead', 'intraday'].map(get)).then(([L, S, H, SC, R, W, I]) => {
  if (!L.length) return;
  const day = L[0].day, dd = new Date(day + 'T00:00:00');
  $('title').textContent = 'IEX price forecast for ' + dd.toLocaleDateString('en-IN', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
  fetch('data/updated.txt').then(r => r.text()).then(t => $('updated').textContent = 'Prices in Rs/MWh, 15-minute blocks. Updated ' + t + '. Ranges: about 8 in 10 days fall between low and high.').catch(() => {});
  // tiles
  const s = Object.fromEntries(S.map(r => [r.market, r])), tiles = [], cf = (S[0] || {});
  if (cf.confidence) tiles.push(['Forecast confidence', cf.confidence, 'typical DAM error Rs ' + F(cf.typical_error) + '/MWh per block', 'conf-' + cf.confidence]);
  if (s.DAM) tiles.push(['DAM likely average', F(s.DAM.avg_likely), 'range ' + F(s.DAM.avg_low) + ' – ' + F(s.DAM.avg_high)], ['DAM highest block', F(s.DAM.peak_price), 'at ' + s.DAM.peak_time], ['DAM cheapest block', F(s.DAM.low_price), 'at ' + s.DAM.low_time]);
  tiles.push(s.RTM ? ['RTM likely average', F(s.RTM.avg_likely), s.RTM.dam_cleared_avg ? 'DAM cleared avg ' + F(s.RTM.dam_cleared_avg) : ''] : ['RTM forecast', '–', 'appears after DAM results (1:30 PM run)']);
  if (cf.confidence_note) $('conf-note').textContent = cf.confidence_note;
  $('tiles').replaceChildren(...tiles.map(([a, b, c, k]) => { const d = document.createElement('div'); d.className = 'tile' + (k ? ' ' + k : '');
    d.innerHTML = '<div class="lbl"></div><div class="big"></div><div class="sub"></div>'; d.children[0].textContent = a; d.children[1].textContent = b; d.children[2].textContent = c; return d; }));
  // planner
  for (let h = 0; h < 24; h++) { $('bp-from').add(new Option(String(h).padStart(2, '0') + ':00', h * 4 + 1)); $('bp-to').add(new Option(String(h + 1).padStart(2, '0') + ':00', h * 4 + 4)); }
  $('bp-to').value = 96;
  const plan = () => { const p = pxPlan(L, {side: $('bp-side').value, mw: +$('bp-mw').value || 0, fromBlock: +$('bp-from').value, toBlock: +$('bp-to').value,
      hours: $('bp-hours').value ? +$('bp-hours').value : null, risk: $('bp-risk').value});
    const b = $('bp-body'); b.replaceChildren();
    if (!p.picked.length) { $('bp-sum').textContent = 'No blocks in that window. Widen the hours.'; return; }
    $('bp-sum').textContent = (p.side === 'sell' ? 'Sell ' : 'Buy ') + F(p.mwh) + ' MWh in ' + p.picked.length + ' blocks via ' + [...new Set(p.picked.map(r => r.market))].join(' and ') +
      ' at an expected average of Rs ' + F(p.avg) + '/MWh, about Rs ' + F(p.value) + ' in total.' + (p.uplift != null ? ' About Rs ' + F(Math.abs(p.uplift)) + (p.uplift >= 0 ? ' better' : ' worse') + ' than spreading it evenly at the DAM price.' : '') +
      (cf.confidence === 'Low' ? ' Low-confidence day: consider Safe bids or a smaller quantum.' : '');
    p.rows.forEach(r => { const tr = b.insertRow(); if (!r.pick) tr.className = 'dim';
      [r.time, r.pick ? r.market : 'skip', r.pick ? F(r.price) : '', F(r.expected), F(r.low) + '–' + F(r.high), r.other, r.pick ? r.mwh.toFixed(2) : '', r.pick ? F(r.value) : ''].forEach(v => tr.insertCell().textContent = v); }); };
  // money back-test (Jun-Dec 2026, unfilled DAM volume covered in RTM): sellers earn most with Safe bids, buyers save most with Bold bids
  const sideRisk = () => { $('bp-risk').value = $('bp-side').value === 'sell' ? 'safe' : 'bold'; };
  $('bp-side').addEventListener('input', sideRisk); sideRisk();
  ['bp-side', 'bp-mw', 'bp-from', 'bp-to', 'bp-hours', 'bp-risk'].forEach(id => $(id).addEventListener('input', plan)); plan();
  // tomorrow
  const lab = L.map(r => r.time.slice(0, 5)), ds = [];
  if (L[0].dam_likely != null) ds.push(...band('DAM', L.map(r => r.dam_low), L.map(r => r.dam_high), BLUE), line('DAM likely', L.map(r => r.dam_likely), BLUE));
  if (L.some(r => r.rtm_likely != null)) ds.push(...band('RTM', L.map(r => r.rtm_low), L.map(r => r.rtm_high), ORANGE), line('RTM likely', L.map(r => r.rtm_likely), ORANGE));
  if (L.some(r => r.dam_actual != null)) ds.push(line('DAM cleared', L.map(r => r.dam_actual), GREY, true));
  chart('c-fc', lab, ds);
  table($('fc-table'), [['time', 'Time'], ['dam_low', 'DAM low'], ['dam_likely', 'DAM likely'], ['dam_high', 'DAM high'], ['dam_actual', 'DAM cleared'], ['rtm_low', 'RTM low'], ['rtm_likely', 'RTM likely'], ['rtm_high', 'RTM high']]
    .filter(([k]) => k === 'time' || L.some(r => r[k] != null)), L);
  // intraday
  if (I.length) {
    $('intra-sub').textContent = 'Today ' + I[0].day + ', updated ' + I[0].updated + '. ' + I[0].last_cleared_block + ' blocks cleared so far; recent RTM error ' + (I[0].recent_error >= 0 ? '+' : '') + F(I[0].recent_error) + ' Rs/MWh, used to adjust the coming blocks (about 4–5% more accurate over the next 4 hours in back-tests).';
    chart('c-intra', I.map(r => r.time.slice(0, 5)), [...band('Updated', I.map(r => r.rtm_now_low), I.map(r => r.rtm_now_high), ORANGE),
      line('Updated RTM forecast', I.map(r => r.rtm_now_likely), ORANGE), line('Original RTM forecast', I.map(r => r.rtm_likely), '#999', true),
      line('RTM cleared', I.map(r => r.rtm_actual), GREY), line('DAM cleared', I.map(r => r.dam_actual), BLUE, true)]);
  } else $('intra-sub').textContent = 'No live RTM update yet today.';
  // any day
  fetch('history_15min.csv').then(r => r.text()).then(txt => {
    const [head, ...lines] = txt.trim().split('\n'), cols = head.split(','), rows = lines.map(l => { const v = l.split(','), o = {}; cols.forEach((c, i) => o[c] = v[i] === '' ? null : (isNaN(v[i]) ? v[i] : +v[i])); return o; });
    const byDay = {}; rows.forEach(r => (byDay[r.date] = byDay[r.date] || []).push(r));
    Object.keys(byDay).sort().reverse().forEach(d => $('day-pick').add(new Option(d + ' (' + byDay[d][0].source + ')', d)));
    window.pxHist = byDay;
    const draw = () => { const g = byDay[$('day-pick').value] || [], m = $('day-mkt').value, col = m === 'dam' ? BLUE : ORANGE;
      chart('c-day', g.map(r => r.time), [...band('Forecast', g.map(r => r[m + '_low']), g.map(r => r[m + '_high']), col), line('Forecast', g.map(r => r[m + '_likely']), col), line('IEX ' + m.toUpperCase(), g.map(r => r['iex_' + m]), GREY)]);
      const ok = g.filter(r => r[m + '_likely'] != null && r['iex_' + m] != null), hc = (H.find(r => r.date === $('day-pick').value) || {}).confidence;
      $('day-sum').textContent = (hc ? 'Confidence that day: ' + hc + '. ' : '') + (ok.length ? 'Average error ' + F(ok.reduce((a, r) => a + Math.abs(r[m + '_likely'] - r['iex_' + m]), 0) / ok.length) + ' Rs/MWh over ' + ok.length + ' blocks; ' +
        Math.round(100 * ok.filter(r => r['iex_' + m] >= r[m + '_low'] && r['iex_' + m] <= r[m + '_high']).length / ok.length) + '% inside the range.' : 'No IEX prices yet for this day.'); };
    $('day-pick').onchange = draw; $('day-mkt').onchange = draw; draw();
  });
  // week ahead
  if (W.length) {
    chart('c-week', W.map(r => r.date.slice(5) + ' ' + r.time), [...band('Outlook', W.map(r => r.low), W.map(r => r.high), BLUE), line('Outlook likely', W.map(r => r.likely), BLUE)]);
    const days = [...new Set(W.map(r => r.date))].map(d => { const g = W.filter(r => r.date === d), pk = g.reduce((a, r) => r.likely > a.likely ? r : a);
      return {date: new Date(d + 'T00:00:00').toLocaleDateString('en-IN', {weekday: 'short', day: 'numeric', month: 'short'}), avg: g.reduce((a, r) => a + r.likely, 0) / g.length,
        lo: g.reduce((a, r) => a + r.low, 0) / g.length, hi: g.reduce((a, r) => a + r.high, 0) / g.length, cap: g.filter(r => r.likely >= 9900).length}; });
    table($('week-table'), [['date', 'Day'], ['avg', 'Likely average'], ['lo', 'Low average'], ['hi', 'High average'], ['cap', 'Blocks near cap']], days);
  }
  // accuracy
  table($('score-table'), [['market', 'Market'], ['days', 'Live days'], ['model_mae', 'Model error'], ['rule_mae', 'Simple rule error'], ['model_wins', 'Days model better']], SC);
  table($('hist-table'), [['date', 'Date'], ['source', 'Type'], ['confidence', 'Confidence'], ['dam_forecast', 'DAM forecast'], ['iex_dam', 'IEX DAM'], ['dam_mae', 'DAM model error'], ['dam_rule_mae', 'DAM rule error'],
    ['rtm_forecast', 'RTM forecast'], ['iex_rtm', 'IEX RTM'], ['rtm_mae', 'RTM model error'], ['rtm_rule_mae', 'RTM rule error']], H,
    {dam_mae: (v, r) => F(v), rtm_mae: (v, r) => F(v)});
  [...$('hist-table').tBodies[0].rows].forEach((tr, i) => { const r = H[i];
    tr.cells[2].className = 'conf-' + (r.confidence || '');
    [['dam', 5], ['rtm', 9]].forEach(([m, c]) => { if (r[m + '_mae'] != null && r[m + '_rule_mae'] != null) tr.cells[c].className = r[m + '_mae'] <= r[m + '_rule_mae'] ? 'good' : 'bad'; }); });
  const dates = [...new Set(R.map(r => r.date))], ser = m => dates.map(d => (R.find(r => r.date === d && r.market === m) || {}).avg ?? null);
  chart('c-recent', dates, [line('DAM', ser('DAM'), BLUE), line('RTM', ser('RTM'), ORANGE)], {});
  // P&L
  $('pnl-sample').onclick = e => { e.preventDefault(); const t = 'date,time,market,side,mw,price\n2026-12-17,18:00,DAM,sell,10,9000\n2026-12-17,13:00,RTM,buy,5,2600\n';
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([t], {type: 'text/csv'})); a.download = 'bids_sample.csv'; a.click(); };
  const runPnl = () => { const f = $('pnl-file').files[0]; if (!f || !window.pxHist) return; f.text().then(txt => {
    const [h, ...ls] = txt.trim().split(/\r?\n/), cs = h.toLowerCase().split(',').map(x => x.trim()), risk = $('pnl-risk').value;
    const out = []; let you = 0, plan = 0, youMwh = 0, planMwh = 0;
    ls.forEach(l => { const v = l.split(',').map(x => x.trim()), o = {}; cs.forEach((c, i) => o[c] = v[i]);
      const m = (o.market || '').toLowerCase(), side = (o.side || '').toLowerCase(), mw = +o.mw, price = +o.price, t = (o.time || '').slice(0, 5);
      const r = (window.pxHist[o.date] || []).find(x => x.time === t); if (!r || !['dam', 'rtm'].includes(m)) { out.push({date: o.date, time: t, market: o.market, side, note: 'no IEX price or forecast for this block'}); return; }
      const act = r['iex_' + m], lo = r[m + '_low'], mid = r[m + '_likely'], hi = r[m + '_high'];
      const pb = side === 'sell' ? {safe: lo, balanced: (lo + mid) / 2, bold: mid}[risk] : {safe: hi, balanced: (mid + hi) / 2, bold: mid}[risk];
      const clears = p => act != null && (side === 'sell' ? p <= act : p >= act), mwh = mw * 0.25;
      const yv = clears(price) ? mwh * act : 0, pv = pb != null && clears(pb) ? mwh * act : 0;
      if (clears(price)) youMwh += mwh; if (pb != null && clears(pb)) planMwh += mwh; you += side === 'sell' ? yv : -yv; plan += side === 'sell' ? pv : -pv;
      out.push({date: o.date, time: t, market: m.toUpperCase(), side, mw, price, act, you: clears(price) ? 'cleared' : 'not cleared', pb, pl: pb != null && clears(pb) ? 'cleared' : 'not cleared', note: ''}); });
    $('pnl-sum').textContent = 'Your bids cleared ' + youMwh.toFixed(2) + ' MWh, net Rs ' + F(you) + ' (sales minus purchases at IEX prices). With planner bids: ' + planMwh.toFixed(2) + ' MWh cleared, net Rs ' + F(plan) + '.';
    table($('pnl-table'), [['date', 'Date'], ['time', 'Time'], ['market', 'Market'], ['side', 'Side'], ['mw', 'MW'], ['price', 'Your bid'], ['act', 'IEX price'], ['you', 'Your result'], ['pb', 'Planner bid'], ['pl', 'Planner result'], ['note', '']], out); }); };
  $('pnl-file').onchange = runPnl; $('pnl-risk').onchange = runPnl;
});
