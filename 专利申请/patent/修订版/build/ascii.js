'use strict';
// 调试用：把生成的图降采样成字符画（供无法看图时粗查布局），并检查方框内侧一圈是否有墨迹（文字溢出）。
// usage: node ascii.js <png> [cols]
const fs = require('fs'), path = require('path');
const { decodePNG } = require('./figures.js');
const FL = require('./figflow.js');
const file = process.argv[2], cols = +process.argv[3] || 110;
const img = decodePNG(fs.readFileSync(file));
const dark = (x, y) => { const i = y * img.w * img.bpp + x * img.bpp; return img.data[i] < 110 && img.data[i + 1] < 110 && img.data[i + 2] < 110; };
const rows = Math.round(cols * img.h / img.w * 0.5);
for (let r = 0; r < rows; r++) {
  let line = '';
  for (let c = 0; c < cols; c++) {
    const x0 = Math.floor(c * img.w / cols), x1 = Math.floor((c + 1) * img.w / cols), y0 = Math.floor(r * img.h / rows), y1 = Math.floor((r + 1) * img.h / rows);
    let n = 0, t = 0;
    for (let y = y0; y < y1; y += 2) for (let x = x0; x < x1; x += 2) { t++; if (dark(x, y)) n++; }
    const f = n / Math.max(t, 1);
    line += f < 0.02 ? ' ' : f < 0.08 ? '.' : f < 0.25 ? '+' : f < 0.6 ? '%' : '#';
  }
  console.log(line.replace(/\s+$/, ''));
}
// 方框内侧一圈（内缩 7～15 像素）的墨迹：文字溢出时会在这里出现
if (process.argv[4]) {
  const spec = JSON.parse(fs.readFileSync(path.join(__dirname, 'draw', 'ops.json'), 'utf8')).figures.find(f => f.key === process.argv[4]);
  let bad = 0;
  for (const o of spec.ops.filter(o => o.op === 'rect' && o.fill === 'white')) {
    let n = 0;
    for (let y = o.y + 6; y < o.y + o.h - 6; y++) for (let x = o.x + 6; x < o.x + o.w - 6; x++) {
      const inner = x > o.x + 16 && x < o.x + o.w - 17 && y > o.y + 14 && y < o.y + o.h - 15;
      if (!inner && dark(x, y)) n++;
    }
    if (n > 12) { bad++; console.log(`框内侧有墨迹 ${n} 像素：x=${o.x} y=${o.y} w=${o.w} h=${o.h}`); }
  }
  console.log(bad ? `有 ${bad} 个方框的内侧一圈有墨迹（文字可能贴边或溢出）` : '所有方框内侧一圈干净（文字没有贴边或溢出）');
}
