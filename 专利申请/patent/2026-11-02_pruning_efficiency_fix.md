# Resub 剪枝模型：效果不佳的根因定位与修复方案（2026-11-02 晚）

> 本文是对 `2026-11-02_resub_ml_progress.md` / `training_plan.md` /
> `yosys/abc/resub_ml.md` / `resub_ml_apply.md` / `2025_10_25_resub_idea.md` 的
> 复核结论。所有数字来自本次在既有采样数据上重跑的
> **leave-one-design-out（LODO，10 折）** 实验，脚本在 `exp/`，可复现。
>
> 一句话结论：**模型判别力不是瓶颈，gate 的特征提取开销才是。**
> 现有 27 维 gate 在 10 个 unseen 设计上把 88% 的 gate 后搜索时间剪掉了，
> 但 25 µs/call 的开销（43.7 s）比全部可省时间（32.9 s）还多，净收益 **−14.6 s（−45%）**。
> 只用「late gate 当场已经算好的免费特征」重训，开销降到 ~2 µs/call，
> 净收益变成 **+23.3 s（+71%）**，而且 gain_recall 反而更高（99.7% vs 93.7%）。
> 级联版本（免费特征先剪，幸存者才付上下文特征的钱）净收益 **+25.3 s（+77%）**。

## 0. 实验口径（与前几份文档不同的三处修正）

复核时发现三个会让结论失真的口径问题，本文全部按修正后的口径报告：

1. **评估样本必须是 `deep_ran=1`。**
   `abcResub.c:2005` 的 `nSteps==1 || nMffc==2` 提前 return 在 late gate **之前**，
   所以 late CSV 里 6.8%（130,109/1,915,135）的行部署时根本不会调用 gate，
   且它们的 `remainder` 恒为 0。把它们算进 skip 率会虚高，算进 recall 分母会失真。
   修正后 gate 实际调用样本 = 1,785,026 行（10 个 holdout 设计合计 1,748,960）。
2. **AP 不能跨设计比较。** AP 含基率：minsoc AP=0.037 但 lift=1066×、AUC=0.999；
   i2c AP=0.150 而 lift 只有 6×。跨设计要报 **AUC / lift / 成本加权的 rem_saved**。
3. **必须报「净秒数」。** 只有 `省下的 remainder − gate 开销` 才能预测 A/B 结果。
   `resub_ml_apply.md §9.3` 里 i10 的 −4%/+5% 正是净值为负的表现，
   而离线只看 skip/recall 是看不出来的。

统一指标（10 个 holdout 设计，`k12_n2_late`，`deep_ran=1`，gate 后时间合计 32.91 s）：

```text
pooled gainR   = 全corpus 保留的 actual_gain / 总 actual_gain   （QoR 影响）
pooled remS    = 被剪掉的 remainder 之和 / 全部 remainder       （能省多少时间）
per-design gainR = 10 个设计各自的 gainR 取平均（不加权）        （鲁棒性）
worst gainR    = 最差单设计                                     （风险）
NET            = remS*32.91s − calls*gate_us                    （唯一决定 A/B 的数）
```

## 1. 主结果：把 gate 特征砍到「免费层」

`Rsml_ApplyGate`（[abcResubMl.c:441](/home/gy/Desktop/yosys/abc/src/base/abci/abcResubMl.c:441)）
每次调用做三件事：`Rsml_ContextMffc`（O(nMffc) + mark/unmark）、
`Rsml_ContextTfo`（≤128 节点 BFS，深度 3，沿 fanout 链随机访存）、
27 维树推理（339–1000 棵树）。i10 shadow 实测 19.2 µs/call（K12）、32.0 µs/call（K9）。

按「late gate 当场是否已经有这个值」把特征分三层做了消融：

```text
tier0 免费：nLeaves nMffc nDivs divs_overflow root_fanout_count root_level
            required_level level_slack divs_up divs_un divs_binate root_tt_popcount
            （全部来自 pManRes / Vec_PtrSize(vDivs1UP,UN,B) / 64 字 popcount）
tier1 便宜：mffc_ext_refs mffc_side_inputs side_input_fanout_sum root_po_fanout_count
tier2 昂贵：tfo_node_count tfo_po_count tfo_max_depth tfo_truncated（BFS）
```

LODO 判别力（10 折均值，`norm` = 因果尺度归一化，见 §3）：

| 特征集 | AP | AUC | oracle remS（逐设计最优阈值） |
|---|---:|---:|---:|
| `raw` 今天的 21 维 | 0.209 | 0.9427 | 70.9% |
| `t0c` 仅 tier0 | 0.189 | 0.9349 | 71.2% |
| `t01c` tier0+1 | 0.253 | **0.9557** | 70.8% |
| `t012c` tier0+1+2（含 TFO） | 0.230 | 0.9480 | 71.7% |

**TFO 特征没有任何贡献**（AUC 0.9557 → 0.9480，加上反而更差；oracle 上限持平）。
这符合 `F=0`（不开 ODC）时 TFO 只是描述性字段的事实，也说明 idea 文档 §9.2 的
"context-graph 是否值得付 TFO 构图开销" 这个问题，在当前标量上下文上的答案是**不值得**。

成本收益（同一批 holdout 设计，同一套阈值校准流程）：

全部配置统一用「固定 250 轮、不早停」重训（原因见 §1.1），阈值都在同一套
natural-prior valid 上按 gainR≥98% & fp≤1% 选：

| 配置 | µs/call | skip | pooled gainR | fp | pooled remS | 逐设计 gainR | worst | saved | 开销 | NET |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A 今天 21 维原始特征 | 25.0 | 97.2% | 93.72% | 4.96% | 88.4% | 90.3% | 41.7% | 29.10 | 43.72 | **−14.63 s** |
| C 去掉 TFO（tier0+tier1） | 4.0 | 97.4% | 97.20% | 1.98% | 89.7% | 91.0% | 61.5% | 29.53 | 7.00 | +22.54 s |
| **D 只用 tier0 免费特征** | **2.0** | 87.9% | **99.72%** | **0.20%** | 81.5% | **97.6%** | **77.8%** | 26.81 | 3.50 | **+23.32 s** |
| **E 级联 D→C** | ~2.5 | 97.5% | 97.20% | 1.98% | **90.0%** | 91.0% | 61.5% | 29.61 | 4.35 | **+25.26 s** |

（用早停版本跑出的对照：D 是 75.7% remS / +21.4 s，D' 用不可部署的全设计中位数
归一化能到 85.5% remS / +24.7 s —— 说明 D 还有余量，见 §1.1 和 §3。）

读法：

- **A 是净亏损**：gate 开销 43.7 s > 全部可省时间 32.9 s。这就是 i10 A/B 里
  K12 −4%、K9 +5%（变慢）的离线解释，也解释了「模型看起来 skip 很高但没用」。
- **D 是最稳的落地点**：只用免费特征，pooled gain_recall 99.72%、
  false_prune 0.20%、最差设计 77.8%（sdcard_fifo，6 个正样本丢 1 个）、
  净省 23.3 s / 32.9 s（+71%）。开销 2 µs 是保守值（`c_export` bench 里
  339–1000 棵 27 维树是 1.2–4.0 µs，tier0 模型 12 维、可压到 ≤200 棵）。
- **E（级联）是收益最大的落地点**：stage0 用免费特征剪掉 87.9%，
  幸存者（12%）才付 tier1 的钱，平均 ~2.5 µs/call，净省 25.3 s（+77%），
  代价是 pooled gainR 从 99.72% 降到 97.20%（仍高于今天的 93.72%）。
  **验收线要 98% 就选 D，要 95% 就选 E；两种都比今天好 38–40 s。**

### 1.1 训练稳定性：早停必须去掉（本次发现的第二个 bug）

第一版 LODO 用 `early_stopping(40)` + `metric=average_precision`，
在 0.08% 基率下 valid AP 噪声极大，`best_iteration` 在不同随机种子间
从 **2 跳到 365**，直接把两个折的模型掐死（`exp/robust_thr.py` 实测）：

```text
fold                 seed  trees   pooled thr  skip   gainR   remS
opencores_minsoc        1     55    3.37e-04  49.8%  100.0%   1.1%
opencores_minsoc        2    180    2.13e-05  80.8%  100.0%  53.1%
opencores_minsoc        3     49    3.49e-04  49.3%  100.0%   0.9%
opencores_tiny_aes_192  2      2    2.42e-03   5.0%  100.0%   7.8%   <- 死模型
opencores_tiny_aes_192  3      2    2.42e-03   0.0%  100.0%   0.0%   <- 死模型
epfl_rc_mem_ctrl      1/2/3  140/365/237                 97.9-98.6%  23.5-26.1%  (稳定)
```

同一批数据、同一套阈值规则，只换负采样种子，minsoc 的 remS 在 0.9%–53.1% 之间摆动。
**阈值选择规则不是原因**：我另外实现了「按设计取最坏情况」的稳健阈值
（robust = min over train designs of 各自可行阈值），结果与 pooled 阈值
几乎完全一致（3.37e-04 vs 3.35e-04），所以 `training_plan.md §9` 的阈值扫描方式不用改。

修法（本文所有最终数字都已按此重跑）：

1. **固定轮数、不早停**（250 轮），或者早停指标换成设计均衡的 valid；
2. `min_data_in_leaf` 回到 1000（V1 的取值，本文实验用的 200 放大了方差）；
3. **3–5 个种子做 bagging 平均**：既压方差，又免费送一个「模型分歧度」信号，
   可当 OOD 检测用（分歧大 = 该 cut 落在训练覆盖外 → 不剪）。

### 1.2 逐设计净收益（A 今天 vs D 只用免费特征）

`net_s = 该设计被剪掉的 remainder 之和 − gate调用数 × 单次开销`。
完整表在 `exp/results_summary.txt`。

| 设计 | gate 调用 | gate 后时间 | A net_s | A gainR | D net_s | D gainR |
|---|---:|---:|---:|---:|---:|---:|
| opencores_minsoc | 1,299,901 | 16.70 s | **−16.50** | 100.0% | **+13.60** | 100.0% |
| opencores_tiny_aes_256 | 102,772 | 4.87 s | +1.02 | 99.9% | +3.05 | 99.9% |
| opencores_tiny_aes_192 | 84,987 | 4.14 s | +1.12 | 95.1% | +2.01 | 100.0% |
| opencores_tiny_aes_128 | 73,605 | 3.52 s | +0.87 | 100.0% | +1.81 | 100.0% |
| opencores_sdcard_fifo | 116,858 | 1.82 s | **−1.13** | 66.7% | +1.55 | 77.8% |
| opencores_vga_lcd | 50,467 | 1.37 s | +0.09 | 100.0% | +1.24 | 100.0% |
| epfl_rc_mem_ctrl | 19,392 | 0.48 s | −0.08 | **41.7%** | +0.07 | **98.6%** |
| epfl_rc_i2c | 463 | 0.01 s | −0.01 | 100.0% | +0.00 | 100.0% |
| opencores_uart2bus | 342 | 0.01 s | −0.01 | 100.0% | +0.00 | 100.0% |
| epfl_rc_priority | 173 | 0.00 s | −0.00 | 100.0% | −0.00 | 100.0% |
| **合计** | 1,748,960 | 32.91 s | **−14.63** | 93.7% | **+23.32** | 99.7% |

两个要点：

- A 配置在 **10 个设计里 6 个是净亏损**，其中 minsoc 一个设计就亏 16.5 s
  （130 万次 gate 调用 × 25 µs = 32.5 s 开销，而它只有 16.7 s 可省）。
  gate 调用越多的大设计亏得越狠 —— 这跟「大设计收益大」的直觉正好相反。
- D 配置把 mem_ctrl 的 gainR 从 41.7% 拉到 98.6%：两者的排序能力其实差不多
  （AUC 0.871 vs 0.877），差别在阈值落点 —— A 在 mem_ctrl 上剪了 92.3%（过头），
  D 只剪 46.8%。**失败模式从「剪过头丢 gain」变成「剪太少省不到时间」，
  这正是我们想要的方向**（丢 gain 是 QoR 损失，省不到时间只是没赚）。
  同时 8 个设计净收益为正。
  仍然亏的只有 3 个 <500 gate 调用的小设计 —— 正是 P0-3「小 pass 不启用 gate」要解决的。

## 2. 阈值/校准路线：四个负结果，建议从路线图上删掉

`progress.md §5/§7` 把 "per-design 阈值校准" 列为下一步第 2 项。我按四种做法
逐一验证，**全部不成立**，原因是模型的概率尺度已经隐式包含了设计基率：

1. **先验（label-shift）校正 —— 有害。**
   用 Saerens-Latinne-Decaestecker EM 从**无标签**分数分布估每个设计的正样本率，
   `corr(log π_em, log π_true) = 0.956`，说明分数分布本身就跟着基率走
   （minsoc 基率 0.0035% → π_em≈0；priority 8.1% → π_em 9.0%）。
   再按先验 rescale odds 等于**重复校正**：pooled gainR 从 97.3% 掉到
   68.0%（用真实先验）/ 38.3%（用 EM 先验）。
2. **在线 ε-探索控制器 —— 信息量不够。**
   ε=2% 探索被剪的 cut、用观测到的正样本反推 false_prune 并调阈值：
   pooled gainR 91.1%、remS 34.6%（对照组固定阈值 98.5% / 87.7%）。
   失败原因是硬约束：单设计只有 6–669 个正样本，要控 1% 的 false_prune，
   统计上需要 ~3/ε 个「幻影正样本」的分辨力；minsoc 探索到 1 个正样本
   就会把阈值打到地板。mem_ctrl 那种 19k cut 的 pass 又反应太慢（n_ex≥300 才敢动）。
3. **逐设计分位下限（floor）—— 无效。** q_floor=0.5/0.7 让 pooled remS
   75.7% → 76.1%，在噪声内。
4. **逐设计分位上限（cap）—— 有害。** cap=0.85 时 pooled remS 75.7% → 59.0%，
   因为全部时间收益都来自 minsoc 那种「99% 都能剪」的设计，封顶等于放弃它们。

**结论：保留单一全局概率阈值。** 它在 unseen 设计上已经能同时给出
minsoc 97.8% 和 aes 80–84% 的合理 skip。真正要修的是排序质量和开销，不是阈值。

另外验证了两个也建议放弃的方向：

5. **设计均衡样本权重**（正样本按 1/n_pos(design) 加权）：AP 0.229 → 0.196、
   AUC 0.9497 → 0.9382。每设计 80k 负样本封顶已经完成了均衡，再加权只是放大
   只有 6–12 个正样本的设计的噪声。
6. **按 P/E[remainder] 的价值排序**（背包贪心，理论最优剪枝顺序）：
   pooled remS 90.9% → 92.8%（gainR 同为 98.4%）。真实但很小，
   还要额外训一个 remainder 回归模型，建议放到 P2。

## 3. 特征侧：尺度归一化确实有效，但要按「因果」版本做

跨设计失效的直接原因可以在数据里看到：`nDivs` 的设计间中位数从 4（hyp）到 138（aes），
`level_slack` 从 0 到 845，`root_level` 从 2 到 2490，`side_input_fanout_sum`
从 60（i10）到 3.6 万（minsoc）。**绝对量纲特征上的分裂点在别的设计上落在错误区间。**

加两类派生特征（都能从现有 CSV 离线重算，不需要重采样）：

```text
比值/对数（无需设计级统计）：
  r_unate_frac=(up+un)/nDivs   r_binate_frac=bin/nDivs   r_up_over_un=up/(un+1)
  r_divs_per_leaf=nDivs/nLeaves r_mffc_per_leaf=nMffc/nLeaves
  r_slack_frac=slack/required   r_tt_density=popcount/2^K
  l_* = log1p(nDivs, divs_up/un/binate, nMffc, level_slack, root_level, ...)
因果设计级归一化（可在线实现）：
  dw_x = log1p(x) − log1p(median_warmup(x))     # warmup 期内统计的中位数
```

效果（最难的两个设计，AP）：

| 设计 | raw | +比值/对数 | +全设计归一化 | +warmup 归一化 |
|---|---:|---:|---:|---:|
| epfl_rc_mem_ctrl | 0.038 | 0.048 | 0.087 | 0.080 |
| opencores_vga_lcd | 0.094 | 0.245 | 0.352 | **0.477** |
| opencores_minsoc（lift） | 1066 | 1134 | 2480 | 1505 |
| 10 折 AP 均值 | 0.209 | 0.222 | 0.222 | **0.251** |
| 10 折 AUC 均值 | 0.9427 | 0.9448 | 0.9411 | **0.9481** |

注意 `dp_*`（全设计百分位排名）和 `dn_*`（全设计中位数）是**不可部署**的
（用了未来行），只能当上界；可部署的是 `dw_*`（warmup 中位数）。
上表里两者效果接近，说明这条路线在线上是可实现的。

**在线实现（C 端）**：每列维护一个 warmup 统计量。最简单：前 N 个 cut
（N=512–2000）只收集不剪枝，之后冻结中位数；更好：每列一个 64 桶对数直方图，
持续更新，中位数从直方图取（自适应 pass 内漂移）。§1 里 D 与 D' 的 10 s 差距
就是「warmup 中位数」与「全设计中位数/分位」的差别，直方图版本应该能吃回一部分。

## 4. 数据侧：这是排序质量剩下的唯一大杠杆

`k12_n2_late` 全组只有 **1,521 个正样本 / 27 个设计**，其中
**87% 来自 tiny_aes 三个变体**；正样本 ≥6 的设计只有 10 个；
EPFL arithmetic 那 8 个设计（hyp/div/sqrt/multiplier/sin/bar/square/max）
正样本合计 5 个。用这种数据要求跨设计泛化，LODO 的 10 折里
有 4 折（i2c/priority/uart2bus/sdcard）正样本 ≤14 个，指标本身就是噪声。

设计间正样本率差 1800 倍（minsoc 0.003% ↔ priority 5.6%），
所以**扩数据要按「正样本产出率」筛，不是按设计数量铺**：

1. **先筛后采**：对候选corpus（ISCAS85/89、EPFL 全集、opencores、ORFS/Nangang
   block、i10 类）先跑一遍便宜的 `resub -K 12 -N 2`，统计 `actual_gain>0` 的数量，
   只对产出率高的设计做完整采样。i10 在 late gate 的正样本率是 6.6%，
   879 个 gate call 就能产 ~58 个正样本 —— 比 minsoc 130 万行产 45 个高 1000 倍/行。
2. **同一设计多采样点**：flow 里 resub 前后各有 rewrite/refactor/balance，
   在不同轮次上各采一次，等于用同一个设计换到多份不同上下文（正样本翻倍、
   且天然增加上下文多样性）。
3. **采样器加 per-pass 上限**（`-X <n>`）：minsoc 单个设计 130 万行把其余 26 个
   设计淹了，加上限后每设计等量，采样成本也可控。
4. **注入真实设计名**（`-D <name>` 或环境变量）：`pNtk->pName` 在 flow 里恒为
   `netlist`，这是当初 design 标签丢失、只能靠行号区间反推
   （`recover_design_labels.py`）的根因，必须从源头修掉。

目标量级：正样本 1,521 → 1–2 万，覆盖 ≥40 个不同族设计、其中 ≥15 个设计
正样本 ≥100。在这个量级之前，任何模型结构（含 GNN）的改动都测不出差别。

## 5. 落地清单（按优先级）

### P0（当天可做，收益最大）

1. **`Rsml_ApplyGate` 去掉 tier1/tier2 特征提取**，换成 12 维 tier0 模型。
   删除 `Rsml_ContextMffc` / `Rsml_ContextTfo` / `root_po_fanout_count` 三处调用
   （采样路径 `-s` 保留不动，离线分析还要用），特征向量长度校验从 27/24 改成 12/11。
2. **加 gate 分项计时**：`timeCtxMffc` / `timeCtxTfo` / `timePred` 三个 `Abc_Clock()`
   差值，结束时和 `us/gate-call` 一起打印。这是 §1 里 25 µs 拆分的实测确认，
   也是以后任何特征改动的验收依据（现在只有总时间，无法归因）。
3. **小 pass 不启用 gate**：`nLateReached < 5000` 或运行中
   `mean(remainder) < 10 × gate_cost` 时直接旁路。i2c/priority/uart2bus
   的 gate 后时间 ≤0.01 s，i10 的 K9 段也是这种场景（`resub_ml_apply.md §9.3`
   的 +5% 变慢就是它）。
4. **验收指标改成净秒数**：`training_plan.md §10` 的 `net_speedup` 要真的算
   `gate 开销`，并且按 §0 的口径（`deep_ran=1`、pooled + worst-design）。
   建议新门槛：pooled gainR ≥98%、worst-design gainR ≥90%、NET ≥ +50% of 可省时间。

### P1（一周内）

5. **重训 tier0 模型（配置 D）**：特征 = tier0(12) + 比值/对数(15) + `dw_*`(10) = 37 维，
   每设计负样本封顶 80k，valid 用行序 interleaved 均匀切（保持自然基率），
   **固定 250 轮不早停**、`min_data_in_leaf=1000`、3–5 个种子 bagging 平均（§1.1），
   阈值 = valid 上满足 gainR≥98% & fp≤1% 的最大值（pooled 即可，§1.1 已验证
   robust 阈值没有额外收益）。部署前把树数压到 ≤200 并重测推理耗时。
   参考实现：`exp/lodo.py`（切分/训练/评估）、`exp/featlib.py`（特征定义）、
   `exp/summary.py`（成本收益表）。
6. **C 端 warmup 归一化**：前 N 个 cut（N=512–2000）只收统计不剪枝，
   冻结每列中位数，之后输出 `dw_x = log1p(x) − log1p(med_x)`。
   升级到 64 桶对数直方图（持续更新）可以吃回 §1 里 D→D' 的那部分差距。
7. **采样器改动**：`-D <design>` 真实设计名、`-X <n>` per-pass 样本上限
   （写到 meta 行，避免静默截断）。
8. **按正样本产出率扩corpus** 并重做 design-holdout（holdout 里必须含
   i10 类 + mem_ctrl 类 + 一个 AES 类）。

### P2（有 P0/P1 之后再评估）

9. 级联（配置 E）：stage0 免费特征先剪 87.9%，幸存者付 tier1 的钱，
   净收益 +25.3 s（比 D 多 2 s），代价是 pooled gainR 97.2%。
   实现上就是 gate 里两段 if + 两个模型，C 端改动很小。
10. `remainder` 回归 + 按 P/E[rem] 的价值排序（+1.9 s，§2.6）。
11. 种子 bagging 的分歧度当 OOD 信号：分歧大的 cut 不剪。
    这是 §2 里唯一还没被证伪的鲁棒性手段（比 ε-探索便宜，且不需要标签）。
12. 级联影响标签（`progress.md §6` 优先级 2）：`estimated_gain ≠ actual_gain`
    的成因，对**排序**帮助未知，建议先做 §4 的数据扩充再评估。

### 建议从路线图上删除

- per-design 概率阈值校准 / 在线 conformal / ε-探索控制器（§2 的 1、2、3、4）；
- 设计均衡样本加权（§2 的 5）；
- gate 侧的 TFO 上下文提取（§1）；
- 在数据扩充之前上 GNN：当前证据是**标量外部上下文（tier1+tier2）只值
  ≤2.3 个百分点的 oracle rem_saved（71.0% → 73.3%，加上 TFO 还退回 71.7%）**，
  idea 文档 §9.1 的「同 cut 多上下文方差分析」
  还没做，先做那个再决定要不要付图 payload 的采集和推理成本。

## 6. 复现方式

```bash
cd /tmp/exp        # 或 parsed_dataset/exp（脚本副本）
PY=/home/gy/Desktop/lightGBM/.venv/bin/python
$PY prep.py                          # k12_n2_late -> 紧凑 parquet（含 design 标签）
$PY prep2.py k9_n2_late              # 备用：k9 组
$PY lodo.py raw,rel,norm_pct,norm_warm_pct     # 特征参数化对比（§3）
$PY lodo.py t0c,t01c,t012c                    # 成本分层消融（§1，因果归一化，早停版）
$PY lodo.py raw,t0c,t01c noes                 # 最终数字用的固定轮数版（§1 表）
$PY summary.py                                # 成本收益汇总表（§1）
$PY calib.py raw 0.002                        # 先验校正负结果（§2.1）
$PY ctrl.py raw                               # 在线控制器负结果（§2.2）
$PY hybrid.py t0c 0.7 cap                     # 分位 floor/cap 负结果（§2.3/2.4）
$PY value_rank.py raw                         # 价值排序（§2.6）
$PY detail.py t0c 1.0 2.0                     # 单配置逐设计明细
$PY robust_thr.py                             # 种子方差 + pooled vs robust 阈值（§1.1）
$PY es_fix.py                                 # 早停 vs 固定轮数 vs 均衡 valid（§1.1）
```

单次 LODO（10 折 × 1 个特征集）约 60–220 s，16 线程；本文全部实验约 35 分钟。
`lodo.py` 会把每个 fold 的 holdout 设计预测写到 `pred_<set>_<design>.parquet`，
下游脚本（summary/calib/ctrl/hybrid/value_rank）都读它，不重复训练。
注意 pred 文件会被后续同名 run 覆盖，§1 表的四个配置来自同一次 `noes` run。

## 7. 遗留的不确定性（诚实清单）

1. **25 µs/call 只有 i10 的 shadow 实测**（19.2/32.0 µs），minsoc 这种高扇出设计
   的 TFO BFS 可能更贵。P0-2 的分项计时是必须的第一步，本文的成本收益表
   在那之前是参数化的（`summary.py` 的 C0/C1 可直接改）。
   反过来，如果实测 gate 开销只有 10 µs，A 配置的净值仍是 −11.8 s，结论不变。
2. **离线 rem_saved 假设「剪掉一个 cut 就省下它的 remainder」**，
   真实 pass 里剪枝会改变网络轨迹，后续 cut 的上下文会漂移。
   i10 的 A/B（−4%/+5%）与本文 A 配置的净值（−45%）方向一致，
   但 D 配置的 +65% 必须用 `abc_speed_resub_apply.script` 实测确认。
3. **warmup 长度**：离线验证用的是「前 20% 行」的中位数，部署会用「前 N 个 cut」。
   对 1.3M cut 的 minsoc 这两者差别很大，需要在 C 端实现后重测。
4. **训练方差还没完全消掉**：§1.1 的三种子实验里，即使固定轮数，
   不同负采样种子仍会改变阈值落点（minsoc remS 0.9%↔53.1% 是早停造成的，
   固定轮数后收敛到 71%±，但没做正式的多种子置信区间）。
   上生产前必须跑 5 个种子 × 全 LODO，报 mean±sd。
5. **worst-design gainR 77.8% 来自 sdcard_fifo（6 个正样本丢 1 个）**，
   是样本量问题不是模型问题；但它说明「pooled 99.7%」不能当成对单个设计的承诺，
   验收要同时看 worst-design。
6. **holdout 的 10 个设计里有 3 个是 tiny_aes 变体**，彼此高度相似；
   真正的 unseen 家族（i10 类）不在这 27 个设计里，本文没有覆盖。
   §4 的数据扩充完成前，i10 上的结论只能靠实测。
