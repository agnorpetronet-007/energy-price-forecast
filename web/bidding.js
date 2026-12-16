// Bidding suggestions from the forecast rows. Shared by the Claude dashboard and the public website.
// rows: latest forecast (block, time, dam_low/likely/high, dam_actual?, rtm_low/likely/high?, rtm_gap_med/p10/p90)
// opts: {side: 'sell'|'buy', mw, fromBlock, toBlock, hours (blank = every block in the window), risk: 'safe'|'balanced'|'bold'}
window.pxPlan = function (rows, opts) {
  const CAP = 10000, clip = v => Math.max(0, Math.min(CAP, v));
  const lam = {safe: 0.5, balanced: 0.25, bold: 0}[opts.risk] ?? 0.25;
  const sell = opts.side !== 'buy';
  const bid = (lo, mid, hi) => sell
    ? ({safe: lo, balanced: (lo + mid) / 2, bold: mid}[opts.risk] ?? (lo + mid) / 2)
    : ({safe: hi, balanced: (mid + hi) / 2, bold: mid}[opts.risk] ?? (mid + hi) / 2);
  const out = [];
  rows.filter(r => r.block >= opts.fromBlock && r.block <= opts.toBlock).forEach(r => {
    const opt = [];
    const damOpen = r.dam_actual == null;
    if (damOpen && r.dam_likely != null) opt.push({market: 'DAM', lo: +r.dam_low, mid: +r.dam_likely, hi: +r.dam_high});
    if (r.rtm_likely != null) opt.push({market: 'RTM', lo: +r.rtm_low, mid: +r.rtm_likely, hi: +r.rtm_high});
    else if (r.dam_likely != null && r.rtm_gap_med != null) {
      const base = damOpen ? +r.dam_likely : +r.dam_actual;
      opt.push({market: 'RTM', lo: clip(base + +r.rtm_gap_p10), mid: clip(base + +r.rtm_gap_med), hi: clip(base + +r.rtm_gap_p90)});
    }
    if (!opt.length) return;
    opt.forEach(o => { o.score = sell ? o.mid - lam * (o.mid - o.lo) : o.mid + lam * (o.hi - o.mid); });
    opt.sort((a, b) => sell ? b.score - a.score : a.score - b.score);
    const best = opt[0], alt = opt[1];
    const mwh = opts.mw * 0.25;
    out.push({block: r.block, time: r.time, market: best.market, expected: Math.round(best.mid), price: Math.round(clip(bid(best.lo, best.mid, best.hi))),
      low: Math.round(best.lo), high: Math.round(best.hi), mwh, value: Math.round(mwh * best.mid), score: best.score,
      other: alt ? `${alt.market} ${Math.round(alt.mid).toLocaleString('en-IN')}` : '—', damClosed: !damOpen});
  });
  const n = opts.hours ? Math.min(out.length, Math.round(opts.hours * 4)) : out.length;
  const ranked = out.slice().sort((a, b) => sell ? b.score - a.score : a.score - b.score).slice(0, n);
  const chosen = new Set(ranked.map(r => r.block));
  out.forEach(r => { r.pick = chosen.has(r.block); });
  const picked = out.filter(r => r.pick);
  const mwh = picked.reduce((s, r) => s + r.mwh, 0), value = picked.reduce((s, r) => s + r.value, 0);
  // Benchmark: same energy spread evenly over the window at the DAM likely price
  const win = rows.filter(r => r.block >= opts.fromBlock && r.block <= opts.toBlock && r.dam_likely != null);
  const flat = win.length ? win.reduce((s, r) => s + +r.dam_likely, 0) / win.length : null;
  return {rows: out, picked, mwh, value, avg: mwh ? value / mwh : null, flatAvg: flat,
          uplift: flat && mwh ? (sell ? value - flat * mwh : flat * mwh - value) : null, side: sell ? 'sell' : 'buy'};
};
