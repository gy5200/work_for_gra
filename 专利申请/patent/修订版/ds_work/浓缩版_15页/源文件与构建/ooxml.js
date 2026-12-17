'use strict';
// 通用部分：zip 读写、WordprocessingML 段落/表格/图片/公式的生成、内容 DSL 的解析。
// 仅依赖 Node 内置模块。
const fs = require('fs'), zlib = require('zlib');

// ---------------------------------------------------------------- zip
const CRC_TABLE = (() => {
  const t = new Int32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c; }
  return t;
})();
function crc32(buf) { let c = -1; for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8); return (c ^ -1) >>> 0; }

/** 读取 zip，返回 [[名称, 数据], ...]（按中央目录顺序）。 */
function unzip(buf) {
  let i = buf.length - 22;
  while (i >= 0 && buf.readUInt32LE(i) !== 0x06054b50) i--;
  if (i < 0) throw new Error('not a zip file');
  const count = buf.readUInt16LE(i + 10), out = [];
  let p = buf.readUInt32LE(i + 16);
  for (let k = 0; k < count; k++) {
    const method = buf.readUInt16LE(p + 10), csize = buf.readUInt32LE(p + 20);
    const nlen = buf.readUInt16LE(p + 28), elen = buf.readUInt16LE(p + 30), clen = buf.readUInt16LE(p + 32), lho = buf.readUInt32LE(p + 42);
    const name = buf.slice(p + 46, p + 46 + nlen).toString('utf8');
    const start = lho + 30 + buf.readUInt16LE(lho + 26) + buf.readUInt16LE(lho + 28);
    const data = buf.slice(start, start + csize);
    out.push([name, method === 0 ? data : zlib.inflateRawSync(data)]);
    p += 46 + nlen + elen + clen;
  }
  return out;
}

/** 把 [[名称, 数据], ...] 写成 zip（deflate）。 */
function zip(entries) {
  const local = [], central = [];
  let offset = 0;
  const now = new Date();
  const dosTime = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const dosDate = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  for (const [name, data] of entries) {
    const nb = Buffer.from(name, 'utf8'), z = zlib.deflateRawSync(data, { level: 9 }), crc = crc32(data);
    const lh = Buffer.alloc(30);
    lh.writeUInt32LE(0x04034b50, 0); lh.writeUInt16LE(20, 4); lh.writeUInt16LE(0x0800, 6); lh.writeUInt16LE(8, 8);
    lh.writeUInt16LE(dosTime, 10); lh.writeUInt16LE(dosDate, 12);
    lh.writeUInt32LE(crc, 14); lh.writeUInt32LE(z.length, 18); lh.writeUInt32LE(data.length, 22); lh.writeUInt16LE(nb.length, 26);
    local.push(lh, nb, z);
    const cd = Buffer.alloc(46);
    cd.writeUInt32LE(0x02014b50, 0); cd.writeUInt16LE(20, 4); cd.writeUInt16LE(20, 6); cd.writeUInt16LE(0x0800, 8); cd.writeUInt16LE(8, 10);
    cd.writeUInt16LE(dosTime, 12); cd.writeUInt16LE(dosDate, 14);
    cd.writeUInt32LE(crc, 16); cd.writeUInt32LE(z.length, 20); cd.writeUInt32LE(data.length, 24); cd.writeUInt16LE(nb.length, 28);
    cd.writeUInt32LE(offset, 42);
    central.push(cd, nb);
    offset += lh.length + nb.length + z.length;
  }
  const lhBuf = Buffer.concat(local), cdBuf = Buffer.concat(central), eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0); eocd.writeUInt16LE(entries.length, 8); eocd.writeUInt16LE(entries.length, 10);
  eocd.writeUInt32LE(cdBuf.length, 12); eocd.writeUInt32LE(lhBuf.length, 16);
  return Buffer.concat([lhBuf, cdBuf, eocd]);
}

// ---------------------------------------------------------------- 文本与行内标记
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const INLINE = /\*\*(.+?)\*\*|\^\{(.+?)\}|_\{(.+?)\}/gs;          // **粗体**、^{上标}、_{下标}
function parseInline(text) {
  const out = [];
  let pos = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > pos) out.push([text.slice(pos, m.index), false, null]);
    if (m[1] != null) out.push([m[1], true, null]);
    else if (m[2] != null) out.push([m[2], false, 'superscript']);
    else out.push([m[3], false, 'subscript']);
    pos = m.index + m[0].length;
  }
  if (pos < text.length) out.push([text.slice(pos), false, null]);
  return out;
}
function rpr(o = {}) {
  let s = '<w:rPr>';
  if (o.fonts) s += `<w:rFonts w:ascii="${o.fonts.ascii}" w:hAnsi="${o.fonts.hAnsi}"/>`;
  else if (o.hint) s += '<w:rFonts w:hint="eastAsia"/>';
  if (o.bold) s += '<w:b/><w:bCs/>';
  if (o.color) s += `<w:color w:val="${o.color}"/>`;
  if (o.size) s += `<w:sz w:val="${o.size}"/><w:szCs w:val="${o.size}"/>`;
  if (o.underline) s += '<w:u w:val="single"/>';
  if (o.vert) s += `<w:vertAlign w:val="${o.vert}"/>`;
  return s + '</w:rPr>';
}
const run = (text, o) => `<w:r>${rpr(o)}<w:t xml:space="preserve">${esc(text)}</w:t></w:r>`;
const runs = (text, o = {}) => parseInline(text).map(([t, b, v]) => run(t, { ...o, bold: o.bold || b, vert: v })).join('');

// 段属性，子元素顺序符合 schema：pStyle, keepNext, numPr, tabs, spacing, ind, jc
function ppr(o = {}) {
  let s = '<w:pPr>';
  if (o.pstyle) s += `<w:pStyle w:val="${o.pstyle}"/>`;
  if (o.keepNext) s += '<w:keepNext/>';
  if (o.num) s += `<w:numPr><w:ilvl w:val="0"/><w:numId w:val="${o.num}"/></w:numPr>`;
  if (o.tabs) s += '<w:tabs>' + o.tabs.map(([v, pos]) => `<w:tab w:val="${v}" w:pos="${pos}"/>`).join('') + '</w:tabs>';
  if (o.spacing) s += `<w:spacing w:line="${o.spacing}" w:lineRule="auto"/>`;
  if (o.ind) s += '<w:ind' + Object.entries(o.ind).map(([k, v]) => ` w:${k}="${v}"`).join('') + '/>';
  if (o.jc) s += `<w:jc w:val="${o.jc}"/>`;
  return s + '</w:pPr>';
}
const para = (text = '', o = {}) => '<w:p>' + ppr(o) + (text ? runs(text, o) : '') + '</w:p>';
const bodyP = (text, o = {}) => para(text, { spacing: 360, ind: { firstLineChars: 200, firstLine: 420 }, ...o });
const indP = (text, left = 420) => para(text, { spacing: 360, ind: { left, firstLineChars: 0, firstLine: 0 } });
const heading = t => para(t, { keepNext: true, bold: true, underline: true, size: 28, spacing: 360 });
const subheading = t => para(t, { keepNext: true, bold: true, size: 24, spacing: 360 });

// ---------------------------------------------------------------- 表格
function buildTable(header, rows, widths, o = {}) {
  const size = o.fontSize || 18;
  if (header.length !== widths.length || rows.some(r => r.length !== widths.length)) throw new Error('表格列数与列宽不一致：' + header.join('/'));
  const borders = ['top', 'left', 'bottom', 'right', 'insideH', 'insideV'].map(e => `<w:${e} w:val="single" w:sz="4" w:space="0" w:color="auto"/>`).join('');
  let s = '<w:tbl><w:tblPr>' + `<w:tblW w:w="${widths.reduce((a, b) => a + b, 0)}" w:type="dxa"/>` + '<w:jc w:val="center"/>' +
    `<w:tblBorders>${borders}</w:tblBorders><w:tblLayout w:type="fixed"/>` +
    '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr><w:tblGrid>' +
    widths.map(w => `<w:gridCol w:w="${w}"/>`).join('') + '</w:tblGrid>';
  const row = (cells, head) => '<w:tr><w:trPr><w:cantSplit/>' + (head ? '<w:tblHeader/>' : '') + '</w:trPr>' + cells.map((text, ci) =>
    '<w:tc><w:tcPr>' + `<w:tcW w:w="${widths[ci]}" w:type="dxa"/>` + (head ? '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/>' : '') +
    '<w:vAlign w:val="center"/></w:tcPr>' + para(text, { spacing: 240, jc: head ? 'center' : 'left', bold: head, size }) + '</w:tc>').join('') + '</w:tr>';
  return s + row(header, true) + rows.map(r => row(r, false)).join('') + '</w:tbl>';
}

function pngSize(file) { const b = fs.readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; }

// ---------------------------------------------------------------- 公式（OMML）
const cpr = '<m:ctrlPr><w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr></m:ctrlPr>';
const mr = (t, upright) => '<m:r>' + (upright ? '<m:rPr><m:sty m:val="p"/></m:rPr>' : '') +
  '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>' + `<m:t xml:space="preserve">${esc(t)}</m:t></m:r>`;
const msub = (b, s) => `<m:sSub><m:sSubPr>${cpr}</m:sSubPr><m:e>${b}</m:e><m:sub>${s}</m:sub></m:sSub>`;
const mfrac = (n, d) => `<m:f><m:fPr>${cpr}</m:fPr><m:num>${n}</m:num><m:den>${d}</m:den></m:f>`;
const MATH = {
  // dw_i = ln(1 + x_i) − ln(1 + m_i)
  DW: msub(mr('dw', true), mr('i', true)) + mr('=', true) + mr('ln', true) + mr('(', true) + mr('1+', true) + msub(mr('x'), mr('i', true)) + mr(')', true) +
      mr('\u2212', true) + mr('ln', true) + mr('(', true) + mr('1+', true) + msub(mr('m'), mr('i', true)) + mr(')', true),
  // p = 1 / (1 + exp(−s))
  PROB: mr('p') + mr('=', true) + mfrac(mr('1', true), mr('1+', true) + mr('exp', true) + mr('(', true) + mr('\u2212', true) + mr('s') + mr(')', true)),
};

// ---------------------------------------------------------------- 内容 DSL
// @p 正文段；@ph 加粗小标题（首行缩进）；@s 节标题（如 4.1）；@li 编号列表项；@ip 列表项的续段；
// @n2 二级步骤（文字自带“（1）”）；@listend 结束当前列表；@fig 图文件名 | 图题；@math 公式名；
// @tbl 表键 | 表题 | 列宽… 之后每行“| 单元格 | …”，以 @endtbl 结束；@gen 表键 | 表题 | 列宽…（由数据生成）
const splitPipe = s => s.split(' | ').map(x => x.trim());
function parseDSL(text, name) {
  const blocks = [];
  let tbl = null;
  text.split(/\r?\n/).forEach((line, ln) => {
    if (!line.trim() || line.startsWith('#')) return;
    const where = `${name}:${ln + 1}`;
    if (line.startsWith('|')) {
      if (!tbl) throw new Error(where + ' 表格行出现在表格外');
      tbl.rows.push(line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(x => x.trim()));
      return;
    }
    const m = line.match(/^@(\w+)\s*(.*)$/);
    if (!m) throw new Error(where + ' 无法识别的行：' + line.slice(0, 40));
    const kind = m[1], rest = m[2].trim();
    if (kind === 'tbl') {
      const [key, caption, widths, size] = splitPipe(rest);
      tbl = { kind, key, caption, widths: widths.split(',').map(Number), fontSize: size ? Number(size) : undefined, rows: [] };
      blocks.push(tbl);
    } else if (kind === 'endtbl') {
      if (!tbl) throw new Error(where + ' 多余的 @endtbl');
      tbl = null;
    } else if (kind === 'gen') {
      const [gen, caption, widths] = splitPipe(rest);
      blocks.push({ kind, key: gen, gen, caption, widths: widths.split(',').map(Number) });
    } else if (kind === 'fig') {
      const [stem, caption] = splitPipe(rest);
      blocks.push({ kind, stem, caption });
    } else if (kind === 'math') blocks.push({ kind, name: rest });
    else if (kind === 'listend') blocks.push({ kind });
    else if (['p', 'ph', 's', 'li', 'ip', 'n2'].includes(kind)) blocks.push({ kind, text: rest });
    else throw new Error(where + ' 未知的指令 @' + kind);
  });
  if (tbl) throw new Error(name + '：表 ' + tbl.key + ' 缺少 @endtbl');
  return blocks;
}

// 预扫描图表编号，返回 {fig: {图文件名: 图号}, tbl: {表键: 表号}}
// 说明：正文段（p、ph、s）会结束当前列表；列表项的续段（ip、n2）以及其间的图、表、公式不结束列表。
function prenumber(groups) {
  const fig = {}, tbl = {};
  let f = 0, t = 0;
  groups.forEach(blocks => blocks.forEach(b => {
    if (b.kind === 'fig') { if (fig[b.stem]) throw new Error('图重复出现：' + b.stem); fig[b.stem] = ++f; }
    if (b.kind === 'tbl' || b.kind === 'gen') { if (tbl[b.key]) throw new Error('表键重复：' + b.key); tbl[b.key] = ++t; }
  }));
  return { fig, tbl };
}
const refResolver = no => s => s
  .replace(/\{\{T:([\w-]+)\}\}/g, (m, k) => { if (!no.tbl[k]) throw new Error('未定义的表引用 ' + k); return no.tbl[k]; })
  .replace(/\{\{F:([\w-]+)\}\}/g, (m, k) => { if (!no.fig[k]) throw new Error('未定义的图引用 ' + k); return no.fig[k]; });

// ---------------------------------------------------------------- 渲染器
// doc：整份文档共享的计数与资源 {numBase, numIds[], figIdx, tblIdx, eqIdx, docPr, figFiles[[rid, target, file]], title}
// figFile(stem) -> {file, dpi}
class Renderer {
  constructor(doc, figFile) { this.doc = doc; this.figFile = figFile; this.inList = false; this.num = null; this.resolve = s => s; }

  caption(kind, caption, idx, keepNext) {
    return '<w:p>' + ppr({ pstyle: 'a5', keepNext, jc: 'center' }) + run(kind) +
      '<w:r><w:fldChar w:fldCharType="begin"/></w:r>' +
      `<w:r><w:instrText xml:space="preserve"> SEQ ${kind} \\* ARABIC </w:instrText></w:r>` +
      '<w:r><w:fldChar w:fldCharType="separate"/></w:r>' +
      `<w:r><w:rPr><w:noProof/></w:rPr><w:t>${idx}</w:t></w:r>` +
      '<w:r><w:fldChar w:fldCharType="end"/></w:r>' + runs(' ' + this.resolve(caption)) + '</w:p>';   // 题注排成“图1 ×××”
  }
  tableBlock(caption, xml) {
    const idx = ++this.doc.tblIdx;
    return [this.caption('表', caption, idx, true), xml, para('', { spacing: 120, ind: { firstLineChars: 0, firstLine: 0 } })];
  }
  figBlock(stem, caption) {
    const f = this.figFile(stem), idx = ++this.doc.figIdx, [pxW, pxH] = pngSize(f.file);
    const scale = Math.min(6.2 / (pxW / f.dpi), 8.2 / (pxH / f.dpi), 1.0);
    const cx = Math.round(pxW / f.dpi * scale * 914400), cy = Math.round(pxH / f.dpi * scale * 914400);
    const id = ++this.doc.docPr, rid = `rIdFig${idx}`, target = `media/image${idx}.png`;
    this.doc.figFiles.push([rid, target, f.file]);
    const drawing = '<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">' +
      `<wp:extent cx="${cx}" cy="${cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>` +
      `<wp:docPr id="${id}" name="图片 ${id}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>` +
      '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>' +
      `<pic:nvPicPr><pic:cNvPr id="${id}" name="image${idx}.png"/><pic:cNvPicPr/></pic:nvPicPr>` +
      `<pic:blipFill><a:blip r:embed="${rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>` +
      `<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="${cx}" cy="${cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>` +
      '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>';
    const p = '<w:p>' + ppr({ keepNext: true, spacing: 360, jc: 'center' }) +
      `<w:r><w:rPr><w:rFonts w:hint="eastAsia"/><w:noProof/></w:rPr>${drawing}</w:r></w:p>`;
    return [p, this.caption('图', caption, idx, false)];
  }
  render(blocks) {
    const out = [];
    for (const b of blocks) {
      const t = b.text ? this.resolve(b.text) : '';
      switch (b.kind) {
        case 'p': out.push(bodyP(t)); this.inList = false; break;
        case 'ph': out.push(bodyP(t, { bold: true, keepNext: true })); this.inList = false; break;
        case 's': out.push(para(t, { keepNext: true, bold: true, fonts: { ascii: '宋体', hAnsi: '宋体' }, spacing: 360 })); this.inList = false; break;
        case 'ip': out.push(indP(t)); break;                                  // 列表项的续段：不中断编号
        case 'n2': out.push(para(t, { spacing: 360, ind: { left: 840, hanging: 420 } })); break;
        case 'li':
          if (!this.inList) { this.num = this.doc.numBase + this.doc.numIds.length; this.doc.numIds.push(this.num); this.inList = true; }
          out.push(para(t, { pstyle: 'af7', num: this.num, spacing: 360, ind: { firstLineChars: 0, firstLine: 0 } }));
          break;
        case 'listend': this.inList = false; break;
        case 'fig': out.push(...this.figBlock(b.stem, b.caption)); break;     // 列表项之间插入的图表不中断编号
        case 'tbl': out.push(...this.tableBlock(b.caption, buildTable(b.rows[0], b.rows.slice(1), b.widths, { fontSize: b.fontSize }))); break;
        case 'gen': out.push(...this.gen(b)); this.inList = false; break;
        case 'math': {
          const n = ++this.doc.eqIdx;
          out.push('<w:p>' + ppr({ spacing: 360, tabs: [['center', 4825], ['right', 9650]] }) + '<w:r><w:tab/></w:r>' +
            `<m:oMath>${MATH[b.name]}</m:oMath><w:r><w:tab/></w:r><w:r>${rpr()}<w:t>（${n}）</w:t></w:r></w:p>`);
          break;
        }
        default: throw new Error('未知的内容类型 ' + b.kind);
      }
    }
    return out;
  }
}

// ---------------------------------------------------------------- xml 片段扫描
/** s 中 tag 的顶层元素区间 [[起, 止), ...]，正确处理自闭合标签与带“>”的属性值。 */
function children(s, tag) {
  const open = new RegExp('<' + tag + '(?=[ >])', 'g'), close = '</' + tag + '>';
  const out = [];
  let depth = 0, i = 0, st = 0;
  while (i < s.length) {
    open.lastIndex = i;
    const m = open.exec(s), c = s.indexOf(close, i);
    if (c < 0) { if (depth !== 0) throw new Error('标签不配对：' + tag); break; }
    if (m && m.index < c) {
      let j = m.index + tag.length + 1, q = null;
      for (; j < s.length; j++) {
        const ch = s[j];
        if (q) { if (ch === q) q = null; } else if (ch === '"' || ch === "'") q = ch; else if (ch === '>') break;
      }
      if (depth === 0) st = m.index;
      if (s[j - 1] !== '/') depth++;
      i = j + 1;
      if (depth === 0) out.push([st, i]);
    } else {
      depth--;
      i = c + close.length;
      if (depth === 0) out.push([st, i]);
    }
  }
  return out;
}
const textOf = s => [...s.matchAll(/<w:t(?: [^>]*)?>([^<]*)<\/w:t>/g)].map(m => m[1]).join('');
const tagAt = (s, a) => s.slice(a + 1, s.indexOf(/[ >]/, a + 1));

module.exports = { unzip, zip, esc, run, runs, ppr, para, bodyP, indP, heading, subheading, buildTable, pngSize,
  parseDSL, prenumber, refResolver, Renderer, children, textOf, tagAt };
