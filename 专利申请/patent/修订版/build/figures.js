'use strict';
/*
 * 重绘交底书的图：图1～图9 为流程示意图（按修订后的用语），图10～图14 为按原始数据绘制的黑白统计图。
 *   node figures.js
 * 生成 ../figures/*.png、manifest.json（供 build.js 使用）和 ../figures/dot/*.dot（供 Graphviz 重新出图）。
 * 绘制通过 PowerShell + System.Drawing 完成（draw.ps1）。出图后做几何检查和像素检查：
 * 连线不得穿过节点，标注不得压住节点、连线、分组框边线；每段文字在图上必须有墨迹；画布边缘不得被裁切。
 */
const fs = require('fs'), path = require('path'), zlib = require('zlib'), { execFileSync } = require('child_process');
const FL = require('./figflow.js');
const S = JSON.parse(fs.readFileSync(path.join(__dirname, 'stats.json'), 'utf8'));
const OUT_DIR = path.resolve(__dirname, '..', 'figures');
const WORK = path.join(__dirname, 'draw');
const DPI = 300;

const short = d => d.replace(/_cut$/, '');
const fmtInt = n => n.toLocaleString('en-US');
const num = v => String(+(+v).toFixed(2));
const MINUS = '\u2212';

// ---------------------------------------------------------------- 图1～图9
const FLOWS = [
  { key: 'fig1_prior_resub_pipeline', gapX: { 0: 190 }, gapY: 100,
    rows: [
      [{ id: 'n1', text: '生成重汇聚割' }],
      [{ id: 'n2', text: '计算最大无扇出锥' }],
      [{ id: 'n3', text: '收集除子\n（除子数超上限则不处理该割）' }],
      [{ id: 'n4', text: '真值表仿真\n（2^{K}个输入模式）' }],
      [{ id: 's0', text: '常量检查、等价除子检查' }],
      [{ id: 's1', text: '单除子分类' }],
      [{ id: 's2', text: '单节点替换搜索' }],
      [{ id: 's3', text: '三输入组合搜索' }, { id: 'u', col: 1, text: '任一阶段命中：\n用替换图更新网络' }],
      [{ id: 's4', text: '二层除子推导' }],
      [{ id: 's5', text: '双节点替换搜索' }],
      [{ id: 's6', text: '三节点替换搜索' }],
      [{ id: 'e2', text: '全部未命中：网络不变' }],
    ],
    edges: [
      { from: 'n1', to: 'n2' }, { from: 'n2', to: 'n3' }, { from: 'n3', to: 'n4' }, { from: 'n4', to: 's0' },
      { from: 's0', to: 's1' }, { from: 's1', to: 's2' }, { from: 's2', to: 's3' },
      { from: 's3', to: 's4' }, { from: 's4', to: 's5' }, { from: 's5', to: 's6' }, { from: 's6', to: 'e2' },
      { from: 's3', to: 'u' },
      { from: 's0', to: 'u', kind: 'bus', at: 22, lane: 0 }, { from: 's2', to: 'u', kind: 'bus', at: 50, lane: 1 },
      { from: 's5', to: 'u', kind: 'bus', at: 107, lane: 1 }, { from: 's6', to: 'u', kind: 'bus', at: 136, lane: 0 },
    ],
    clusters: [{ nodes: ['s0', 's1', 's2'], title: '浅层搜索（开销小、成功率高）' }, { nodes: ['s3', 's4', 's5', 's6'], title: '深度搜索（主要耗时）' }] },

  { key: 'fig2_prior_ml_decision', gapX: { 1: 110 },
    rows: [
      [{ id: 'a', shape: 'ellipse', text: '遍历与反相图的\n目标节点' }],
      [{ id: 'f', text: '采集上下文特征\n（最大无扇出锥外部引用、\n传递扇出遍历等）' }, { id: 'n', col: 1, dash: true, text: '决策点在搜索之前，\n上下文特征采集开销大' }],
      [{ id: 'm', text: '机器学习模型一次性评分' }],
      [{ id: 'd', shape: 'diamond', text: '评分低于阈值？' }],
      [{ id: 'e', col: -1, text: '跳过该节点的\n全部搜索' }, { id: 'g', col: 1, text: '执行完整搜索阶梯' }],
      [{ id: 'h', col: 1, text: '更新网络' }],
      [{ id: 'k', shape: 'ellipse', text: '下一节点' }],
    ],
    edges: [{ from: 'a', to: 'f' }, { from: 'f', to: 'm' }, { from: 'm', to: 'd' }, { from: 'd', to: 'e', label: '是', labelSide: 'left' }, { from: 'd', to: 'g', label: '否' },
            { from: 'e', to: 'k' }, { from: 'g', to: 'h' }, { from: 'h', to: 'k' }, { from: 'f', to: 'n', noArrow: true, dash: true }] },

  { key: 'fig3_method_flow', gapX: { 0: 110 }, side: 60, gapY: 100,
    rows: [
      [{ id: 's1', shape: 'ellipse', text: 'S1：获取待优化的与反相图' }],
      [{ id: 's2', text: 'S2：对目标节点执行重替换搜索的前序阶段\n（割生成、最大无扇出锥计算、除子收集、\n真值表仿真、常量检查、等价除子检查、\n单除子分类、单节点替换搜索）' }],
      [{ id: 'd1', shape: 'diamond', text: '浅层搜索命中？' }],
      [{ id: 's3', text: 'S3：进入后置门控，读取前序阶段\n已经计算出的中间状态特征，\n用前N_{w}个门控调用的统计量\n进行预热归一化' }],
      [{ id: 's5', text: 'S4：树模型输出剩余深度搜索\n产生正的实际节点增益的概率' }],
      [{ id: 'd2', shape: 'diamond', text: '概率低于阈值且\n满足成本启用条件？' }],
      [{ id: 'skip', col: -1, text: '跳过剩余深度搜索' }, { id: 's7', col: 1, text: 'S5：执行多节点\n组合深度搜索' }],
      [{ id: 's8', text: 'S6：对替换图更新网络，\n处理下一个目标节点' }],
      [{ id: 's9', shape: 'ellipse', text: '输出功能等价的优化网表' }],
    ],
    edges: [{ from: 's1', to: 's2' }, { from: 's2', to: 'd1' }, { from: 'd1', to: 's3', label: '否' }, { from: 's3', to: 's5' }, { from: 's5', to: 'd2' },
            { from: 'd2', to: 'skip', label: '是', labelSide: 'left' }, { from: 'd2', to: 's7', label: '否' }, { from: 'skip', to: 's8' }, { from: 's7', to: 's8' }, { from: 's8', to: 's9' },
            { from: 'd1', to: 's8', side: 'right', label: '是' }] },

  { key: 'fig4_system_architecture', side: 260, gapY: 100, rowGap: { 4: 140 },
    rows: [
      [{ id: 'o1', text: '采样模块\n（真实改写轮次）' }],
      [{ id: 'o2', text: '标签生成模块' }],
      [{ id: 'o3', text: '训练模块' }],
      [{ id: 'o4', text: '阈值选择模块' }],
      [{ id: 'o5', text: '模型导出模块' }],
      [{ id: 'mf', text: '树模型文件及模型清单' }],
      [{ id: 'net_in', shape: 'ellipse', text: '待优化的与反相图' }],
      [{ id: 'r1', text: '重替换搜索模块' }],
      [{ id: 'r2', text: '特征提取与在线归一化模块' }],
      [{ id: 'r4', text: '树模型推理与剪枝控制模块' }],
      [{ id: 'r6', text: '网络更新模块' }],
      [{ id: 'net_out', shape: 'ellipse', text: '优化网表' }],
    ],
    edges: [{ from: 'o1', to: 'o2' }, { from: 'o2', to: 'o3' }, { from: 'o3', to: 'o4' }, { from: 'o4', to: 'o5' }, { from: 'o5', to: 'mf', label: '导出', labelDy: 40 },
            { from: 'mf', to: 'r4', side: 'right', label: '加载校验' },
            { from: 'net_in', to: 'r1' }, { from: 'r1', to: 'r2' }, { from: 'r2', to: 'r4' }, { from: 'r4', to: 'r6' }, { from: 'r6', to: 'net_out' },
            { from: 'r4', to: 'r1', side: 'left', label: '剪枝指令' }],
    clusters: [{ nodes: ['o1', 'o2', 'o3', 'o4', 'o5'], title: '离线训练子系统' }, { nodes: ['net_in', 'r1', 'r2', 'r4', 'r6', 'net_out'], title: '在线剪枝子系统' }] },

  { key: 'fig5_late_gate_position', gapY: 125, rowGap: { 2: 200 },
    rows: [
      [{ id: 'n1', text: '割生成、最大无扇出锥计算、除子收集、\n真值表仿真、常量检查和等价除子检查' }],
      [{ id: 's1', text: '单除子分类' }],
      [{ id: 's2', text: '单节点替换搜索' }],
      [{ id: 'gate', bold: true, text: '后置门控\n读取已经计算出的中间状态，构造37维特征\n（割叶数、最大无扇出锥大小、除子数量、\n正单边桶/负单边桶/双边桶大小、目标节点层级、\n要求层级、层级裕量、真值表置位数，\n以及比值、对数和预热归一化特征）\n概率低于阈值时跳过剩余深度搜索' }],
      [{ id: 's3', text: '三输入组合搜索' }],
      [{ id: 's4', text: '二层除子推导' }],
      [{ id: 's5', text: '双节点替换搜索' }],
      [{ id: 's6', text: '三节点替换搜索' }],
      [{ id: 'e2', text: '未命中：网络不变；命中：更新网络' }],
    ],
    edges: [{ from: 'n1', to: 's1' }, { from: 's1', to: 's2' }, { from: 's2', to: 'gate', label: '未命中', labelDy: 40 }, { from: 'gate', to: 's3', label: '概率不低于阈值' },
            { from: 's3', to: 's4' }, { from: 's4', to: 's5' }, { from: 's5', to: 's6' }, { from: 's6', to: 'e2' }],
    clusters: [{ nodes: ['n1', 's1', 's2'], title: '浅层搜索（已完成，不因剪枝而丢失）' }, { nodes: ['s3', 's4', 's5', 's6'], title: '剩余深度搜索（主要耗时）' }] },

  { key: 'fig6_warmup_normalization', gapX: { 0: 120 },
    rows: [
      [{ id: 'a', shape: 'ellipse', text: '轮次开始，预热计数清零' }],
      [{ id: 'b', text: '第1至N_{w}个门控调用：\n只采集10个原始量，不剪枝，继续完整搜索' }],
      [{ id: 'c', text: '第N_{w}个调用结束后：\n计算并冻结各原始量的中位数' }],
      [{ id: 'd', text: '后续门控调用：\n按中位数归一化，参与剪枝判断' }, { id: 'n', col: 1, dash: true, text: '归一化基准只来自当前设计、\n当前调用之前的样本；\n不使用未来样本、全设计分位数\n或测试设计标签' }],
      [{ id: 'e', shape: 'ellipse', text: '轮次结束' }],
    ],
    edges: [{ from: 'a', to: 'b' }, { from: 'b', to: 'c' }, { from: 'c', to: 'd' }, { from: 'd', to: 'e' }, { from: 'd', to: 'n', noArrow: true, dash: true }] },

  { key: 'fig7_sampling_training', side: 240, gapY: 120, rowGap: { 3: 200 }, clusterPad: 60,
    rows: [
      [{ id: 'a1', text: '处理目标节点' }],
      [{ id: 'a2', text: '到达门控：保存输入快照' }],
      [{ id: 'a3', text: '继续完整搜索，不跳过，\n命中则更新网络' }],
      [{ id: 'a4', text: '记录实际增益、候选增益、首次命中阶段、\n应用结果、剩余耗时，\n写入前置门控和后置门控样本' }],
      [{ id: 't1', text: '按设计划分训练集、验证集、测试集' }],
      [{ id: 't2', text: '训练树模型\n（固定轮数、负样本封顶）' }],
      [{ id: 't3', text: '验证集扫描阈值\n（增益召回率不低于98%、误剪率不高于1%）' }],
      [{ id: 't4', text: '导出树模型文件及模型清单' }],
    ],
    edges: [{ from: 'a1', to: 'a2' }, { from: 'a2', to: 'a3' }, { from: 'a3', to: 'a4' }, { from: 'a4', to: 't1', label: '样本', labelDy: 66 },
            { from: 't1', to: 't2' }, { from: 't2', to: 't3' }, { from: 't3', to: 't4' },
            { from: 'a4', to: 'a1', side: 'left', label: '下一节点', dash: true }],
    clusters: [{ nodes: ['a1', 'a2', 'a3', 'a4'], title: '采样（真实改写轮次）' }, { nodes: ['t1', 't2', 't3', 't4'], title: '训练与导出' }] },

  { key: 'fig8_online_decision', gapX: { 0: 110, '-1': 110 },
    rows: [
      [{ id: 'a', shape: 'ellipse', text: '轮次开始：\n加载树模型并校验' }],
      [{ id: 'd0', shape: 'diamond', text: '校验通过？' }, { id: 'x1', col: 1, text: '校验失败：拒绝执行剪枝\n或回退到完整重替换' }],
      [{ id: 'd1', shape: 'diamond', text: '门控调用数过少？\n（不满足成本启用条件）' }, { id: 'x2', col: 1, text: '不启用门控，\n执行完整重替换' }],
      [{ id: 'b', text: '目标节点到达后置门控' }],
      [{ id: 'd2', shape: 'diamond', text: '预热未满N_{w}次？' }, { id: 'x3', col: 1, text: '只统计中位数，\n继续完整搜索' }],
      [{ id: 'c', text: '读取37维特征，\n树模型推理得到概率' }],
      [{ id: 'y1', col: -1, text: '跳过剩余深度搜索' }, { id: 'd4', shape: 'diamond', text: '概率低于阈值？' }, { id: 'y2', col: 1, text: '执行剩余深度搜索' }],
      [{ id: 'z', text: '网络更新并输出统计' }],
    ],
    edges: [{ from: 'a', to: 'd0' }, { from: 'd0', to: 'x1', label: '否' }, { from: 'd0', to: 'd1', label: '是' },
            { from: 'd1', to: 'x2', label: '是' }, { from: 'd1', to: 'b', label: '否' }, { from: 'b', to: 'd2' }, { from: 'd2', to: 'x3', label: '是' }, { from: 'd2', to: 'c', label: '否' },
            { from: 'c', to: 'd4' }, { from: 'd4', to: 'y1', label: '是' }, { from: 'd4', to: 'y2', label: '否' }, { from: 'y1', to: 'z' }, { from: 'y2', to: 'z' }] },

  { key: 'fig9_cascade_gate', gapX: { 0: 130 },
    rows: [
      [{ id: 'a', shape: 'ellipse', text: '到达后置门控的割' }],
      [{ id: 'g1', text: '第一级：中间状态特征，\n第一级树模型判断' }],
      [{ id: 'd1', shape: 'diamond', text: '第一级判断为低收益？' }, { id: 'skip', col: 1, text: '跳过剩余深度搜索' }],
      [{ id: 'cx', text: '采集上下文特征\n（最大无扇出锥外部引用、\n侧输入扇出、主输出扇出）' }],
      [{ id: 'g2', text: '第二级：中间状态特征和上下文特征，\n第二级树模型判断' }],
      [{ id: 'd2', shape: 'diamond', text: '第二级判断为低收益？' }, { id: 'skip2', col: 1, text: '跳过剩余深度搜索' }],
      [{ id: 'run', text: '两级均判断为非低收益：\n执行剩余深度搜索' }],
    ],
    edges: [{ from: 'a', to: 'g1' }, { from: 'g1', to: 'd1' }, { from: 'd1', to: 'skip', label: '是' }, { from: 'd1', to: 'cx', label: '否' }, { from: 'cx', to: 'g2' }, { from: 'g2', to: 'd2' },
            { from: 'd2', to: 'skip2', label: '是' }, { from: 'd2', to: 'run', label: '否' }] },
];

// ---------------------------------------------------------------- 统计图 图10～图14
const CF = 42, CLH = Math.round(CF * 1.32);
const cw = (line, f) => [...line].reduce((w, ch) => w + (FL.isWide(ch) ? f : f / 2), 0);
const ROW_H = 130;
function panel(ops, p) {
  const padT = p.series.length > 1 || p.vline ? 215 : 150, padB = 125, padR = 185, LW = p.labelW || 0;
  const x0 = p.x + LW, pw = p.w - LW - padR, y0 = p.y + padT, y1 = p.y + p.h - padB;
  const n = p.series[0].values.length, rh = (y1 - y0) / n;
  const lo = Math.log10(p.min), hi = Math.log10(p.max);
  const sc = v => p.log ? x0 + (Math.log10(Math.max(v, p.min)) - lo) / (hi - lo) * pw : x0 + (v - p.min) / (p.max - p.min) * pw;
  const titleW = cw(p.title, CF) + 40;
  ops.push(FL.text(x0 + pw / 2 - titleW / 2, p.y + 72, titleW, 60, p.title, CF));            // 面板标题（以绘图区为中心）
  p.ticks.forEach(([v, lab]) => {
    const tx = Math.round(sc(v));
    ops.push({ op: 'line', pts: [[tx, y0], [tx, y1]], dash: true, thin: true });
    ops.push(FL.text(tx - 100, y1 + 14, 200, 56, lab, CF - 2));
  });
  ops.push({ op: 'line', pts: [[x0, y0 - 12], [x0, y1 + 10]] });
  ops.push({ op: 'line', pts: [[x0, y1], [x0 + pw + 10, y1]] });
  const grouped = p.series.length > 1, bh = grouped ? Math.round(rh * 0.30) : Math.round(rh * 0.58);
  p.series.forEach((sr, si) => sr.values.forEach((v, i) => {
    const yc = y0 + rh * (i + 0.5), by = grouped ? Math.round(yc + (si ? 4 : -4 - bh)) : Math.round(yc - bh / 2);
    const xa = Math.round(sc(p.zero != null ? 0 : p.min)), xb = Math.round(sc(v));
    const style = typeof sr.style === 'function' ? sr.style(v) : sr.style;
    ops.push({ op: 'rect', x: Math.min(xa, xb), y: by, w: Math.max(Math.abs(xb - xa), 3), h: bh, fill: style === 'solid' ? 'black' : 'white', thin: true });
    const lab = p.fmt(v), lw = cw(lab, CF - 4), lx = Math.max(xa, xb) + 10, ly = Math.round(by + bh / 2 - (CF - 4) / 2);
    ops.push({ op: 'fill', x: lx - 4, y: ly - 3, w: lw + 14, h: CF + 2 });                 // 白底遮住网格线，避免虚线穿过数字
    ops.push(FL.text(lx - 2, ly, lw + 10, CF - 4 + 4, lab, CF - 4, 'l'));
  }));
  if (p.labels) p.labels.forEach((lab, i) => { const yc = y0 + rh * (i + 0.5); ops.push(FL.text(p.x, yc - CLH / 2 - 4, LW - 26, CLH + 8, lab, CF, 'r')); });
  if (grouped) p.series.forEach((sr, si) => {                                                   // 图例：空心=未剪枝，实心=剪枝
    const lx = x0 + 24 + si * 330, ly = p.y + 160;
    ops.push({ op: 'rect', x: lx, y: ly, w: 64, h: 34, fill: sr.style === 'solid' ? 'black' : 'white', thin: true });
    ops.push(FL.text(lx + 80, ly - 6, 230, 46, sr.name, CF - 4, 'l'));
  });
  if (p.vline) {
    const tx = Math.round(sc(p.vline));
    ops.push({ op: 'line', pts: [[tx, y0], [tx, y1]], thin: true });
    const w = cw(p.vlineLabel, CF - 4) + 20;
    ops.push({ op: 'fill', x: tx - w / 2, y: p.y + 150, w, h: 50 });
    ops.push(FL.text(tx - w / 2, p.y + 146, w, 58, p.vlineLabel, CF - 4));
  }
}
function chart(key, title, panels, note) {
  const ops = [FL.text(0, 16, 1950, 64, title, CF + 6)];
  const nl = note ? note.split('\n').length : 0, noteH = nl ? 58 * nl + 26 : 16;
  const H = 95 + ROW_H * 13 + 215 + 125 + noteH;
  panels.forEach(p => panel(ops, { ...p, y: 95, h: H - 95 - noteH }));
  if (note) ops.push(FL.text(36, H - noteH + 6, 1900, 58 * nl, note, CF - 6, 'l'));
  return { key, width: 1950, height: H, ops };
}
function pruneChart(K) {
  const rows = S.prune['K' + K].slice().sort((a, b) => a.prunePct - b.prunePct).map(r => ({ d: short(r.design), pct: r.prunePct, applied: r.applied, passS: r.passS }));
  const labs = rows.map(r => r.d), one = v => [{ style: 'solid', values: rows.map(v) }];
  return chart('fig_prune_k' + K, `割叶数上限为${K}（新增节点数上限为2）时13个设计的剪枝统计`, [
    { x: 30, w: 1030, labelW: 520, title: '（a）剪枝率（%）', labels: labs, series: one(r => r.pct), ticks: [0, 20, 40, 60, 80, 100].map(v => [v, String(v)]), min: 0, max: 100, fmt: v => v.toFixed(2) + '%' },
    { x: 1060, w: 455, title: '（b）应用替换数', series: one(r => r.applied), ticks: [[1, '1'], [10, '10'], [100, '100'], [1000, '1000'], [10000, '10000']], min: 1, max: 100000, log: true, fmt: fmtInt },
    { x: 1515, w: 455, title: '（c）轮次耗时（秒）', series: one(r => r.passS), ticks: [[0.1, '0.1'], [0.5, '0.5'], [1, '1'], [5, '5']], min: 0.05, max: 5, log: true, fmt: v => v.toFixed(2) },
  ], '注：各设计按剪枝率从小到大排列；（b）（c）的横轴为对数坐标；轮次耗时为启用剪枝后的耗时。');
}
function rtChart(K) {
  const rows = S['rtK' + K].rows, labs = rows.map(r => r.design + (r.dagger ? '†' : ''));
  return chart('fig_rt_k' + K, `割叶数上限为${K}（新增节点数上限为2）的重替换轮次中13个设计的运行时间对比`, [
    { x: 30, w: 1230, labelW: 540, title: '（a）轮次耗时（秒）', labels: labs,
      series: [{ name: '未剪枝', style: 'hollow', values: rows.map(r => r.nocutS) }, { name: '剪枝', style: 'solid', values: rows.map(r => r.cutS) }],
      ticks: [[0.1, '0.1'], [0.5, '0.5'], [1, '1'], [5, '5'], [10, '10']], min: 0.05, max: 10, log: true, fmt: num },
    { x: 1260, w: 690, title: '（b）加速比（未剪枝耗时/剪枝耗时）', series: [{ style: 'solid', values: rows.map(r => r.speedup) }],
      ticks: [0, 5, 10, 15, 20].map(v => [v, String(v)]), min: 0, max: 20, fmt: v => num(v) + '倍', vline: S['rtK' + K].medianSpeedup, vlineLabel: `中位数 ${num(S['rtK' + K].medianSpeedup)}倍` },
  ], '注：各设计按未剪枝耗时从大到小排列；（a）的横轴为对数坐标。\n†表示该设计的未剪枝数据取自运行原始重替换算子的流程，仅供参考。');
}
function areaChart() {
  const rows = S.area.rows.slice().sort((a, b) => b.nocut - a.nocut), labs = rows.map(a => a.design);
  return chart('fig_area', '13个设计剪枝前后的面积对比', [
    { x: 30, w: 1230, labelW: 540, title: '（a）面积（平方微米）', labels: labs,
      series: [{ name: '未剪枝', style: 'hollow', values: rows.map(a => a.nocut) }, { name: '剪枝', style: 'solid', values: rows.map(a => a.cut) }],
      ticks: [[1000, '1000'], [2000, '2000'], [5000, '5000'], [10000, '10000'], [20000, '20000']], min: 1000, max: 30000, log: true, fmt: num },
    { x: 1260, w: 690, title: '（b）面积相对变化（%）', series: [{ style: v => v > 0 ? 'solid' : 'hollow', values: rows.map(a => a.delta) }],
      ticks: [[-2, MINUS + '2'], [0, '0'], [5, '5'], [10, '10'], [15, '15']], min: -2, max: 16, zero: 0,
      fmt: v => (v > 0 ? '+' : v < 0 ? MINUS : '') + Math.abs(v).toFixed(2) + '%' },
  ], '注：各设计按未剪枝面积从大到小排列；（a）的横轴为对数坐标。\n（b）中实心条表示面积增加，空心条表示面积减少。');
}

// ---------------------------------------------------------------- 生成 dot 源文件（供 Graphviz 重新出图）
function toDot(spec) {
  const q = s => FL.plain(s).replace(/\n/g, '\\n').replace(/"/g, '\\"');
  const attrs = a => Object.keys(a).length ? ' [' + Object.entries(a).map(([k, v]) => k === 'label' ? `${k}="${v}"` : `${k}=${v}`).join(', ') + ']' : '';
  const stmts = (spec.clusters || []).map((c, i) => `  subgraph cluster_${i} { label="${q(c.title)}"; ${c.nodes.join('; ')}; }`);
  spec.rows.flat().forEach(n => stmts.push(`  ${n.id}${attrs({ label: q(n.text), ...(n.shape ? { shape: n.shape } : {}), ...(n.dash ? { style: 'dashed' } : {}) })};`));
  spec.edges.forEach(e => stmts.push(`  ${e.from} -> ${e.to}${attrs({ ...(e.label ? { label: q(e.label) } : {}), ...(e.dash ? { style: 'dashed' } : {}), ...(e.noArrow ? { arrowhead: 'none' } : {}), ...((e.side || e.kind === 'bus') ? { constraint: 'false' } : {}) })};`));
  return ['digraph G {',
    '  graph [rankdir=TB bgcolor=white pad=0.12 nodesep=0.30 ranksep=0.26 splines=true fontname="Noto Serif CJK SC"];',
    '  node [shape=box style=filled fillcolor=white color=black fontcolor=black fontname="Noto Serif CJK SC" fontsize=13 penwidth=1.1];',
    '  edge [color=black fontcolor=black fontname="Noto Serif CJK SC" fontsize=11 penwidth=1.0 arrowsize=0.65];',
    ...stmts, '}', ''].join('\n');
}

// ---------------------------------------------------------------- PNG 解码与像素检查
function decodePNG(buf) {
  let p = 8, w, h, ct; const idat = [];
  while (p < buf.length) {
    const len = buf.readUInt32BE(p), type = buf.toString('ascii', p + 4, p + 8), data = buf.slice(p + 8, p + 8 + len);
    if (type === 'IHDR') { w = data.readUInt32BE(0); h = data.readUInt32BE(4); if (data[8] !== 8 || data[12] !== 0) throw new Error('不支持的 PNG 格式'); ct = data[9]; }
    else if (type === 'IDAT') idat.push(data);
    p += 12 + len;
  }
  const bpp = ct === 6 ? 4 : ct === 2 ? 3 : 0;
  if (!bpp) throw new Error('不支持的颜色类型 ' + ct);
  const raw = zlib.inflateSync(Buffer.concat(idat)), stride = w * bpp, out = Buffer.alloc(h * stride);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (stride + 1)];
    for (let x = 0; x < stride; x++) {
      const v = raw[y * (stride + 1) + 1 + x], a = x >= bpp ? out[y * stride + x - bpp] : 0, b = y ? out[(y - 1) * stride + x] : 0, c = x >= bpp && y ? out[(y - 1) * stride + x - bpp] : 0;
      let r;
      if (f === 0) r = v; else if (f === 1) r = v + a; else if (f === 2) r = v + b; else if (f === 3) r = v + ((a + b) >> 1);
      else { const pa = Math.abs(b - c), pb = Math.abs(a - c), pc = Math.abs(a + b - 2 * c); r = v + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c); }
      out[y * stride + x] = r & 255;
    }
  }
  return { w, h, bpp, data: out };
}
function darkCount(img, x, y, w, h) {
  const x0 = Math.max(0, Math.round(x)), y0 = Math.max(0, Math.round(y)), x1 = Math.min(img.w, Math.round(x + w)), y1 = Math.min(img.h, Math.round(y + h));
  let n = 0;
  for (let yy = y0; yy < y1; yy++) for (let xx = x0; xx < x1; xx++) { const i = yy * img.w * img.bpp + xx * img.bpp; if (img.data[i] < 110 && img.data[i + 1] < 110 && img.data[i + 2] < 110) n++; }
  return n;
}
function inkExtent(img, x, y, w, h) {               // 矩形内墨迹的首行和末行
  const x0 = Math.max(0, Math.round(x)), y0 = Math.max(0, Math.round(y)), x1 = Math.min(img.w, Math.round(x + w)), y1 = Math.min(img.h, Math.round(y + h));
  let a = -1, b = -1;
  for (let yy = y0; yy < y1; yy++) for (let xx = x0; xx < x1; xx++) {
    const i = yy * img.w * img.bpp + xx * img.bpp;
    if (img.data[i] < 110 && img.data[i + 1] < 110 && img.data[i + 2] < 110) { if (a < 0) a = yy; b = yy; }
  }
  return [a, b];
}
function checkImage(img, fig, problems) {
  const frame = darkCount(img, 0, 0, img.w, 3) + darkCount(img, 0, img.h - 3, img.w, 3) + darkCount(img, 0, 0, 3, img.h) + darkCount(img, img.w - 3, 0, 3, img.h);
  if (frame) problems.push(`${fig.key}: 画布边缘有墨迹（内容可能被裁切）`);
  let x0 = img.w, y0 = img.h, x1 = 0, y1 = 0;
  for (let y = 0; y < img.h; y++) for (let x = 0; x < img.w; x++) { const i = y * img.w * img.bpp + x * img.bpp; if (img.data[i] < 110) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
  fig.ops.filter(o => o.op === 'text').forEach(o => {
    const t = String(o.text), lines = t.split('\n').length;
    const box = o.tw ? [o.tx, o.ty, o.tw, o.th] : [o.x, o.y, o.w, o.h];
    if (o.dia) { box[0] += box[2] * 0.32; box[2] *= 0.36; }
    if (darkCount(img, o.x, o.y, o.w, o.h) < 10) problems.push(`${fig.key}: 文字“${t.slice(0, 16)}”处没有墨迹`);
    else {                                                                        // 墨迹的高度不应超过行数对应的高度，否则说明被折行
      const [a, b] = inkExtent(img, box[0] + 3, box[1], box[2] - 6, box[3]);
      if (b - a > lines * o.size * 1.3 + 10) problems.push(`${fig.key}: 文字“${t.slice(0, 16)}”被折行（墨迹高 ${b - a} 像素，${lines} 行字号 ${o.size}）`);
    }
  });
  return [x0, y0, x1, y1];
}

// ---------------------------------------------------------------- 主流程
if (require.main === module) {
  const problems = [];
  const flows = FLOWS.map(FL.buildFlow);
  flows.forEach(f => FL.checkFlow(f, problems));
  const figures = flows.map(FL.emitFlow).concat([pruneChart(12), pruneChart(9), rtChart(12), rtChart(9), areaChart()]);
  if (problems.length) { console.log('几何检查发现 ' + problems.length + ' 个问题：'); problems.forEach(p => console.log('  - ' + p)); process.exit(1); }
  console.log('几何检查通过：' + flows.length + ' 张流程图的连线和标注均无遮挡');
  fs.mkdirSync(WORK, { recursive: true }); fs.mkdirSync(OUT_DIR, { recursive: true }); fs.mkdirSync(path.join(OUT_DIR, 'dot'), { recursive: true });
  fs.writeFileSync(path.join(WORK, 'ops.json'), JSON.stringify({ font: '宋体', figures }));
  FLOWS.forEach(s => fs.writeFileSync(path.join(OUT_DIR, 'dot', s.key + '.dot'), toDot(s)));
  const ps1 = path.join(__dirname, 'draw.ps1');
  const drawn = execFileSync('powershell.exe', ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps1, '-Spec', path.join(WORK, 'ops.json'), '-OutDir', OUT_DIR], { stdio: ['ignore', 'pipe', 'pipe'] }).toString('utf8');
  console.log('PowerShell 已绘制 ' + (drawn.match(/OK /g) || []).length + ' 张图');
  const manifest = {};
  figures.forEach(fig => {
    const img = decodePNG(fs.readFileSync(path.join(OUT_DIR, fig.key + '.png')));
    if (img.w !== fig.width || img.h !== fig.height) problems.push(`${fig.key}: 图片尺寸 ${img.w}x${img.h} 与预期 ${fig.width}x${fig.height} 不符`);
    const bb = checkImage(img, fig, problems);
    const scale = Math.min(6.2 / (img.w / DPI), 8.2 / (img.h / DPI), 1);
    const fontPx = (fig.ops.find(o => o.op === 'text' && o.size >= 46) || { size: CF }).size;
    manifest[fig.key] = { file: fig.key + '.png', dpi: DPI, width: img.w, height: img.h };
    console.log(`  ${fig.key.padEnd(28)} ${img.w}x${img.h}  墨迹范围 x:${bb[0]}~${bb[2]} y:${bb[1]}~${bb[3]}  Word 中缩放 ${scale.toFixed(2)}，正文字号约 ${(fontPx * scale * 72 / DPI).toFixed(1)} 磅`);
  });
  if (problems.length) { console.log('像素检查发现 ' + problems.length + ' 个问题：'); problems.forEach(p => console.log('  - ' + p)); process.exit(1); }
  fs.writeFileSync(path.join(OUT_DIR, 'manifest.json'), JSON.stringify(manifest, null, 1));
  console.log('像素检查通过；已写入 ' + path.join(OUT_DIR, 'manifest.json'));
}
module.exports = { FLOWS, toDot, decodePNG };
