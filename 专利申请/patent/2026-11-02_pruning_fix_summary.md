# Resub 剪枝模型：结论摘要（2026-11-02）

> 本文是复核结论的摘要版。完整推导、全部实验表格、落地清单和不确定性列表见
> [2026-11-02_pruning_efficiency_fix.md](2026-11-02_pruning_efficiency_fix.md)，
> 可复现脚本在 [exp/](exp)。
>
> 被复核的文档：`2026-11-02_resub_ml_progress.md`、`training_plan.md`、
> `yosys/abc/resub_ml.md`、`yosys/abc/resub_ml_apply.md`、
> `yosys/abc/2025_10_25_resub_idea.md`。

## 一句话结论

**问题不在模型判别力，在 gate 的特征提取开销。**
现有 27 维 gate 把 88% 的 gate 后搜索时间剪掉了，但 25 µs/call 的开销
比全部可省时间还多，净收益是负的。只用「late gate 当场已经算好的免费特征」
重训，开销降到 ~2 µs/call，净收益从 **−14.6 s 翻到 +23.3 s**，
gain_recall 反而更高（99.7% vs 93.7%）。

## 根因：离线复算了 i10 A/B 为什么是负的

在 10 个 unseen 设计上做 leave-one-design-out，gate 实际会被调用的样本取
`deep_ran=1`（1,748,960 次调用，gate 后搜索时间合计 32.91 s）：

```text
今天这套 gate：开销 = 1,748,960 × 25 µs = 43.72 s
              剪掉 = 29.10 s
              净值 = −14.63 s     10 个设计里 6 个净亏损，minsoc 一个亏 16.5 s
```

模型本身是够用的（skip 97.2%、pooled gain_recall 93.7%），是开销把收益全吃了。
这正是 `resub_ml_apply.md §9.3` 里 i10 K12 −4%、K9 +5%（变慢）的离线解释。
注意 gate 调用越多的大设计亏得越狠，跟「大设计收益大」的直觉相反。

## 解法：把 gate 特征砍到「免费层」

按「late gate 当场是否已经有这个值」把特征分三层做消融：

```text
tier0 免费：nLeaves nMffc nDivs divs_overflow root_fanout_count root_level
            required_level level_slack divs_up divs_un divs_binate root_tt_popcount
tier1 便宜：mffc_ext_refs mffc_side_inputs side_input_fanout_sum root_po_fanout_count
tier2 昂贵：tfo_node_count tfo_po_count tfo_max_depth tfo_truncated（≤128 节点 BFS）
```

**TFO 特征贡献为零**：加上它 AUC 从 0.9557 掉到 0.9480，逐设计最优阈值下的
可省时间上限 71.0% / 73.3% / 71.7% 基本不动。也就是说最贵的那块可以直接删。

| 配置 | µs/call | skip | pooled gainR | fp | 可省时间 | worst 设计 gainR | 净收益 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A 今天 21 维原始特征 | 25.0 | 97.2% | 93.72% | 4.96% | 88.4% | 41.7% | **−14.63 s** |
| C 去掉 TFO（tier0+1） | 4.0 | 97.4% | 97.20% | 1.98% | 89.7% | 61.5% | +22.54 s |
| **D 只用 tier0 免费特征** | **2.0** | 87.9% | **99.72%** | **0.20%** | 81.5% | **77.8%** | **+23.32 s** |
| **E 级联 D→C** | ~2.5 | 97.5% | 97.20% | 1.98% | **90.0%** | 61.5% | **+25.26 s** |

- 验收线要 gain_recall ≥98% 就选 **D**，要 ≥95% 就选 **E**；两种都比今天好 38–40 s。
- mem_ctrl 的 gain_recall 从 41.7% 变成 98.6%。两者排序能力差不多
  （AUC 0.871 vs 0.877），差别在阈值落点：A 剪了 92.3%（过头），D 只剪 46.8%。
  **失败模式从「剪过头丢 gain」变成「剪太少省不到时间」**——丢 gain 是 QoR 损失，
  省不到时间只是没赚，方向对了。
- 仍然净亏的只有 3 个 <500 gate 调用的小设计（i2c / priority / uart2bus），
  所以还要加一条「小 pass 不启用 gate」。

## 另外三件值得知道的事

### 1. 尺度归一化特征有效，而且可部署

跨设计失效的直接原因在数据里看得见：`nDivs` 的设计间中位数从 4（hyp）到 138（aes），
`level_slack` 从 0 到 845，`root_level` 从 2 到 2490，`side_input_fanout_sum`
从 60（i10）到 3.6 万（minsoc）。绝对量纲特征上的分裂点在别的设计上落在错误区间。

加比值/对数 + 设计级归一化后（都能从现有 CSV 离线重算，不需要重采样）：

| 设计 | 原特征 AP | 归一化后 AP |
|---|---:|---:|
| epfl_rc_mem_ctrl | 0.038 | 0.087 |
| opencores_vga_lcd | 0.094 | **0.477** |
| opencores_minsoc（lift） | 1066× | 2480× |
| 10 折 AP 均值 | 0.209 | **0.251** |

可部署版本用 warmup 中位数（前 N 个 cut 只收统计不剪枝），
不需要全设计分位数那种拿不到未来行的算法。

### 2. 「per-design 阈值校准」建议从路线图上删掉

`progress.md §7` 把它列为下一步第 2 项。四种做法逐一验证，**全部不成立**：

1. **先验（label-shift）校正 —— 有害。** 用 SLD-EM 从无标签分数分布估每个设计的
   正样本率，`corr(log π_em, log π_true) = 0.956`，说明分数分布本身就跟着基率走，
   模型已经隐式带了基率信息。再按先验 rescale odds 等于重复校正，
   pooled gain_recall 从 97.3% 掉到 68.0%（真实先验）/ 38.3%（EM 先验）。
2. **在线 ε-探索控制器 —— 信息量不够。** ε=2% 探索被剪的 cut、反推 false_prune
   并调阈值：pooled gain_recall 91.1%、可省时间 34.6%（对照组 98.5% / 87.7%）。
   单设计只有 6–669 个正样本，要控 1% 的约束，统计上需要 ~3/ε 的分辨力；
   minsoc 探索到 1 个正样本就会把阈值打到地板。
3. **逐设计分位下限（floor）—— 无效**（可省时间 75.7% → 76.1%，在噪声内）。
4. **逐设计分位上限（cap）—— 有害**（cap=0.85 时可省时间 75.7% → 59.0%，
   因为全部收益都来自 minsoc 那种「99% 都能剪」的设计）。

另外两个也建议放弃：**设计均衡样本加权**（AP 0.229 → 0.196，每设计 80k
负样本封顶已经完成了均衡）；**按 P/E[remainder] 的价值排序**（理论最优剪枝顺序，
实测只多 1.9 个百分点，还要额外训一个成本模型，放 P2）。

**结论：保留单一全局概率阈值**，它在 unseen 设计上已经能同时给出
minsoc 97.8% 和 aes 74–81% 的合理 skip。要修的是排序质量和开销，不是阈值。

### 3. 顺手发现第二个 bug：早停必须去掉

`early_stopping(40)` + `metric=average_precision` 在 0.08% 基率下 valid AP 噪声极大，
`best_iteration` 在不同随机种子间从 **2 跳到 365**，直接把 10 折里的 2 折模型掐死：

```text
fold                 seed  trees   threshold   skip   gainR   可省时间
opencores_minsoc        1     55    3.37e-04  49.8%  100.0%   1.1%
opencores_minsoc        2    180    2.13e-05  80.8%  100.0%  53.1%
opencores_minsoc        3     49    3.49e-04  49.3%  100.0%   0.9%
opencores_tiny_aes_192  2      2    2.42e-03   5.0%  100.0%   7.8%   <- 死模型
opencores_tiny_aes_192  3      2    2.42e-03   0.0%  100.0%   0.0%   <- 死模型
```

**阈值选择规则不是原因**：另外实现了「按设计取最坏情况」的稳健阈值
（robust = min over train designs），结果与 pooled 阈值几乎完全一致
（3.37e-04 vs 3.35e-04），所以 `training_plan.md §9` 的扫描方式不用改。

修法：固定轮数不早停（250 轮）、`min_data_in_leaf` 回到 1000、
3–5 个种子 bagging 平均（顺带免费送一个「模型分歧度」信号，可当 OOD 检测用：
分歧大 = 该 cut 落在训练覆盖外 → 不剪）。本文所有最终数字都已按此重跑。

## 评估口径的三处修正

之前的结论被这三个口径问题放大了：

1. **评估样本必须是 `deep_ran=1`。** `abcResub.c:2005` 的
   `nSteps==1 || nMffc==2` 提前 return 在 late gate **之前**，
   所以 late CSV 里 6.8%（130,109/1,915,135）的行部署时根本不会调用 gate，
   且它们的 `remainder` 恒为 0。算进 skip 率会虚高。
2. **AP 不能跨设计比较。** AP 含基率：minsoc AP=0.037 但 lift=1066×、AUC=0.999；
   i2c AP=0.150 而 lift 只有 6×。跨设计要报 AUC / lift / 成本加权的可省时间。
3. **必须报净秒数**（省下的 remainder − gate 开销），这是唯一能预测 A/B 结果的指标。
   只看 skip/recall 看不出 A 配置是净亏损。

## 数据侧：排序质量剩下的唯一大杠杆

`k12_n2_late` 全组只有 **1,521 个正样本 / 27 个设计**，其中 **87% 来自
tiny_aes 三个变体**；正样本 ≥6 的设计只有 10 个；EPFL arithmetic 那 8 个设计
正样本合计 5 个。设计间正样本率差 1800 倍（minsoc 0.003% ↔ priority 5.6%）。

所以扩数据要按「正样本产出率」筛，不是按设计数量铺：

1. **先筛后采**：对候选corpus 先跑便宜的 `resub -K 12 -N 2`，统计 `actual_gain>0`
   数量，只对产出率高的设计做完整采样。i10 在 late gate 的正样本率是 6.6%，
   879 个 gate call 就产 ~58 个正样本 —— 比 minsoc 130 万行产 45 个高 1000 倍/行。
2. **同一设计多采样点**：flow 里 resub 前后各有 rewrite/refactor/balance，
   不同轮次各采一次，等于用同一个设计换多份不同上下文。
3. **采样器加 per-pass 上限**（`-X <n>`）：minsoc 单设计 130 万行把其余 26 个淹了。
4. **注入真实设计名**（`-D <name>` 或环境变量）：`pNtk->pName` 在 flow 里恒为
   `netlist`，这是当初 design 标签丢失、只能靠行号区间反推的根因。

目标量级：正样本 1,521 → 1–2 万，覆盖 ≥40 个不同族设计、其中 ≥15 个设计
正样本 ≥100。**在这个量级之前，任何模型结构（含 GNN）的改动都测不出差别。**

## 落地清单

### P0（当天可做，收益最大）

1. `Rsml_ApplyGate`（`abcResubMl.c:441`）去掉 tier1/tier2 特征提取，
   换 12 维 tier0 模型；删 `Rsml_ContextMffc` / `Rsml_ContextTfo` /
   `root_po_fanout_count` 三处调用（采样路径 `-s` 保留不动），
   特征维数校验从 27/24 改成 12/11。
2. **加 gate 分项计时**：`timeCtxMffc` / `timeCtxTfo` / `timePred`，
   和 `us/gate-call` 一起打印。这是 25 µs 拆分的实测确认，
   也是以后任何特征改动的验收依据（现在只有总时间，无法归因）。
3. **小 pass 不启用 gate**：`nLateReached < 5000` 或运行中
   `mean(remainder) < 10 × gate_cost` 时旁路。
4. **验收指标改成净秒数**，并按修正后的口径（`deep_ran=1`、pooled + worst-design）。
   建议新门槛：pooled gain_recall ≥98%、worst-design ≥90%、净值 ≥ +50% 可省时间。

### P1（一周内）

5. 重训 tier0 模型（配置 D）：37 维特征、每设计负样本封顶 80k、
   固定 250 轮不早停、`min_data_in_leaf=1000`、3–5 种子 bagging。
6. C 端 warmup 归一化（前 N 个 cut 只收统计不剪枝，之后输出
   `dw_x = log1p(x) − log1p(med_x)`）；升级到 64 桶对数直方图可再拿回一部分。
7. 采样器改动：`-D <design>` 真实设计名、`-X <n>` per-pass 样本上限（写进 meta 行）。
8. 按正样本产出率扩corpus，重做 design-holdout（holdout 必须含 i10 类 +
   mem_ctrl 类 + 一个 AES 类）。

### P2

9. 级联（配置 E）：gate 里两段 if + 两个模型，C 端改动很小。
10. `remainder` 回归 + 按 P/E[rem] 的价值排序（+1.9 s）。
11. 种子 bagging 的分歧度当 OOD 信号（比 ε-探索便宜，不需要标签）。
12. 级联影响标签：先做数据扩充再评估。

### 建议删除

per-design 概率阈值校准 / 在线 conformal / ε-探索控制器；设计均衡样本加权；
gate 侧的 TFO 上下文提取；数据扩充之前上 GNN
（当前证据是标量外部上下文 tier1+tier2 只值 ≤2.3 个百分点的可省时间上限，
idea 文档 §9.1 的「同 cut 多上下文方差分析」还没做，先做那个再决定）。

## 产出与复现

```text
2026-11-02_pruning_fix_summary.md          本文
2026-11-02_pruning_efficiency_fix.md       完整分析（实验表格 + 不确定性清单）
exp/                                       全部脚本 + results_summary.txt
```

```bash
cd parsed_dataset/exp
PY=/home/gy/Desktop/lightGBM/.venv/bin/python
$PY prep.py                                 # k12_n2_late -> 紧凑 parquet（含 design 标签）
$PY lodo.py raw,t0c,t01c noes               # 最终数字（固定轮数版）
$PY lodo.py t0c,t01c,t012c                  # 成本分层消融（早停版）
$PY lodo.py raw,rel,norm_pct,norm_warm_pct  # 特征参数化对比
$PY summary.py                              # 成本收益汇总表
$PY detail.py t0c 1.0 2.0                   # 逐设计明细
$PY calib.py raw 0.002                      # 先验校正负结果
$PY ctrl.py raw                             # 在线控制器负结果
$PY hybrid.py t0c 0.7 cap                   # 分位 floor/cap 负结果
$PY value_rank.py raw                       # 价值排序
$PY robust_thr.py                           # 种子方差 + pooled vs robust 阈值
$PY es_fix.py                               # 早停 vs 固定轮数 vs 均衡 valid
```

单次 LODO（10 折 × 1 个特征集）约 60–220 s，16 线程；全部实验约 35 分钟。
`lodo.py` 把每个 fold 的 holdout 预测写到 `pred_<set>_<design>.parquet`，
下游脚本都读它，不重复训练（注意同名 run 会覆盖）。

## 没做到的部分

1. **ABC 源码树是只读的**，所以 `Rsml_ApplyGate` 的改动（去掉
   ContextMffc/ContextTfo、加分项计时、小 pass 旁路）只写了精确到行的方案，
   没有实施，也没有重新编译验证。
2. **25 µs/call 沿用 i10 shadow 的实测值**（19.2 µs K12 / 32.0 µs K9），
   分项耗时（ContextMffc vs ContextTfo vs 推理）要靠 P0-2 的计时补丁确认。
   不过就算实测只有 10 µs，A 配置仍是 −11.8 s，结论不变。
3. **离线可省时间假设「剪掉一个 cut 就省下它的 remainder」**，
   真实 pass 里剪枝会改变网络轨迹、后续 cut 的上下文会漂移。
   i10 的 A/B（−4%/+5%）与本文 A 配置的净值方向一致，
   但 D 配置的 +71% 必须用 `abc_speed_resub_apply.script` 实测确认。
4. **warmup 长度**：离线验证用「前 20% 行」的中位数，部署会用「前 N 个 cut」，
   对 130 万 cut 的 minsoc 两者差别很大，C 端实现后要重测。
5. **训练方差还没完全消掉**：固定轮数后收敛了，但没做正式的多种子置信区间。
   上生产前必须跑 5 个种子 × 全 LODO，报 mean±sd。
6. **holdout 的 10 个设计里有 3 个是 tiny_aes 变体**，彼此高度相似；
   真正的 unseen 家族（i10 类）不在这 27 个设计里，本文没有覆盖。
7. **worst-design gain_recall 77.8% 来自 sdcard_fifo（6 个正样本丢 1 个）**，
   是样本量问题不是模型问题；但它说明「pooled 99.7%」不能当成对单个设计的承诺，
   验收要同时看 worst-design。
