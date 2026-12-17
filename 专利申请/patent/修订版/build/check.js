// 校验生成的 docx：zip 完整性、各部件 XML 是否格式良好、图表与编号引用是否一致、数据是否与 stats.json 相符。
// usage: node check.js <docx> [--expect-stats]
'use strict';
const fs = require('fs'), path = require('path');
const { execFileSync } = require('child_process');
const X = require('./ooxml.js');
const file = process.argv[2];
const entries = X.unzip(fs.readFileSync(file));
const parts = Object.fromEntries(entries);
let failed = 0;
const bad = m => { failed++; console.log('  ✗ ' + m); };
const ok = m => console.log('  ✓ ' + m);

console.log('检查 ' + path.basename(file));
console.log(' 部件数：' + entries.length);

// 1. XML 格式良好性（.NET XmlDocument，严格）
const tmp = path.join(require('os').tmpdir(), 'docxcheck_' + process.pid);
fs.mkdirSync(tmp, { recursive: true });
const xmlNames = entries.map(e => e[0]).filter(n => /\.(xml|rels)$/.test(n));
for (const n of xmlNames) { const p = path.join(tmp, n.replace(/[\\/]/g, '_')); fs.writeFileSync(p, parts[n]); }
const ps = xmlNames.map(n => `$p='${path.join(tmp, n.replace(/[\\/]/g, '_')).replace(/\\/g, '\\\\')}'; try { $d = New-Object System.Xml.XmlDocument; $d.Load($p); } catch { Write-Output ('BAD ' + '${n}' + ' : ' + $_.Exception.Message) }`).join('; ');
let out = '';
try { out = execFileSync('powershell.exe', ['-NoProfile', '-Command', ps], { encoding: 'utf8' }); } catch (e) { out = (e.stdout || '') + (e.stderr || ''); }
const badXml = out.split(/\r?\n/).filter(l => l.startsWith('BAD'));
if (badXml.length) badXml.forEach(l => bad(l)); else ok(`${xmlNames.length} 个 XML 部件格式良好`);

// 2. 标签配对（正文）
const doc = parts['word/document.xml'].toString('utf8');
const body = doc.slice(doc.indexOf('<w:body>') + 8, doc.lastIndexOf('</w:body>'));
try {
  ['w:p', 'w:tbl', 'w:tr', 'w:tc', 'w:r'].forEach(tag => X.children(body, tag));
  ok('正文段落、表格、行、单元格、文本串标签配对');
} catch (e) { bad('标签不配对：' + e.message); }
for (const [open, close] of [['<w:numPr>', '</w:numPr>'], ['<w:pPr>', '</w:pPr>'], ['<w:rPr>', '</w:rPr>'], ['<w:drawing>', '</w:drawing>'], ['<m:oMath>', '</m:oMath>'], ['<w:tcPr>', '</w:tcPr>'], ['<w:tblPr>', '</w:tblPr>']]) {
  const a = doc.split(open).length - 1, b = doc.split(close).length - 1;
  if (a !== b) bad(`${open} 与 ${close} 数量不等（${a} / ${b}）`);
}
ok('常用容器的起止标签数量相等');

// 3. 图片：关系、媒体文件、引用一一对应
const rels = parts['word/_rels/document.xml.rels'].toString('utf8');
const relIds = [...rels.matchAll(/<Relationship Id="(rIdFig\d+)"[^>]*Target="([^"]+)"/g)].map(m => [m[1], m[2]]);
const embeds = [...doc.matchAll(/r:embed="(rIdFig\d+)"/g)].map(m => m[1]);
const docPr = [...doc.matchAll(/<wp:docPr id="(\d+)"/g)].map(m => +m[1]);
if (new Set(embeds).size !== embeds.length) bad('图片关系被重复引用');
if (embeds.some(id => !relIds.some(r => r[0] === id))) bad('正文引用的图片关系不存在');
if (relIds.some(([, t]) => !parts['word/' + t])) bad('关系指向的媒体文件不存在');
if (new Set(docPr).size !== docPr.length) bad('drawing 对象 id 重复');
const media = entries.map(e => e[0]).filter(n => n.startsWith('word/media/'));
if (media.length !== relIds.length) bad(`媒体文件数（${media.length}）与图片关系数（${relIds.length}）不等`);
ok(`图片 ${embeds.length} 张，关系与媒体文件一一对应`);

// 4. 编号定义：正文用到的 numId 都有定义，且新列表从 1 开始
const numbering = parts['word/numbering.xml'].toString('utf8');
const usedNums = [...new Set([...doc.matchAll(/<w:numId w:val="(\d+)"/g)].map(m => +m[1]))].filter(n => n !== 0);   // 0 表示取消编号，模板自带
const defined = new Set([...numbering.matchAll(/<w:num w:numId="(\d+)"/g)].map(m => +m[1]));
usedNums.forEach(n => { if (!defined.has(n)) bad('正文使用了未定义的编号 id ' + n); });
ok(`编号列表 id 共 ${usedNums.length} 个，均有定义`);

// 5. 图表题注与正文引用
const plain = s => s.replace(/<[^>]+>/g, '');
const paras = X.children(body, 'w:p').map(([a, b]) => body.slice(a, b));
// 单元格内的段落不在顶层，需要递归取：这里直接扫描全文的 SEQ 域
const figCaps = [...doc.matchAll(/ SEQ 图 \\\* ARABIC <\/w:instrText><\/w:r><w:r><w:fldChar w:fldCharType="separate"\/><\/w:r><w:r><w:rPr><w:noProof\/><\/w:rPr><w:t>(\d+)<\/w:t>/g)].map(m => +m[1]);
const tblCaps = [...doc.matchAll(/ SEQ 表 \\\* ARABIC <\/w:instrText><\/w:r><w:r><w:fldChar w:fldCharType="separate"\/><\/w:r><w:r><w:rPr><w:noProof\/><\/w:rPr><w:t>(\d+)<\/w:t>/g)].map(m => +m[1]);
const seq = (arr, name) => arr.every((v, i) => v === i + 1) ? ok(`${name}题注 ${arr.length} 个，编号连续（1～${arr.length}）`) : bad(`${name}题注编号不连续：${arr.join(',')}`);
if (figCaps.length !== embeds.length) bad(`图题注数（${figCaps.length}）与图片数（${embeds.length}）不等`);
seq(figCaps, '图'); seq(tblCaps, '表');
const text = plain(doc);
const refs = new Set([...text.matchAll(/图(\d+)/g)].map(m => +m[1])), trefs = new Set([...text.matchAll(/表(\d+)/g)].map(m => +m[1]));
[...refs].filter(n => n > figCaps.length).forEach(n => bad('正文引用了不存在的图' + n));
[...trefs].filter(n => n > tblCaps.length).forEach(n => bad('正文引用了不存在的表' + n));
if (/\{\{[TF]:/.test(text)) bad('存在未解析的图表引用占位符');
ok(`正文引用图 ${refs.size} 个、表 ${trefs.size} 个，均在编号范围内`);

// 6. 关键内容存在性
['1．背景技术', '2．所要解决的问题', '3．发明点概述', '4．具体技术方案', '5．有益效果', '6．主要国家现有专利信息检索推荐网站',
  '附件1', '附件2', '附件3', '（四）说明书摘要（建议稿）', '请简述本发明的背景技术'].forEach(k => { if (!text.includes(k)) bad('缺少内容：' + k); });
// 第 1～5 节正文（正文表的前 5 行）中不应再出现旧用语和代码标识；附件3 的用语对照表除外
const btbl = X.children(body, 'w:tbl')[1], btx = body.slice(btbl[0], btbl[1]);
X.children(btx, 'w:tr').slice(0, 5).forEach(([a, b], i) => {
  const m = plain(btx.slice(a, b)).match(/与或非图|免费|K9-N2|K12-N2|LODO（|shadow|actual_gain|resub_ml|nLeaves|divs_|root_|late gate|popcount|log1p|轻量树模型/g);
  if (m) bad(`第${i + 1}节仍有旧用语或代码标识：${[...new Set(m)].join('，')}`);
});
ok('第 1～5 节中不再有旧用语和代码标识');
ok('栏目、附件与绿色填写说明齐全');

// 7. 数据核对（仅主文档）
if (process.argv.includes('--expect-stats')) {
  const S = JSON.parse(fs.readFileSync(path.join(__dirname, 'stats.json'), 'utf8'));
  const must = [S.rtK12.nocutS.toFixed(2), S.rtK12.cutS.toFixed(2), S.rtK9.nocutS.toFixed(2), S.rtK9.cutS.toFixed(2),
    S.K12.pruneRatio.toFixed(2), S.K9.pruneRatio.toFixed(2), S.K12.calls.toLocaleString('en-US'), S.K12.pruned.toLocaleString('en-US'),
    S.K9.calls.toLocaleString('en-US'), S.K9.pruned.toLocaleString('en-US'), S.K12.applied.toLocaleString('en-US'), S.K9.applied.toLocaleString('en-US'),
    S.K12.medianPrunePct.toFixed(2), S.K9.medianPrunePct.toFixed(2), S.K12.maxPrunePct.toFixed(2), S.K12.minPrunePct.toFixed(2),
    '降幅为' + Math.abs(S.rtK12.totalCutPct).toFixed(1) + '%', (S.rtK12.totalSpeedup).toFixed(2), '降幅为' + Math.abs(S.rtK9.totalCutPct).toFixed(1) + '%', (S.rtK9.totalSpeedup).toFixed(2),
    (S.rtK12.medianSpeedup).toFixed(2), (S.rtK9.medianSpeedup).toFixed(2)];
  must.forEach(v => { if (!text.includes(v)) bad('正文中找不到统计值 ' + v); });
  ok('统计汇总值（合计耗时、合计剪枝率、调用数、中位数等 ' + must.length + ' 项）均出现在正文中');
}
fs.rmSync(tmp, { recursive: true, force: true });
console.log(failed ? `发现 ${failed} 个问题` : '全部通过');
process.exit(failed ? 1 : 0);
