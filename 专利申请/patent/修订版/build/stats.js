// Aggregate the raw experiment reports (*.rpt) into exact figures used by the disclosure.
// usage: node stats.js <patent-dir> <out.json>
const fs = require('fs'), path = require('path');
const [,, dir, out] = process.argv;
const read = f => fs.readFileSync(path.join(dir, f), 'utf8');

function parsePrune(file) {
  const rows = [];
  for (const line of read(file).split(/\r?\n/)) {
    if (!line.trim() || line.startsWith('#')) continue;
    const t = line.trim().split(/\s+/);
    if (t.length < 11 || !/^\d/.test(t[2])) continue;
    rows.push({ design: t[0], K: +t[2], N: +t[3], nodes: +t[4], cuts: +t[5], calls: +t[6], pruned: +t[7],
                prunePct: +t[8].replace('%', ''), applied: +t[9], passS: +t[10] });
  }
  return rows;
}
function parseRuntime(file) {
  const rows = [];
  for (const line of read(file).split(/\r?\n/)) {
    if (!line.trim() || line.startsWith('#')) continue;
    const t = line.trim().split(/\s+/);
    if (t.length < 5 || !/^[\d.]+$/.test(t[1])) continue;
    rows.push({ design: t[0].replace('†', '').replace(/_cut$/, ''), dagger: t[0].includes('†'), cutS: +t[1], nocutS: +t[2],
                deltaS: +t[3], speedup: +t[4].replace('x', '') });
  }
  return rows;
}
function parseArea(file) {
  const m = new Map();
  for (const line of read(file).split(/\r?\n/)) {
    if (!line.trim()) continue;
    const t = line.trim().split(/\s+/);
    const cut = t[0].endsWith('_cut'); const name = t[0].replace(/_cut$/, '');
    if (!m.has(name)) m.set(name, {});
    m.get(name)[cut ? 'cut' : 'nocut'] = parseFloat(t[1]);
  }
  return [...m].map(([design, v]) => ({ design, ...v, delta: (v.cut - v.nocut) / v.nocut * 100 }));
}
const median = a => { const s = [...a].sort((x, y) => x - y), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
const sum = (a, f) => a.reduce((x, y) => x + f(y), 0);
const r2 = x => Math.round(x * 100) / 100;

const all = parsePrune('resub_ml.rpt'), filt = parsePrune('resub_ml_filtered.rpt');
const rt9 = parseRuntime('resub_runtime_k9.rpt'), rt12 = parseRuntime('resub_runtime_k12.rpt');
const area = parseArea('area.rpt');
const res = { designsAll: all.length / 2, designsFiltered: filt.length / 2 };
for (const K of [9, 12]) {
  const a = all.filter(r => r.K === K), f = filt.filter(r => r.K === K);
  const o = {
    allDesigns: a.length, allWithPruning: a.filter(r => r.calls > 0).length, allBypassed: a.filter(r => r.calls === 0).length,
    allCalls: sum(a, r => r.calls), allPruned: sum(a, r => r.pruned), allApplied: sum(a, r => r.applied), allNodes: sum(a, r => r.nodes), allCuts: sum(a, r => r.cuts),
    calls: sum(f, r => r.calls), pruned: sum(f, r => r.pruned), applied: sum(f, r => r.applied), nodes: sum(f, r => r.nodes), cuts: sum(f, r => r.cuts),
    passCutS: r2(sum(f, r => r.passS)),
  };
  Object.assign(o, {
    allPruneRatio: o.allPruned / o.allCalls * 100, pruneRatio: o.pruned / o.calls * 100,
    allApplyRatio: o.allApplied / o.allCalls * 100, applyRatio: o.applied / o.calls * 100,
    reachRatio: o.calls / o.cuts * 100,
    medianPrunePct: median(f.map(r => r.prunePct)), minPrunePct: Math.min(...f.map(r => r.prunePct)), maxPrunePct: Math.max(...f.map(r => r.prunePct)),
  });
  res[`K${K}`] = o;
}
for (const [name, rt] of [['K9', rt9], ['K12', rt12]]) {
  const ctl = rt.filter(r => !r.dagger);
  const o = { rows: rt, n: rt.length, nCtl: ctl.length,
    cutS: r2(sum(rt, r => r.cutS)), nocutS: r2(sum(rt, r => r.nocutS)), ctlCutS: r2(sum(ctl, r => r.cutS)), ctlNocutS: r2(sum(ctl, r => r.nocutS)),
    medianSpeedup: median(rt.map(r => r.speedup)), medianSpeedupCtl: r2(median(ctl.map(r => r.speedup))),
    faster: rt.filter(r => r.speedup > 1).length, slower: rt.filter(r => r.speedup < 1).length,
    minSpeedup: Math.min(...rt.map(r => r.speedup)), maxSpeedup: Math.max(...rt.map(r => r.speedup)) };
  Object.assign(o, { totalSpeedup: r2(o.nocutS / o.cutS), totalCutPct: r2((o.cutS / o.nocutS - 1) * 100),
                     ctlSpeedup: r2(o.ctlNocutS / o.ctlCutS), ctlCutPct: r2((o.ctlCutS / o.ctlNocutS - 1) * 100) });
  res[`rt${name}`] = o;
}
res.area = { rows: area, n: area.length, down: area.filter(a => a.delta < -1e-9).length, same: area.filter(a => Math.abs(a.delta) < 1e-9).length,
  up: area.filter(a => a.delta > 1e-9).length, upWithin2: area.filter(a => a.delta > 1e-9 && a.delta <= 2).length,
  maxUp: Math.max(...area.map(a => a.delta)), maxDown: Math.min(...area.map(a => a.delta)),
  downList: area.filter(a => a.delta < -1e-9), upList: area.filter(a => a.delta > 1e-9) };
res.prune = { K9: filt.filter(r => r.K === 9), K12: filt.filter(r => r.K === 12) };
fs.writeFileSync(out, JSON.stringify(res, null, 1));
console.log(JSON.stringify({ ...res, prune: undefined, rtK9: { ...res.rtK9, rows: undefined }, rtK12: { ...res.rtK12, rows: undefined },
  area: { ...res.area, rows: undefined, downList: undefined, upList: undefined } }, null, 1));
console.log('area rows:', area.map(a => `${a.design}:${a.nocut}->${a.cut}(${a.delta >= 0 ? '+' : ''}${a.delta.toFixed(2)}%)`).join('  '));
console.log('bypassed designs (calls=0):', all.filter(r => r.K === 12 && r.calls === 0).map(r => r.design).join(', '));
