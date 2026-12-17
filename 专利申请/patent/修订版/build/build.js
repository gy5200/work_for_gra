'use strict';
/*
 * 在公司交底书模板（现有交底书 docx）上生成修订版：
 *   node build.js
 * 模板部分（表头、注意事项、各栏目标题与绿色填写说明、第 6 节检索网站）原样保留；
 * 第 1～5 节与附件的内容来自 content/*.txt 与 att.js，数据表由 stats.json 生成。
 */
const fs = require('fs'), path = require('path');
const X = require('./ooxml.js');
const A = require('./att.js');
const STATS = JSON.parse(fs.readFileSync(path.join(__dirname, 'stats.json'), 'utf8'));

const ROOT = path.resolve(__dirname, '..', '..');
const SRC = path.join(ROOT, '技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法.docx');
const OUT_DIR = path.resolve(__dirname, '..');
const OUT = path.join(OUT_DIR, '技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法（修订版）.docx');
const OUT_NOTES = path.join(OUT_DIR, '修订说明与修改建议.docx');
const FIG_OLD = path.join(ROOT, 'jiaodishu_figures');
const FIG_NEW = path.join(OUT_DIR, 'figures');
const CONTENT = path.join(__dirname, 'content');

// ---------------------------------------------------------------- 图
const FIGS = {
  fig1_prior_resub_pipeline: { old: 'fig1_prior_resub_pipeline', dpi: 220 },
  fig2_prior_ml_decision: { old: 'fig2_prior_ml_decision', dpi: 220 },
  fig3_method_flow: { old: 'fig3_method_flow', dpi: 220 },
  fig4_system_architecture: { old: 'fig4_system_architecture', dpi: 220 },
  fig5_late_gate_position: { old: 'fig5_late_gate_position', dpi: 220 },
  fig6_warmup_normalization: { old: 'fig6_warmup_normalization', dpi: 220 },
  fig7_sampling_training: { old: 'fig7_sampling_training', dpi: 220 },
  fig8_online_decision: { old: 'fig8_online_decision', dpi: 220 },
  fig9_cascade_gate: { old: 'fig9_cascade_gate', dpi: 220 },
  fig_rt_k12: { root: 'resub_runtime_k12.png', dpi: 300 },
  fig_rt_k9: { root: 'resub_runtime_k9.png', dpi: 300 },
  fig_prune_k12: { root: 'prune_ratio_k12.png', dpi: 300 },
  fig_prune_k9: { root: 'prune_ratio_k9.png', dpi: 300 },
  fig_area: { root: 'area_cut_vs_nocut.png', dpi: 300 },
};
let redrawn = {};
try { redrawn = JSON.parse(fs.readFileSync(path.join(FIG_NEW, 'manifest.json'), 'utf8')); } catch (e) { /* 尚无重绘的图 */ }
const figSource = {};                                    // 记录每张图的来源，供输出摘要
function figFile(key) {
  if (redrawn[key]) { const f = path.join(FIG_NEW, redrawn[key].file || key + '.png'); figSource[key] = '重绘'; return { file: f, dpi: redrawn[key].dpi || 300 }; }
  const f = FIGS[key];
  if (!f) throw new Error('未知的图 ' + key);
  figSource[key] = f.old ? '原图' : '原始数据图';
  return { file: f.old ? path.join(FIG_OLD, f.old + '.png') : path.join(ROOT, f.root), dpi: f.dpi };
}

// ---------------------------------------------------------------- 由 stats.json 生成的数据表
const fmtInt = n => n.toLocaleString('en-US');
const num = v => String(+(+v).toFixed(2));
const short = d => d.replace(/_cut$/, '').replace(/†/, '');
function genTable(kind, widths) {
  if (kind === 'prune') {
    const k9 = new Map(STATS.prune.K9.map(r => [short(r.design), r])), k12 = new Map(STATS.prune.K12.map(r => [short(r.design), r]));
    return X.buildTable(['设计', 'K=9门控调用数', 'K=9剪枝率', 'K=9应用替换数', 'K=12门控调用数', 'K=12剪枝率', 'K=12应用替换数'],
      STATS.rtK12.rows.map(r => r.design).map(d => {
        const a = k9.get(d), b = k12.get(d);
        return [d, fmtInt(a.calls), a.prunePct.toFixed(2) + '%', fmtInt(a.applied), fmtInt(b.calls), b.prunePct.toFixed(2) + '%', fmtInt(b.applied)];
      }), widths, { fontSize: 16 });
  }
  if (kind === 'runtime') {
    const k9 = new Map(STATS.rtK9.rows.map(r => [r.design, r]));
    return X.buildTable(['设计', 'K=9未剪枝（秒）', 'K=9剪枝（秒）', 'K=9加速比', 'K=12未剪枝（秒）', 'K=12剪枝（秒）', 'K=12加速比'],
      STATS.rtK12.rows.map(r => {
        const a = k9.get(r.design);
        return [r.design + (r.dagger ? '†' : ''), num(a.nocutS), num(a.cutS), num(a.speedup) + '倍', num(r.nocutS), num(r.cutS), num(r.speedup) + '倍'];
      }), widths, { fontSize: 16 });
  }
  if (kind === 'area') {
    return X.buildTable(['设计', '未剪枝面积（平方微米）', '剪枝后面积（平方微米）', '相对变化'],
      STATS.area.rows.slice().sort((a, b) => b.nocut - a.nocut)
        .map(a => [a.design, num(a.nocut), num(a.cut), (a.delta > 0 ? '+' : a.delta < 0 ? '\u2212' : '') + Math.abs(a.delta).toFixed(2) + '%']), widths, { fontSize: 16 });
  }
  throw new Error('未知的数据表 ' + kind);
}

class Renderer extends X.Renderer {
  gen(b) { return this.tableBlock(b.caption, genTable(b.gen, b.widths)); }
}
const newDoc = (numBase, title) => ({ numBase, numIds: [], figIdx: 0, tblIdx: 0, eqIdx: 0, docPr: 200, figFiles: [], title });

// ---------------------------------------------------------------- 打包
function finish(parts, doc, pre, body, post) {
  parts['word/document.xml'] = Buffer.from(pre + body + post, 'utf8');

  // 列表编号：去掉上一版生成的编号定义，按本次的列表重新登记
  let numbering = parts['word/numbering.xml'].toString('utf8');
  numbering = numbering.replace(/<w:num w:numId="(\d+)"><w:abstractNumId w:val="2"\/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"\/><\/w:lvlOverride><w:lvlOverride w:ilvl="1"><w:startOverride w:val="1"\/><\/w:lvlOverride><\/w:num>/g,
    m => (+m.match(/numId="(\d+)"/)[1]) >= 100 ? '' : m);
  const nums = doc.numIds.map(id => '<w:num w:numId="' + id + '"><w:abstractNumId w:val="2"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>' +
    '<w:lvlOverride w:ilvl="1"><w:startOverride w:val="1"/></w:lvlOverride></w:num>').join('');
  const mac = numbering.indexOf('<w:numIdMacAtCleanup');
  numbering = mac >= 0 ? numbering.slice(0, mac) + nums + numbering.slice(mac) : numbering.replace('</w:numbering>', nums + '</w:numbering>');
  parts['word/numbering.xml'] = Buffer.from(numbering, 'utf8');

  // 图片的关系与媒体文件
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

// ---------------------------------------------------------------- 交底书正文
function buildMain(entries) {
  const parts = Object.fromEntries(entries);
  const xml = parts['word/document.xml'].toString('utf8');
  const b0 = xml.indexOf('<w:body>') + '<w:body>'.length, b1 = xml.lastIndexOf('</w:body>');
  const body = xml.slice(b0, b1);
  const kids = ['w:p', 'w:tbl', 'w:sectPr'].flatMap(tag => X.children(body, tag).map(([a, b]) => ({ a, b, tag }))).sort((x, y) => x.a - y.a);
  const bt = kids.filter(k => k.tag === 'w:tbl')[1];                 // 第 1 个是表头信息表，第 2 个是正文表
  const sect = kids.find(k => k.tag === 'w:sectPr');
  if (!bt || !sect) throw new Error('模板结构不符：找不到正文表或节属性');

  // 正文之后、第一个分页段之前的顶层内容（模板遗留的空段和分页段）原样保留，其后的旧附件全部替换
  const after = body.slice(bt.b, sect.a);
  const ap = X.children(after, 'w:p');
  const pb = ap.findIndex(([a, b]) => /<w:br w:type="page"\s*\/>/.test(after.slice(a, b)));
  if (pb < 0) throw new Error('模板结构不符：找不到分页段');
  const pageBreak = after.slice(ap[pb][0], ap[pb][1]);

  // 正文表的前 5 行依次为第 1～5 节；第 4 节的内容分三个文件存放
  const rowsOf = [['sec1'], ['sec2'], ['sec3'], ['sec4_1', 'sec4_2', 'sec4_3'], ['sec5']];
  const groups = rowsOf.map(ns => ns.map(n => X.parseDSL(fs.readFileSync(path.join(CONTENT, n + '.txt'), 'utf8'), n)).reduce((x, y) => x.concat(y), []));
  const nums = X.prenumber(groups);

  const D = newDoc(101, A.TITLE + '（修订版）');
  const table = body.slice(bt.a, bt.b), trs = X.children(table, 'w:tr');
  if (trs.length !== 6) throw new Error('正文表的行数不是 6：' + trs.length);
  let newTable = '', last = 0;
  const kept = [];
  for (let ri = 0; ri < 5; ri++) {
    const [rS, rE] = trs[ri], row = table.slice(rS, rE);
    const [c0, c1] = X.children(row, 'w:tc')[0], cS = rS + c0, cE = rS + c1;     // 换算成在整张表中的偏移
    const cell = row.slice(c0, c1);
    const ck = ['w:p', 'w:tbl'].flatMap(tag => X.children(cell, tag).map(([a, b]) => ({ a, b, tag }))).sort((x, y) => x.a - y.a);
    const keep = [];
    for (const k of ck) {                                             // 保留栏目标题及其后的绿色填写说明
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

  const att = buildAttachments(new Renderer(D, figFile), pageBreak);
  const newBody = body.slice(0, bt.a) + newTable + after.slice(0, ap[pb][1]) + att.join('') + body.slice(sect.a, sect.b);
  console.log('保留的栏目：' + kept.join(' | '));
  return finish(parts, D, xml.slice(0, b0), newBody, xml.slice(b1));
}

function buildAttachments(r, pageBreak) {
  const out = [pageBreak];
  out.push(X.heading('附件1　权利要求书及说明书摘要（建议稿，供专利代理人参考）'));
  out.push(X.bodyP('以下内容为建议稿，用于向专利代理人说明拟保护范围的构思，最终以代理师撰写的申请文件为准。发明名称备选：'));
  A.ALT_NAMES.forEach((n, i) => out.push(X.indP(`${i + 1}）${n}；`)));
  out.push(X.subheading('（一）正文与说明书的对应关系'));
  A.MAPPING.forEach(t => out.push(X.bodyP(t)));
  out.push(X.subheading('（二）权利要求书（建议稿）'));
  A.CLAIMS.forEach(([head, subs]) => { out.push(X.para(head, { spacing: 360 })); subs.forEach(s => out.push(X.indP(s))); });
  out.push(X.subheading('（三）权利要求撰写说明'));
  A.CLAIM_NOTES.forEach((t, i) => out.push(X.indP(`${i + 1}）${t}`)));
  out.push(X.indP('备选的系统权利要求：'));
  A.SYSTEM_CLAIM.forEach((t, i) => out.push(X.indP(t, i ? 840 : 420)));
  out.push(X.subheading('（四）说明书摘要（建议稿）'));
  out.push(X.bodyP(A.ABSTRACT));

  out.push(pageBreak);
  out.push(X.heading('附件2　现有技术检索情况及撰写提示'));
  out.push(X.subheading('（一）最接近的现有技术论文'));
  A.SEARCH_PAPERS.forEach(t => out.push(X.indP(t)));
  out.push(X.subheading('（二）最接近的专利文献'));
  A.SEARCH_PATENTS.forEach(t => out.push(X.indP(t)));
  out.push(X.subheading('（三）同领域其他相关专利'));
  A.RELATED_PATENTS.forEach(t => out.push(X.indP(t)));
  out.push(X.subheading('（四）与最接近现有技术的特征对比'));
  out.push(...r.render([{ kind: 'tbl', key: 'cmp', caption: '与最接近现有技术的特征对比', widths: [900, 2200, 2200, 1800, 2550], rows: [A.COMPARE_HEADER, ...A.COMPARE_ROWS] }]));
  out.push(X.subheading('（五）检索范围与结论'));
  A.SEARCH_SCOPE.forEach(t => out.push(X.indP(t)));
  out.push(X.subheading('（六）撰写提示'));
  A.DRAFTING_TIPS.forEach((t, i) => out.push(X.indP(`${i + 1}）${t}`)));

  out.push(pageBreak);
  out.push(X.heading('附件3　待补充事项、风险说明及数据与代码索引'));
  out.push(X.subheading('（一）待补充事项'));
  A.PENDING.forEach((t, i) => out.push(X.indP(`${i + 1}）${t}`)));
  out.push(X.subheading('（二）需向代理人说明的适用边界'));
  out.push(X.bodyP('以下各项在正文中已经按实际情况表述，请代理人在撰写申请文件时不要把它们写成已经实现或者已经验证的效果。'));
  out.push(...r.render([{ kind: 'tbl', key: 'risks', caption: '需向代理人说明的适用边界', widths: [600, 2200, 6850], rows: [A.RISKS_HEADER, ...A.RISKS_ROWS] }]));
  out.push(X.subheading('（三）实验数据来源（相对工程根目录）'));
  out.push(...r.render([{ kind: 'tbl', key: 'dsources', caption: '实验数据来源', widths: [3200, 6450], rows: [['数据', '路径'], ...A.DATA_SOURCES] }]));
  out.push(X.subheading('（四）相关代码位置（相对仓库根目录）'));
  out.push(...r.render([{ kind: 'tbl', key: 'codeloc', caption: '相关代码位置', widths: [3000, 6650], rows: [['模块', '文件'], ...A.CODE_LOCATIONS] }]));
  out.push(X.subheading('（五）正文用语与代码标识对照'));
  out.push(...r.render([{ kind: 'tbl', key: 'stagemap', caption: '正文用语与代码标识对照', widths: [2400, 2425, 2400, 2425], rows: [A.STAGE_MAP_HEADER, ...A.STAGE_MAP_ROWS] }]));
  return out;
}

// ---------------------------------------------------------------- 修订说明文档（沿用模板的页面设置、页眉页脚与样式）
function buildNotes(entries) {
  const parts = Object.fromEntries(entries);
  const xml = parts['word/document.xml'].toString('utf8');
  const b0 = xml.indexOf('<w:body>') + '<w:body>'.length, b1 = xml.lastIndexOf('</w:body>');
  const body = xml.slice(b0, b1);
  const sect = X.children(body, 'w:sectPr')[0];
  const blocks = X.parseDSL(fs.readFileSync(path.join(CONTENT, 'notes.txt'), 'utf8'), 'notes');
  const D = newDoc(101, '修订说明与修改建议');
  const out = [X.para('《技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法》修订说明与修改建议', { jc: 'center', bold: true, size: 32, spacing: 360 })];
  out.push(...new Renderer(D, figFile).render(blocks));
  return finish(parts, D, xml.slice(0, b0), out.join('') + body.slice(sect[0], sect[1]), xml.slice(b1));
}

// ---------------------------------------------------------------- 运行
if (require.main === module) {
  const entries = X.unzip(fs.readFileSync(SRC));
  fs.writeFileSync(OUT, buildMain(entries));
  fs.writeFileSync(OUT_NOTES, buildNotes(entries));
  console.log('已生成：\n  ' + OUT + '\n  ' + OUT_NOTES);
  console.log('图片来源：' + Object.entries(figSource).map(([k, v]) => `${k}(${v})`).join('， '));
}
module.exports = { buildMain, buildNotes, Renderer, genTable };
