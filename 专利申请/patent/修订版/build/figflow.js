'use strict';
// 流程示意图的布局、走线、几何检查与绘制指令生成。
// 节点放在（行, 列）网格上：rows 是“每行的节点列表”，节点用 col 指定列（默认 0，可为负）。
// 连线为正交走线：默认从节点底部中点出发、进入目标顶部中点；同一行的相邻节点之间水平相连；
// side:'left'|'right' 从侧面绕行（跨多行或回环的边）；kind:'bus' 从右侧经通道汇入目标左侧（图1）。

const F = 46;                                    // 字号（像素；300dpi 下约 11 磅）
const LH = Math.round(F * 1.32);                 // 行高
const GAPX = 90, GAPY = 140, MARGIN = 50;
const isWide = ch => ch.charCodeAt(0) > 0x7e || ch === '\u00b7';
const plain = s => s.replace(/\^\{(.+?)\}/g, '$1').replace(/_\{(.+?)\}/g, '$1');
function parseSegs(line) {                       // 把一行拆成 普通 / 上标 ^{} / 下标 _{} 片段
  const out = []; let pos = 0;
  for (const m of line.matchAll(/\^\{(.+?)\}|_\{(.+?)\}/g)) {
    if (m.index > pos) out.push({ t: line.slice(pos, m.index), k: 'n' });
    out.push({ t: m[1] != null ? m[1] : m[2], k: m[1] != null ? 'sup' : 'sub' });
    pos = m.index + m[0].length;
  }
  if (pos < line.length) out.push({ t: line.slice(pos), k: 'n' });
  return out;
}
const segW = sg => [...sg.t].reduce((w, ch) => w + (isWide(ch) ? 1 : 0.5), 0) * F * (sg.k === 'n' ? 1 : 0.62);
const lineWidth = line => parseSegs(line).reduce((w, sg) => w + segW(sg), 0);
const hasMark = s => /\^\{|_\{/.test(s);

function buildFlow(spec) {
  const nodes = new Map();
  spec.rows.forEach((row, ri) => row.forEach(n => { n.row = ri; n.col = n.col || 0; nodes.set(n.id, n); }));
  for (const n of nodes.values()) {
    n.lines = n.text.split('\n');
    const tw = Math.max(...n.lines.map(lineWidth)), th = LH * n.lines.length;
    if (n.shape === 'diamond') { n.w = Math.round(1.5 * tw + 60); n.h = Math.round(2.2 * th + 40); }
    else if (n.shape === 'ellipse') { n.w = Math.round(1.42 * tw + 60); n.h = Math.round(1.42 * th + 30); }
    else { n.w = tw + 60; n.h = th + 36; }
  }
  const colW = new Map();
  for (const n of nodes.values()) colW.set(n.col, Math.max(colW.get(n.col) || 0, n.w));
  const cols = [...colW.keys()].sort((a, b) => a - b);
  const gap = c => (spec.gapX && spec.gapX[c] != null) ? spec.gapX[c] : GAPX;
  const totalW = cols.reduce((s, c, i) => s + colW.get(c) + (i ? gap(cols[i - 1]) : 0), 0);
  const W = Math.round(Math.max(spec.minWidth || 1200, totalW + 2 * MARGIN + 2 * (spec.side || 0)));
  const colX = new Map();
  let x = (W - totalW) / 2;
  cols.forEach((c, i) => { if (i) x += gap(cols[i - 1]); colX.set(c, x + colW.get(c) / 2); x += colW.get(c); });
  const gy = spec.gapY || GAPY;
  const pad = spec.clusterPad || 34;                           // 分组框与节点的间距
  const hasC = (spec.clusters || []).length > 0;
  const topM = hasC ? Math.max(MARGIN, pad + LH / 2 + 20) : MARGIN;   // 分组框的标题压在上边线上，顶部需要留出高度
  const botM = hasC ? Math.max(MARGIN, pad + 14) : MARGIN;
  const rowBottom = [], rowGap = [];
  let y = topM;
  spec.rows.forEach((row, ri) => {
    const h = Math.max(...row.map(n => n.h));
    rowGap[ri] = spec.rowGap && spec.rowGap[ri] != null ? spec.rowGap[ri] : gy;      // 第 ri 行之后的行距
    row.forEach(n => { n.x = Math.round(colX.get(n.col) - n.w / 2); n.y = Math.round(y + (h - n.h) / 2); });
    y += h + rowGap[ri];
    rowBottom[ri] = y - rowGap[ri];
  });
  const H = Math.round(y - rowGap[spec.rows.length - 1] + botM);
  for (const n of nodes.values()) { n.cx = n.x + n.w / 2; n.cy = n.y + n.h / 2; }

  const inRows = (a, b) => { const lo = Math.min(a.row, b.row), hi = Math.max(a.row, b.row); return [...nodes.values()].filter(n => n.row >= lo && n.row <= hi); };
  const edges = [];
  for (const e of spec.edges) {
    const a = nodes.get(e.from), b = nodes.get(e.to), pts = [];
    let channel = null;
    if (e.kind === 'bus') {                                     // 右侧出发，经通道汇入目标左侧
      const ey = b.y + e.at; channel = b.x - 44 - 22 * e.lane;
      pts.push([a.x + a.w, a.cy], [channel, a.cy], [channel, ey], [b.x, ey]);
    } else if (e.side) {
      const ns = inRows(a, b), right = e.side === 'right';
      channel = right ? Math.max(...ns.map(n => n.x + n.w)) + 70 : Math.min(...ns.map(n => n.x)) - 70;
      pts.push(right ? [a.x + a.w, a.cy] : [a.x, a.cy], [channel, a.cy], [channel, b.cy], right ? [b.x + b.w, b.cy] : [b.x, b.cy]);
    } else if (b.row > a.row) {
      const my = rowBottom[a.row] + rowGap[a.row] / 2;
      if (a.cx === b.cx) pts.push([a.cx, a.y + a.h], [b.cx, b.y]);
      else pts.push([a.cx, a.y + a.h], [a.cx, my], [b.cx, my], [b.cx, b.y]);
    } else if (b.row === a.row && b.col > a.col) pts.push([a.x + a.w, a.cy], [b.x, b.cy]);
    else if (b.row === a.row && b.col < a.col) pts.push([a.x, a.cy], [b.x + b.w, b.cy]);
    else throw new Error(`${spec.key}: 无法布线的边 ${e.from}->${e.to}`);
    const edge = { ...e, a, b, pts };
    if (e.label) {
      const lw = lineWidth(e.label) + 16, lh = LH - 4;
      const [p0, p1] = pts;
      let r;
      if (e.side && Math.abs(p0[0] - p1[0]) < lw + 20) {                      // 侧面绕行且起始横段很短：标注贴在竖直通道旁
        r = e.side === 'right' ? [channel + 12, p0[1] + 12, lw, lh] : [channel - 12 - lw, p0[1] + 12, lw, lh];
      } else if (p0[1] !== p1[1] && a.shape === 'diamond' && p0[0] === a.cx) { // 自菱形底部出发：标注放在菱形外框的下角
        r = e.labelSide === 'left' ? [a.x - 2, a.y + a.h - lh + 4, lw, lh] : [a.x + a.w - lw + 2, a.y + a.h - lh + 4, lw, lh];
      } else if (p0[1] !== p1[1]) {                                           // 向下的短竖线：标注在其右侧
        r = [p0[0] + 10, p0[1] + 4 + (e.labelDy || 0), lw, lh];
      } else {                                                                // 水平线：标注在其上方
        r = Math.abs(p0[0] - p1[0]) >= lw + 20 ? [(p0[0] + p1[0]) / 2 - lw / 2, p0[1] - lh - 8, lw, lh]
                                               : [p0[0] + (p1[0] > p0[0] ? 10 : -lw - 10), p0[1] - lh - 8, lw, lh];
      }
      edge.labelRect = r.map(Math.round);
    }
    edges.push(edge);
  }
  const clusters = (spec.clusters || []).map(c => {
    const ns = c.nodes.map(id => nodes.get(id));
    const x0 = Math.min(...ns.map(n => n.x)) - pad, y0 = Math.min(...ns.map(n => n.y)) - pad;
    const x1 = Math.max(...ns.map(n => n.x + n.w)) + pad, y1 = Math.max(...ns.map(n => n.y + n.h)) + pad;
    return { ...c, rect: [x0, y0, x1 - x0, y1 - y0] };
  });
  return { key: spec.key, width: W, height: H, nodes, edges, clusters };
}

// ---------------------------------------------------------------- 几何检查
const rectHit = (r, s, pad = 0) => r[0] < s[0] + s[2] + pad && s[0] < r[0] + r[2] + pad && r[1] < s[1] + s[3] + pad && s[1] < r[1] + r[3] + pad;
const rectIn = (r, s) => r[0] >= s[0] && r[1] >= s[1] && r[0] + r[2] <= s[0] + s[2] && r[1] + r[3] <= s[1] + s[3];
function segRect(p, q, r, pad = 5) {            // 正交线段是否穿过矩形（矩形四周内缩 pad）
  const x0 = r[0] + pad, x1 = r[0] + r[2] - pad, y0 = r[1] + pad, y1 = r[1] + r[3] - pad;
  if (x0 >= x1 || y0 >= y1) return false;
  if (p[0] === q[0]) return p[0] > x0 && p[0] < x1 && Math.min(p[1], q[1]) < y1 && Math.max(p[1], q[1]) > y0;
  if (p[1] === q[1]) return p[1] > y0 && p[1] < y1 && Math.min(p[0], q[0]) < x1 && Math.max(p[0], q[0]) > x0;
  return false;
}
function* segs(e) { for (let k = 0; k < e.pts.length - 1; k++) yield [e.pts[k], e.pts[k + 1]]; }
function checkFlow(f, problems) {
  const ns = [...f.nodes.values()];
  for (let i = 0; i < ns.length; i++) for (let j = i + 1; j < ns.length; j++)
    if (rectHit([ns[i].x, ns[i].y, ns[i].w, ns[i].h], [ns[j].x, ns[j].y, ns[j].w, ns[j].h])) problems.push(`${f.key}: 节点重叠 ${ns[i].id}/${ns[j].id}`);
  f.clusters.forEach(c => ns.forEach(n => {
    const r = [n.x, n.y, n.w, n.h];
    if (c.nodes.includes(n.id) ? !rectIn(r, c.rect) : rectHit(r, c.rect)) problems.push(`${f.key}: 分组框“${c.title || ''}”与节点 ${n.id} 的包含关系不对`);
  }));
  f.edges.forEach(e => {
    for (const [p, q] of segs(e)) {
      for (const n of ns) if (n !== e.a && n !== e.b && segRect(p, q, [n.x, n.y, n.w, n.h])) problems.push(`${f.key}: 连线 ${e.from}->${e.to} 穿过节点 ${n.id}`);
    }
    e.pts.forEach(([px, py]) => { if (px < 6 || py < 6 || px > f.width - 6 || py > f.height - 6) problems.push(`${f.key}: 连线 ${e.from}->${e.to} 超出画布`); });
  });
  // 不相干的两条边不应有一段共线重叠（同源的分叉、同汇的合并不限）
  f.edges.forEach((e, i) => f.edges.slice(i + 1).forEach(o => {
    if (e.a === o.a || e.b === o.b) return;
    for (const [p, q] of segs(e)) for (const [r, s] of segs(o)) {
      const ov = p[0] === q[0] && r[0] === s[0] && p[0] === r[0] ? Math.min(Math.max(p[1], q[1]), Math.max(r[1], s[1])) - Math.max(Math.min(p[1], q[1]), Math.min(r[1], s[1]))
              : p[1] === q[1] && r[1] === s[1] && p[1] === r[1] ? Math.min(Math.max(p[0], q[0]), Math.max(r[0], s[0])) - Math.max(Math.min(p[0], q[0]), Math.min(r[0], s[0])) : 0;
      if (ov > 3) problems.push(`${f.key}: 连线 ${e.from}->${e.to} 与 ${o.from}->${o.to} 有一段重叠`);
    }
  }));
  const labels = f.edges.filter(e => e.labelRect);
  labels.forEach(e => {
    const r = e.labelRect;
    for (const n of ns) if (n !== e.a && rectHit(r, [n.x, n.y, n.w, n.h])) problems.push(`${f.key}: 标注“${e.label}”压住节点 ${n.id}`);
    if (e.a.shape !== 'diamond' && rectHit(r, [e.a.x, e.a.y, e.a.w, e.a.h])) problems.push(`${f.key}: 标注“${e.label}”压住节点 ${e.a.id}`);
    for (const o of f.edges) if (o !== e) for (const [p, q] of segs(o)) if (segRect(p, q, r, 1)) problems.push(`${f.key}: 标注“${e.label}”压住连线 ${o.from}->${o.to}`);
    for (const c of f.clusters) if (crossesBorder(r, c.rect)) problems.push(`${f.key}: 标注“${e.label}”压住分组框“${c.title || ''}”的边线`);
    if (r[0] < 4 || r[1] < 4 || r[0] + r[2] > f.width - 4 || r[1] + r[3] > f.height - 4) problems.push(`${f.key}: 标注“${e.label}”超出画布`);
  });
  labels.forEach((e, i) => labels.slice(i + 1).forEach(o => { if (rectHit(e.labelRect, o.labelRect)) problems.push(`${f.key}: 标注“${e.label}”与“${o.label}”重叠`); }));
  ns.forEach(n => {
    if (n.x < 4 || n.y < 4 || n.x + n.w > f.width - 4 || n.y + n.h > f.height - 4) problems.push(`${f.key}: 节点 ${n.id} 超出画布`);
    if (n.shape !== 'diamond' && n.lines.some(l => lineWidth(l) > n.w - 20)) problems.push(`${f.key}: 节点 ${n.id} 的文字过宽`);
    if (n.shape === 'diamond' && Math.max(...n.lines.map(lineWidth)) > 0.62 * n.w) problems.push(`${f.key}: 菱形 ${n.id} 的文字过宽`);
  });
}
// 矩形 r 是否跨过分组框 c 的某条边线
function crossesBorder(r, c) {
  const L = c[0], T = c[1], Rt = c[0] + c[2], B = c[1] + c[3];
  const vCross = bx => r[0] < bx - 2 && r[0] + r[2] > bx + 2 && r[1] < B - 2 && r[1] + r[3] > T + 2;
  const hCross = by => r[1] < by - 2 && r[1] + r[3] > by + 2 && r[0] < Rt - 2 && r[0] + r[2] > L + 2;
  return vCross(L) || vCross(Rt) || hCross(T) || hCross(B);
}

// ---------------------------------------------------------------- 绘制指令
// 文字指令。GDI+ 排版时在文字两侧需要额外的留白，矩形过窄会把末尾的字折到下一行，因此把矩形加宽，
// 并按对齐方式（左/中/右）保持文字的锚点位置不变。
const text = (x, y, w, h, t, size = F, align = 'c', bold = false) => {
  const w2 = Math.round(w * 1.25 + 60);
  const x2 = align === 'l' ? x : align === 'r' ? x + w - w2 : x + w / 2 - w2 / 2;
  // tx/ty/tw/th：文字应当占用的原始矩形（像素检查时用它判断是否折行，避免把框线算进来）
  return { op: 'text', x: Math.round(x2), y: Math.round(y), w: w2, h: Math.round(h), text: t, size, align, bold,
           tx: Math.round(x), ty: Math.round(y), tw: Math.round(w), th: Math.round(h) };
};
const R = o => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Array.isArray(v) ? v.map(p => p.map(Math.round)) : Math.round(v)]));
function emitText(ops, x, y, line, bold) {      // 含上下标的一行：逐片段绘制，x/y 为行左上角
  let cx = x;
  for (const sg of parseSegs(line)) {
    const w = segW(sg), sz = sg.k === 'n' ? F : Math.round(F * 0.62);
    ops.push(text(cx, y + (sg.k === 'sup' ? -2 : sg.k === 'sub' ? Math.round(F * 0.5) : 0), w + 14, sz * 1.5, sg.t, sz, 'l', bold));
    cx += w;
  }
}
function emitFlow(f) {
  const ops = [];
  f.clusters.forEach(c => {                      // 分组：虚线框，标题压在上边线上
    ops.push({ op: 'rect', ...R({ x: c.rect[0], y: c.rect[1], w: c.rect[2], h: c.rect[3] }), dash: true });
    if (c.title) {
      const tw = lineWidth(c.title), lx = c.rect[0] + c.rect[2] / 2 - tw / 2 - 12, ly = c.rect[1] - LH / 2;
      ops.push({ op: 'fill', x: Math.round(lx), y: Math.round(ly), w: Math.round(tw + 24), h: LH });
      ops.push(text(lx + 12, ly - 4, tw, LH + 8, c.title));
    }
  });
  f.edges.forEach(e => {
    const pts = e.pts.map(p => p.map(Math.round));
    ops.push(e.noArrow ? { op: 'line', pts, dash: !!e.dash } : { op: 'arrow', pts, dash: !!e.dash });
  });
  f.edges.filter(e => e.labelRect).forEach(e => {
    const [x, y, w, h] = e.labelRect;
    ops.push({ op: 'fill', x, y, w, h });
    ops.push(text(x, y - 4, w, h + 8, e.label));
  });
  for (const n of f.nodes.values()) {
    if (n.shape === 'ellipse') ops.push({ op: 'ellipse', ...R({ x: n.x, y: n.y, w: n.w, h: n.h }), dash: !!n.dash });
    else if (n.shape === 'diamond') ops.push({ op: 'poly', pts: [[n.cx, n.y], [n.x + n.w, n.cy], [n.cx, n.y + n.h], [n.x, n.cy]], closed: true });
    else ops.push({ op: 'rect', ...R({ x: n.x, y: n.y, w: n.w, h: n.h }), fill: 'white', dash: !!n.dash });
    const totH = LH * n.lines.length;
    n.lines.forEach((line, i) => {
      const lx = n.cx - lineWidth(line) / 2, ly = n.cy - totH / 2 + i * LH;
      if (hasMark(line)) emitText(ops, lx, ly, line, n.bold);
      else {
        const op = text(lx - 10, ly - 6, lineWidth(line) + 20, LH + 12, line, F, 'c', n.bold);
        if (n.shape === 'diamond') op.dia = true;                 // 像素检查时只看文字中部，避开菱形的斜边
        ops.push(op);
      }
    });
  }
  return { key: f.key, width: f.width, height: f.height, ops };
}

module.exports = { F, LH, isWide, plain, lineWidth, hasMark, buildFlow, checkFlow, emitFlow, text };
