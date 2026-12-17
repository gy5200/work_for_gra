'use strict';
/*
 * 在交底书模板上生成“浓缩版”：
 *   node build.js
 * 只保留第 1～6 节，不生成附件；图 1～5 为重新编号后的方法图。
 * 模板中的封面、注意事项、栏目标题、绿色填写说明与第 6 节检索网站原样保留。
 */
const fs = require('fs'), path = require('path');
const X = require('./ooxml.js');

const HERE = __dirname;
const TEMPLATE = path.join(HERE, 'template.docx');
const CONTENT = path.join(HERE, 'content');
const FIGDIR = path.join(HERE, 'figures');
const OUT = path.join(HERE, 'out', '技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法（浓缩版）.docx');
const TITLE = '一种基于重替换搜索中间状态的低开销在线剪枝方法';

// 图：文件名、显示上限（英寸）。按图片 300dpi 的原始尺寸等比缩放。
const FIGURES = {
  fig3_method_flow: { file: 'fig3_method_flow.png', maxW: 3.62, maxH: 4.75 },
  fig5_late_gate_position: { file: 'fig5_late_gate_position.png', maxW: 3.18, maxH: 6.35 },
  fig6_warmup_normalization: { file: 'fig6_warmup_normalization.png', maxW: 4.62, maxH: 3.75 },
  fig7_sampling_training: { file: 'fig7_sampling_training.png', maxW: 3.00, maxH: 4.40 },
  fig8_online_decision: { file: 'fig8_online_decision.png', maxW: 3.62, maxH: 4.40 },
};
function figFile(stem) {
  const f = FIGURES[stem];
  if (!f) throw new Error('未知的图 ' + stem);
  return { file: path.join(FIGDIR, f.file), dpi: 300, maxW: f.maxW, maxH: f.maxH };
}

// 自定义图块尺寸
class Renderer extends X.Renderer {
  figBlock(stem, caption) {
    const f = figFile(stem), idx = ++this.doc.figIdx, [pxW, pxH] = X.pngSize(f.file);
    const scale = Math.min(f.maxW / (pxW / f.dpi), f.maxH / (pxH / f.dpi), 1.0);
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
    const p = '<w:p>' + X.ppr({ keepNext: true, spacing: 360, jc: 'center' }) +
      `<w:r><w:rPr><w:rFonts w:hint="eastAsia"/><w:noProof/></w:rPr>${drawing}</w:r></w:p>`;
    return [p, this.caption('图', caption, idx, false)];
  }
}

const newDoc = (numBase, title) => ({ numBase, numIds: [], figIdx: 0, tblIdx: 0, eqIdx: 0, docPr: 200, figFiles: [], title });

function finish(parts, doc, pre, body, post) {
  parts['word/document.xml'] = Buffer.from(pre + body + post, 'utf8');

  // 列表编号：去掉旧版生成的编号定义，按本次列表重新登记
  let numbering = parts['word/numbering.xml'].toString('utf8');
  numbering = numbering.replace(/<w:num w:numId="(\d+)"><w:abstractNumId w:val="2"\/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"\/><\/w:lvlOverride><w:lvlOverride w:ilvl="1"><w:startOverride w:val="1"\/><\/w:lvlOverride><\/w:num>/g,
    m => (+m.match(/numId="(\d+)"/)[1]) >= 100 ? '' : m);
  const nums = doc.numIds.map(id => '<w:num w:numId="' + id + '"><w:abstractNumId w:val="2"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>' +
    '<w:lvlOverride w:ilvl="1"><w:startOverride w:val="1"/></w:lvlOverride></w:num>').join('');
  const mac = numbering.indexOf('<w:numIdMacAtCleanup');
  numbering = mac >= 0 ? numbering.slice(0, mac) + nums + numbering.slice(mac) : numbering.replace('</w:numbering>', nums + '</w:numbering>');
  parts['word/numbering.xml'] = Buffer.from(numbering, 'utf8');

  // 图片关系与媒体文件
  let rels = parts['word/_rels/document.xml.rels'].toString('utf8').replace(/<Relationship Id="rIdFig\d+" [^>]*\/>/g, '');
  rels = rels.replace('</Relationships>', doc.figFiles.map(([rid, target]) =>
    `<Relationship Id="${rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="${target}"/>`).join('') + '</Relationships>');
  parts['word/_rels/document.xml.rels'] = Buffer.from(rels, 'utf8');
  Object.keys(parts).forEach(k => { if (k.startsWith('word/media/')) delete parts[k]; });
  doc.figFiles.forEach(([, target, file]) => { parts['word/' + target] = fs.readFileSync(file); });

  // 文档属性
  let core = parts['docProps/core.xml'].toString('utf8');
  core = core.replace(/<dc:title>[\s\S]*?<\/dc:title>/, `<dc:title>${X.esc(doc.title)}</dc:title>`)
             .replace(/(<dcterms:modified[^>]*>)[\s\S]*?(<\/dcterms:modified>)/, '$1' + new Date().toISOString().replace(/\.\d{3}Z$/, 'Z') + '$2');
  parts['docProps/core.xml'] = Buffer.from(core, 'utf8');

  const first = ['[Content_Types].xml', '_rels/.rels', 'word/document.xml'];
  const names = Object.keys(parts).sort((a, b) => {
    const ia = first.indexOf(a), ib = first.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
  });
  return X.zip(names.map(n => [n, parts[n]]));
}

// 把封面之后、正文表之前的分页段压到最小高度，避免封面表刚好占满一页时多出空白页
const TINY_PAGE_BREAK = '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr><w:r><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr><w:br w:type="page"/></w:r></w:p>';
const TINY_EMPTY = '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr></w:p>';

function shrinkCoverBreak(body, tableStart) {
  const prefix = body.slice(0, tableStart);
  const i = prefix.lastIndexOf('<w:br w:type="page"');
  if (i < 0) return { body, changed: false };
  const pStart = prefix.lastIndexOf('<w:p ', i);
  const pEnd = prefix.indexOf('</w:p>', i) + '</w:p>'.length;
  if (pStart < 0 || pEnd <= 0) return { body, changed: false };
  const out = body.slice(0, pStart) + TINY_PAGE_BREAK + body.slice(pEnd);
  return { body: out, changed: true };
}

function removeSection6Extra(table) {
  // 删除第 6 节中带账号、密码的“（4）全球专利数据库”三行
  const trs = X.children(table, 'w:tr');
  const [rS, rE] = trs[5];
  let row = table.slice(rS, rE);
  const ps = X.children(row, 'w:p');
  let out = '', last = 0, removed = 0;
  for (const [a, b] of ps) {
    const seg = row.slice(a, b);
    const txt = [...seg.matchAll(/<w:t(?: [^>]*)?>([^<]*)<\/w:t>/g)].map(m => m[1]).join('');
    if (/^（4）/.test(txt) || /^账号：/.test(txt) || /analytics\.zhihuiya\.com/.test(txt)) {
      out += row.slice(last, a); last = b; removed++;
    }
  }
  out += row.slice(last);
  return table.slice(0, rS) + out + table.slice(rE) + (removed ? '' : '');
}

function build() {
  const parts = Object.fromEntries(X.unzip(fs.readFileSync(TEMPLATE)));
  let xml = parts['word/document.xml'].toString('utf8');
  const b0 = xml.indexOf('<w:body>') + '<w:body>'.length, b1 = xml.lastIndexOf('</w:body>');
  let body = xml.slice(b0, b1);
  const kids = ['w:p', 'w:tbl', 'w:sectPr'].flatMap(tag => X.children(body, tag).map(([a, b]) => ({ a, b, tag }))).sort((x, y) => x.a - y.a);
  const bt = kids.filter(k => k.tag === 'w:tbl')[1];
  const sect = kids.find(k => k.tag === 'w:sectPr');
  if (!bt || !sect) throw new Error('模板结构不符：找不到正文表或节属性');

  // 封面之后的分页段压小
  const shr = shrinkCoverBreak(body, bt.a);
  if (!shr.changed) console.warn('未找到封面后的分页段');
  body = shr.body;
  const bt2 = X.children(body, 'w:tbl')[1];
  const sect2 = X.children(body, 'w:sectPr')[0];
  const pre = body.slice(0, bt2[0]);
  const table = removeSection6Extra(body.slice(bt2[0], bt2[1]));
  const post = body.slice(sect2[0], sect2[1]);

  // 读取内容
  const groups = ['sec1', 'sec2', 'sec3', 'sec4', 'sec5'].map(n => X.parseDSL(fs.readFileSync(path.join(CONTENT, n + '.txt'), 'utf8'), n));
  const nums = X.prenumber(groups);
  const D = newDoc(101, TITLE);
  const trs = X.children(table, 'w:tr');
  if (trs.length !== 6) throw new Error('正文表的行数不是 6：' + trs.length);
  let newTable = '', last = 0;
  const kept = [];
  for (let ri = 0; ri < 5; ri++) {
    const [rS, rE] = trs[ri], row = table.slice(rS, rE);
    const [c0, c1] = X.children(row, 'w:tc')[0], cS = rS + c0, cE = rS + c1;
    const cell = row.slice(c0, c1);
    const ck = ['w:p', 'w:tbl'].flatMap(tag => X.children(cell, tag).map(([a, b]) => ({ a, b, tag }))).sort((x, y) => x.a - y.a);
    const keep = [];
    for (const k of ck) {
      const x = cell.slice(k.a, k.b);
      if (!keep.length) { keep.push(x); continue; }
      if (k.tag === 'w:p' && /w:val="70AD47"/i.test(x)) keep.push(x); else break;
    }
    const title = X.textOf(keep[0]);
    if (!new RegExp('^' + (ri + 1) + '[．.]').test(title)) throw new Error(`第 ${ri + 1} 节的栏目标题不符：${title}`);
    kept.push(title.replace(/[：:\s]*$/, ''));
    const r = new Renderer(D, figFile);
    r.resolve = X.refResolver(nums);
    newTable += table.slice(last, cS) + cell.slice(0, ck[0].a) + keep.join('') + r.render(groups[ri]).join('') + '</w:tc>';
    last = cE;
  }
  newTable += table.slice(last);

  // 去掉附件与末尾分页段，只保留 sectPr；正文表后加一个极小空段
  const newBody = pre + newTable + TINY_EMPTY + post;
  // 封面标题替换
  const newXml = xml.slice(0, b0) + newBody + xml.slice(b1);
  const OLD = '基于重替换搜索中间状态的低开销在线剪枝方法、电子设计自动化工具及存储介质';
  const finalXml = newXml.replace(OLD, TITLE);
  const out = finish(parts, D, finalXml.slice(0, finalXml.indexOf('<w:body>') + '<w:body>'.length), finalXml.slice(finalXml.indexOf('<w:body>') + '<w:body>'.length, finalXml.lastIndexOf('</w:body>')), finalXml.slice(finalXml.lastIndexOf('</w:body>')));
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, out);
  console.log('已生成：' + OUT);
  console.log('保留的栏目：' + kept.join(' | '));
  console.log('图表编号：图 ' + JSON.stringify(nums.fig) + '；表 ' + JSON.stringify(nums.tbl));
  return { out, nums, files: D.figFiles };
}

if (require.main === module) {
  try { build(); } catch (e) { console.error(e.stack || e); process.exit(1); }
}
module.exports = { build };
