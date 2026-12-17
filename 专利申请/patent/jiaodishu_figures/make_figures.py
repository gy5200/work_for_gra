#!/usr/bin/env python3
"""Draw the black-and-white figures of the resub ML disclosure (Graphviz, stdlib only).

Usage: python3 make_figures.py            # writes fig*.png next to this script
       python3 make_figures.py --out DIR
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

# Song-style CJK font, closest to the SimSun look of the template figures.
FONT = "Noto Serif CJK SC"

GRAPH = f'bgcolor=white pad=0.12 nodesep=0.30 ranksep=0.26 splines=true fontname="{FONT}"'
NODE = (
    f'shape=box style=filled fillcolor=white color=black fontcolor=black '
    f'fontname="{FONT}" fontsize=13 penwidth=1.1 margin="0.12,0.055"'
)
EDGE = f'color=black fontcolor=black fontname="{FONT}" fontsize=11 penwidth=1.0 arrowsize=0.65'

TERM = "shape=ellipse"
DEC = 'shape=diamond margin="0.02,0.02"'
GATE = 'fillcolor="#DDDDDD" penwidth=2.2'
NOTE = 'style="dashed,filled" penwidth=0.9 fontsize=12'
CLUSTER = f'style=solid penwidth=1.0 color="#707070" fontsize=13 margin=10'


def header(rankdir: str, ranksep: float = 0.26) -> str:
    return (
        f'  graph [rankdir={rankdir} {GRAPH.replace("ranksep=0.26", f"ranksep={ranksep}")}];\n'
        f'  node [{NODE}];\n  edge [{EDGE}];\n'
    )


def fig1() -> str:
    """Prior art: per-cut evaluation ladder of a resubstitution operator."""
    return f"""digraph G {{
{header('TB')}  n1 [label="生成重汇聚割"];
  n2 [label="计算最大无扇出锥（MFFC）"];
  n3 [label="收集除子（除子数超上限则不处理该割）"];
  n4 [label="真值表仿真（2^K 个输入模式）"];
  subgraph cluster_shallow {{
    {CLUSTER} label="浅层搜索（开销小、成功率高）";
    s0 [label="常量检查、等价除子检查（Divs0）"];
    s1 [label="单除子分类（DivsS）"];
    s2 [label="单节点替换搜索（Divs1）"];
    s0 -> s1 -> s2;
  }}
  subgraph cluster_deep {{
    {CLUSTER} label="深度搜索（主要耗时，浅层未命中才进入）";
    s3 [label="三输入组合搜索（Divs12）"];
    s4 [label="二层除子推导（DivsD）"];
    s5 [label="双节点替换搜索（Divs2）"];
    s6 [label="三节点替换搜索（Divs3）"];
    s3 -> s4 -> s5 -> s6;
  }}
  e2 [label="全部未命中：网络不变"];
  u [label="任一阶段命中：\n用替换图更新网络"];
  n1 -> n2 -> n3 -> n4 -> s0;
  s2 -> s3;
  s6 -> e2;
  s1 -> u [style=invis];
  s0 -> u [constraint=false];
  s2 -> u [constraint=false];
  s3 -> u [constraint=false];
  s5 -> u [constraint=false];
  s6 -> u [constraint=false];
}}
"""


def fig2() -> str:
    """Prior art: decision point of existing ML pruning."""
    return f"""digraph G {{
{header('TB')}  a [label="遍历与或非图的目标节点" {TERM}];
  f [label="采集上下文特征\n（最大无扇出锥外部引用、传递扇出遍历等）"];
  m [label="机器学习模型一次性评分"];
  d [{DEC} label="评分低于阈值？"];
  e [label="跳过该节点的全部搜索"];
  g [label="执行完整搜索阶梯"];
  h [label="更新网络"];
  k [label="下一节点"];
  n [label="决策点在搜索之前，上下文特征采集开销大" {NOTE}];
  a -> f -> m -> d;
  d -> e [label="是"];
  d -> g [label="否"];
  e -> k;
  g -> h -> k;
  f -> n [style=dashed arrowhead=none];
  {{rank=same; e; g;}}
}}
"""


def fig3() -> str:
    """Overall flow of the online pruning method."""
    return f"""digraph G {{
{header('TB', 0.22)}  s1 [label="S1：获取待优化的与或非图" {TERM}];
  s2 [label="S2：对目标节点执行重替换搜索的前序阶段\n（割生成、最大无扇出锥计算、除子收集、真值表仿真、\n常量和等价除子检查、单除子分类、单节点替换搜索）"];
  d1 [{DEC} label="浅层搜索命中？"];
  s3 [label="S3：进入后置门控，采集已算出的中间状态特征，\n用前 N 个门控调用的统计量因果归一化"];
  s5 [label="S4：轻量树模型输出剩余深度搜索\n产生正的实际节点增益的概率"];
  d2 [{DEC} label="低于阈值且满足\n成本启用条件？"];
  skip [label="跳过剩余深度搜索"];
  s7 [label="S5：执行多节点组合深度搜索"];
  s8 [label="S6：对替换图更新网络，处理下一个节点"];
  s9 [label="输出功能等价的优化网表" {TERM}];
  s1 -> s2 -> d1;
  d1 -> s8 [label="是"];
  d1 -> s3 [label="否"];
  s3 -> s5 -> d2;
  d2 -> skip [label="是"];
  d2 -> s7 [label="否"];
  skip -> s8;
  s7 -> s8;
  s8 -> s9;
  {{rank=same; skip; s7;}}
}}
"""


def fig4() -> str:
    """System architecture: offline training and online pruning."""
    return f"""digraph G {{
{header('TB')}  subgraph cluster_off {{
    {CLUSTER} label="离线训练子系统";
    o1 [label="采样模块（真实改写遍历）"];
    o2 [label="标签生成模块"];
    o3 [label="训练模块"];
    o4 [label="阈值选择模块"];
    o5 [label="模型导出模块"];
    o1 -> o2 -> o3 -> o4 -> o5;
  }}
  mf [label="树模型文件及模型清单"];
  subgraph cluster_on {{
    {CLUSTER} label="在线剪枝子系统";
    net_in [label="待优化的与或非图" {TERM}];
    r1 [label="重替换搜索模块"];
    r2 [label="特征提取与在线归一化模块"];
    r4 [label="树模型推理与剪枝控制模块"];
    r6 [label="网络更新模块"];
    net_out [label="优化网表" {TERM}];
    net_in -> r1 -> r2 -> r4 -> r6 -> net_out;
    r4 -> r1 [label="剪枝指令" constraint=false];
  }}
  o5 -> mf [label="导出"];
  mf -> r4 [label="加载校验"];
}}
"""


def fig5() -> str:
    """Late gate position and where its features come from."""
    return f"""digraph G {{
{header('TB')}  subgraph cluster_shallow {{
    {CLUSTER} label="浅层搜索（已完成，不因剪枝而丢失）";
    n1 [label="割生成、最大无扇出锥计算、除子收集、\n真值表仿真、常量和等价除子检查"];
    s1 [label="单除子分类（DivsS）"];
    s2 [label="单节点替换搜索（Divs1）"];
    n1 -> s1 -> s2;
  }}
  gate [label="后置门控：读取已算出的中间状态并构造 37 维特征\n（割叶数、最大无扇出锥大小、除子数量、正单边桶/负单边桶/双边桶大小、\n目标节点层级、要求层级、层级裕量、真值表置位数；含比值、对数、\n预热归一化特征），概率低于阈值时跳过剩余深度搜索" {GATE}];
  subgraph cluster_deep {{
    {CLUSTER} label="剩余深度搜索（主要耗时）";
    s3 [label="三输入组合搜索（Divs12）"];
    s4 [label="二层除子推导（DivsD）"];
    s5 [label="双节点替换搜索（Divs2）"];
    s6 [label="三节点替换搜索（Divs3）"];
    s3 -> s4 -> s5 -> s6;
  }}
  e2 [label="未命中：网络不变；命中：更新网络"];
  s2 -> gate [label="未命中"];
  gate -> s3 [label="概率不低于阈值"];
  s6 -> e2;
}}
"""


def fig6() -> str:
    """Causal warm-up normalisation timeline."""
    return f"""digraph G {{
{header('TB')}  a [label="遍历开始，预热计数清零" {TERM}];
  b [label="第 1 至 N 个门控调用：只采集 10 个原始量，\\n不剪枝，继续完整搜索"];
  c [label="第 N 个调用结束后：计算并冻结各原始量的中位数"];
  d [label="后续门控调用：按中位数归一化，参与剪枝判断"];
  e [label="遍历结束" {TERM}];
  n [label="归一化基准只来自当前设计中当前调用之前的样本，\\n不使用未来样本、全设计分位数或测试设计标签" {NOTE}];
  a -> b -> c -> d -> e;
  d -> n [style=dashed arrowhead=none];
}}
"""


def fig7() -> str:
    """Sampling in a real mutating pass, then training and export."""
    return f"""digraph G {{
{header('TB', 0.22)}  subgraph cluster_s {{
    {CLUSTER} label="采样（真实改写遍历）";
    a1 [label="处理目标节点"];
    a2 [label="到达门控：保存输入快照"];
    a3 [label="继续完整搜索，不跳过，命中则更新网络"];
    a4 [label="记录实际增益、候选增益、首次命中阶段、\\n应用结果、剩余耗时，写入前置门控和后置门控样本"];
    a1 -> a2 -> a3 -> a4;
    a4 -> a1 [label="下一节点" constraint=false style=dashed];
  }}
  subgraph cluster_t {{
    {CLUSTER} label="训练与导出";
    t1 [label="按设计划分训练集、验证集、测试集"];
    t2 [label="训练轻量树模型（固定轮数、负样本封顶）"];
    t3 [label="验证集扫描阈值（增益召回率不低于 98%、误剪率不高于 1%）"];
    t4 [label="导出树模型文件及模型清单"];
    t1 -> t2 -> t3 -> t4;
  }}
  a4 -> t1 [label="样本"];
}}
"""


def fig8() -> str:
    """Online inference and pruning decision."""
    return f"""digraph G {{
{header('TB')}  a [label="遍历开始：加载树模型并校验" {TERM}];
  d0 [{DEC} label="校验通过？"];
  x1 [label="拒绝执行或回退\n到完整重替换"];
  d1 [{DEC} label="调用数过少？"];
  x2 [label="不启用门控，执行\n完整重替换（小遍历旁路）"];
  b [label="目标节点到达后置门控"];
  d2 [{DEC} label="预热未满 N 次？"];
  x3 [label="采集中位数，\n继续完整搜索"];
  c [label="提取 37 维特征，树模型推理得到概率"];
  d4 [{DEC} label="概率低于阈值？"];
  y1 [label="跳过剩余深度搜索"];
  y2 [label="执行剩余深度搜索"];
  z [label="网络更新并输出统计"];
  a -> d0;
  d0 -> x1 [label="否"];
  d0 -> d1 [label="是"];
  d1 -> x2 [label="是"];
  d1 -> b [label="否"];
  b -> d2;
  d2 -> x3 [label="是"];
  d2 -> c [label="否"];
  c -> d4;
  d4 -> y1 [label="是"];
  d4 -> y2 [label="否"];
  y1 -> z;
  y2 -> z;
  {{rank=same; d0; x1;}}
  {{rank=same; d1; x2;}}
  {{rank=same; d2; x3;}}
  {{rank=same; y1; y2;}}
}}
"""


def fig9() -> str:
    """Cascaded gate."""
    return f"""digraph G {{
{header('TB')}  a [label="到达后置门控的割"];
  g1 [label="第一级：免费中间状态特征，模型 D"];
  d1 [{DEC} label="低收益？"];
  run [label="执行剩余深度搜索"];
  cx [label="采集上下文特征（最大无扇出锥外部引用、\\n侧输入扇出、主输出扇出）"];
  g2 [label="第二级：上下文特征，模型 C"];
  d2 [{DEC} label="低收益？"];
  skip [label="跳过剩余深度搜索"];
  a -> g1 -> d1;
  d1 -> run [label="否  "];
  d1 -> cx [label="是  "];
  cx -> g2 -> d2;
  d2 -> run [label="否  "];
  d2 -> skip [label="是  "];
  {{rank=same; d1; run;}}
  {{rank=same; d2; skip;}}
}}
"""


FIGURES = [
    ("fig1_prior_resub_pipeline", fig1),
    ("fig2_prior_ml_decision", fig2),
    ("fig3_method_flow", fig3),
    ("fig4_system_architecture", fig4),
    ("fig5_late_gate_position", fig5),
    ("fig6_warmup_normalization", fig6),
    ("fig7_sampling_training", fig7),
    ("fig8_online_decision", fig8),
    ("fig9_cascade_gate", fig9),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--dpi", type=int, default=220)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, fn in FIGURES:
        dot = args.out / f"{name}.dot"
        png = args.out / f"{name}.png"
        dot.write_text(fn(), encoding="utf-8")
        proc = subprocess.run(
            ["dot", "-Tpng", f"-Gdpi={args.dpi}", str(dot), "-o", str(png)],
            capture_output=True, text=True,
        )
        if proc.returncode != 0 or proc.stderr.strip():
            failed += 1
            print(f"[FAIL] {name}: {proc.stderr.strip()}", file=sys.stderr)
        else:
            print(f"[OK]   {png.name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
