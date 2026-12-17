# Resub GNN 剪枝系统设计

> 代码基线：`/home/gy/Desktop/yosys/abc`
> 目标 flow：`/home/gy/Desktop/syn_work/flow/scripts/abc_speed.script`
> 相关文档：`abc_resub_mfs2.md`
>
> 交接评审重点：决策点是否合理、标签是否有泄漏、外部上下文是否可负担、
> dataset split 是否按设计隔离、Oracle 上界是否支持继续投入。

## 修订记录（2026-10-25 评审 + Phase 0 采样器落地）

本节是交接评审后的修正与实测结果，**优先级高于下文原始设计**。三处原始设计需要修正，
Phase 0 采样器已实现并通过轨迹一致性验证，第一版 Oracle 上界表已产出。

### A. 对原始设计的三处修正

**修正 1：本 flow 中 Divs3 是死代码（影响 §2/§3.3/§12.1 成本模型）。**
三段 resub 为 `-K 6`（N=1）、`-K 9 -N 2`、`-K 12 -N 2`。`nStepsMax = N`，而
[abcResub.c:2070](src/base/abci/abcResub.c) 在 `nSteps==2` 时于 Divs2 之后即 `return NULL`，
**Divs3 永不执行**（18/18 parity 运行中 Divs3 命中数恒为 0）。因此 Late gate 实际能剪掉的只有
**Divs12 + DivsD + Divs2**，不含 Divs3。§2 决策图、§3.3 `first_hit_stage` 枚举、§12.1 计时表
都应按 N=2 修正，否则高估可剪枝时间。

**修正 2：性能预算应按 pass 分别推导（§11 用错了参照阶段）。**
§11 的 "15-20µs/cut" 是从 **K6**（0.15s / 2.7K 候选）推出来的，但 v1 的 Late gate 只作用于
K9/K12。实测各阶段单 cut 总预算差异很大：

| pass | 单 cut eval 预算 | Late gate 可及深搜 |
|---|---|---|
| K6-N1 | ~30-40 µs | **0**（结构上无深搜，见修正 1 同理：nSteps==1 恒 return） |
| K9-N2 | ~40-60 µs | Divs12/D/2 |
| K12-N2 | ~50-90 µs | Divs12/D/2 |

结论：**Late gate（K9/K12）的真实开销预算是 ~50-80µs/cut，不是 15µs**，C 端小 GNN 更宽裕；
**K6 只能靠 Early gate，且其绝对成本很小**（见 Oracle 表），应降为"K9/K12 验证成功后再考虑"。

**修正 3：§12.5 验收门槛 "ABC total runtime -10%" 定标存疑。**
`abc_speed.script` 里 resub 阶梯只是三段，后面还有 5 轮 `&nf` 映射链。resub 占 ABC total 的
比例必须先实测，再把该门槛改成"resub 三段合计 -20%，ABC total 按实测占比折算"。

### B. 评审中发现的额外代码事实

1. **主循环忽略 apply 返回值**：[abcResub.c:258](src/base/abci/abcResub.c) 不检查
   `Dec_GraphUpdateNetwork` 返回值，且 `nTotalGain` 在 apply 前就累加（[:246](src/base/abci/abcResub.c)）。
   APPLY_FAIL 标签必须在采样器里显式接线——已实现。
2. **`Abc_AigReplace` 当前恒返回 1**：零扇出的 `return 0` 被注释掉
   （[abcAig.c:862](src/base/abc/abcAig.c)），所以现网 APPLY_FAIL 实际不可达；字段仍保留以防未来变化。
3. **const 路径计时泄漏**已修：原 `nUsedNodeC` 命中路径直接 return 未记时，现统一记入新的 `timeRes0`。
4. **`timeRes2` 原混合 Divs12+Divs2**，现已拆为 `timeRes12` / `timeRes2`；`timeRes3` 原被注释不打印，现恢复。

### C. Phase 0 采样器已落地（本次交付）

新命令（参考 `hist` 的 sample 模式设计）：

```text
resub_ml -s -S <file.jsonl> [-P <pass_tag>] [-K -N -M -F -l -z -v]
```

- 新增文件：[abcResubMl.c](src/base/abci/abcResubMl.c)（采样器 + 命令）、
  [abcResubInt.h](src/base/abci/abcResubInt.h)（导出的 manager 结构 + typed 枚举）；
  已注册进 [abc.c](src/base/abci/abc.c) 与 [module.make](src/base/abci/module.make)。
- `Abc_ManResubEval` 已仪表化：typed status（`RESUB_ST_*`）、命中阶段（`RESUB_HIT_*`）、
  `fEvalDivsS`/`fEvalDeep` 标志、拆分计时（0/S/1/12/D/2/3）。
- **每个 gate 一行 JSONL**：`early`（通过 cheap check 的所有 cut）+ `late`（DivsS 跑过且
  Divs1 未命中的 cut，附精确 UP/UN/binate 桶大小）。**防泄漏是结构性的**：early 行不含
  `divs_up/un/binate`（1342 行实测 0 泄漏）。
- 标签围绕真实 apply 测量：added/saved/actual_gain 由 apply 前/中/后节点数得出，
  故 strash 复用会让 `actual_gain` 偏离 `nLastGain`（§3.3 的预估 vs 实测差异被如实记录）。
- **采样即真实 mutating pass**：18/18 轨迹一致性（6 设计 × 3 阶段，最终节点数与生产 `resub` 逐一相等）。
- `-M` 拒绝路径已验证：`found_graph=1 / accepted_by_min_saved=0 / candidate_gain>0 / actual_gain=0`，
  正确区分"找到但被 -M 拒"与"没找到"（§3.3 的核心要求）。

### D. 第一版 Oracle 上界表（§12.2 交付物）

`oracle-savable` = 完美剪枝（actual_gain==0 即跳过深搜）能省的 late-gate 剩余时间；
`orcl%` = 占整个 resub pass eval 时间的比例；比值 `lateOrcl/lateRem` = 深搜中"白跑"（gain 0）的占比。

| design | stage | cuts | deepRan | eval_s | lateRem | lateOrcl | orcl% | 深搜白跑率 |
|---|---|---|---|---|---|---|---|---|
| multiplier | K6 | 27062 | 0 | 0.73 | 0 | 0 | 0.0% | — |
| multiplier | K9-N2 | 27062 | 5458 | 0.88 | 0.111 | 0.088 | 6.0% | 79% |
| multiplier | K12-N2 | 27062 | 5479 | 1.00 | 0.199 | 0.164 | 10.3% | 82% |
| mem_ctrl | K6 | 46836 | 0 | 1.33 | 0 | 0 | 0.0% | — |
| mem_ctrl | K9-N2 | 46836 | 15975 | 1.69 | 0.274 | 0.271 | 9.3% | 99% |
| mem_ctrl | K12-N2 | 46835 | 16396 | 2.17 | 0.642 | 0.630 | 18.6% | 98% |
| voter | K6 | 13753 | 0 | 0.36 | 0 | 0 | 0.0% | — |
| voter | K9-N2 | 13723 | 1990 | 0.44 | 0.048 | 0.013 | 1.8% | 27% |
| voter | K12-N2 | 13753 | 1953 | 0.50 | 0.084 | 0.037 | 4.8% | 44% |
| i2c | K6 | 1342 | 0 | 0.04 | 0 | 0 | 0.0% | — |
| i2c | K9-N2 | 1342 | 593 | 0.05 | 0.010 | 0.010 | 10.9% | 100% |
| i2c | K12-N2 | 1340 | 584 | 0.06 | 0.020 | 0.019 | 18.9% | 95% |

**读表结论：**

1. **K6 的 Late gate 恒为 0**（`deepRan=0`）——结构上没有深搜可剪，坐实 K6 只能走 Early gate。
2. **K9/K12 的 Late gate 有真实空间**：完美剪枝省整个 pass 的 ~5-19%（mem_ctrl/i2c 的 K12 约 18-19%）。
3. **更关键的是"深搜白跑率"**：late-gate 之后的深搜时间里 **79-100%** 花在最终 gain=0 的 cut 上
   （voter 是唯一例外，44%/27%）。这说明 Late gate 的**分类空间很大**——瓶颈不是正样本稀缺，
   而是模型 overhead 与 false-prune 率。
4. **决策**：Oracle 上界**支持**继续投入 K9/K12 的 Late gate；**不要**为 K6 建 Late gate；
   K6 Early gate 仅在 K9/K12 验证成功、且其绝对成本值得时再建。

> 注意：这是单次运行、单设计族的数字。正式 Phase 0 交付需在 ISCAS + EPFL + ORFS 全设计集、
> 三个 flow 阶段上重跑本表，并补 `nMffc/nDivs/fanout` 启发式基线做对照（§12.4）。

## 0. 目标与结论

目标是在 `resub` 的逐节点循环中，用一个小型 GNN 判断当前 cut 是否值得进入昂贵的
resub 搜索，从而降低 runtime，同时尽量保留面积收益。

当前 flow 连续执行三段 `resub`：

```text
resub -K 6
rewrite -z
resub -K 9 -N 2
refactor -z
resub -K 12 -N 2
```

因此预测器不能只看一次 `resub` 的平均成本，而要分别评估 K6、K9-N2、K12-N2 三个阶段。

核心判断：

1. GNN 值得做，但必须先确认推理和上下文采集的总开销小于被剪掉的搜索时间。
2. 不能只记录 cut 内部图和最终 gain。同一个局部 cut 在不同外部电路上下文中可能得到
   不同实际增益，必须显式采集外部 fanout、共享 MFFC、外部除子、TFO 和时序约束。
3. 第一版模型放在 `DivsS + Divs1` 之后、深层组合搜索之前；K6 的 Early gate 需要另外训练。
4. 没有足够时间预算时，GNN 可以作为 teacher，最终蒸馏到更便宜的 GBDT/MLP。

## 1. 为什么外部上下文是标签的一部分

当前 `resub` 每个节点只取一个 re-convergence cut：

- cut 生成：[abcResub.c](src/base/abci/abcResub.c:213)
- 完整单 cut 评估：[abcResub.c](src/base/abci/abcResub.c:1945)
- MFFC 计算：[abcResub.c](src/base/abci/abcResub.c:1962)
- 除子收集：[abcResub.c](src/base/abci/abcResub.c:474)
- 真值表仿真：[abcResub.c](src/base/abci/abcResub.c:1977)

即使 cut 内部结构完全相同，以下外部因素仍会改变结果：

1. **MFFC 大小和共享程度**
   `Abc_NodeMffcInside()` 统计的是 root 的 maximum fanout-free cone。cut 外节点的 fanout
   会改变 MFFC 中哪些节点只被当前 root 使用，从而直接改变可删除节点数和 gain。

2. **fanout 扩张得到的除子**
   `Abc_ManResubCollectDivs()` 会沿 fanout 扩张，把两个 fanin 都已出现的节点加入除子池。
   因此 cut 外电路可能提供新的候选除子，改变最终匹配到的替换结构。

3. **共享节点和重汇聚**
   外部 fanout 与 cut 内部 fanout 的共享关系会改变：
   - 替换后真正能删除多少节点；
   - 哪些节点必须保留；
   - 新替换是否与外部已有逻辑重汇聚；
   - 实际面积收益是否等于 `nLastGain`。

4. **时序约束**
   `Required` 来自 root 的外部 fanout 链。相同 cut 在不同外部路径下可能有不同可用层级，
   从而接受或拒绝不同的替换。

5. **ODC 可观测性**
   使用 `resub -F` 时，don't-care 直接来自 TFO 可观测性锥。当前 flow 默认 `F=0`，但预测系统
   应保留 TFO/observation context，以免未来开启 ODC 后模型完全失效。

6. **实际增量与预估增量不同**
   `nLastGain` 只是预估值，最终 gain 还受 AIG strashing、共享节点复用和实际
   删除节点数影响。

因此，一条训练样本不应只是：

```text
cut 图 -> gain
```

而应定义为：

```text
cut 内部结构
+ 外部 fanout/TFO 上下文
+ 共享 MFFC 和外部除子
+ 时序/层级约束
+ 当前 pass 参数
-> 实际 gain + 剩余搜索耗时 + 影响范围
```

## 2. 建议的在线决策点

将单 cut 处理拆成以下阶段：

```text
Cut
  -> MFFC
  -> CollectDivs
  -> Simulate
  -> CheapCheck (const/equal)
  -> Early Gate (optional)
       -> skip
       -> DivsS
       -> Divs1
       -> Late Gate (optional)
            -> skip
            -> Divs12
            -> DivsD
            -> Divs2
            -> Divs3
  -> Apply
```

必须区分两个预测点，否则会产生特征泄漏或错误的收益估计。

| Gate | 位置 | 可用特征 | 预测目标 | 主要用途 |
|---|---|---|---|---|
| Early | Simulate + CheapCheck 后，DivsS 前 | cut、MFFC、除子、真值表签名、外部图；**没有精确 unate 统计** | Divs1/Divs12/Divs2/Divs3 最终是否产生 gain | K6-N1 等只有浅层搜索的场景 |
| Late | DivsS + Divs1 后 | Early 特征 + 精确 UP/UN/binate + Divs1 结果 | Divs12/Divs2/Divs3 是否产生 gain | K9-N2、K12-N2 等深层搜索场景 |

第一版建议先做 Late gate：

- `Divs1` 通常便宜且成功率较高，不应过早剪掉；
- `DivsD/Divs2/Divs3` 成本更高，是更安全的初始优化目标；
- Early gate 需要从真值表签名近似 unate 行为，模型难度和风险更高。

采样阶段始终执行完整 resub，记录决策时特征和最终结果；应用阶段才允许跳过。

同一个 cut 在采样时可以同时产生 Early 和 Late 两条样本。两条样本共享最终结果，但
`decision_stage`、输入特征和 `remainder_cost_ns` 必须分别记录，不能混用。

## 3. 标签设计

严格区分三类数据：

- **输入 x**：决策点可见的 cut、图结构和外部上下文；
- **监督标签 y**：决策点之后才产生的 gain、耗时和影响范围；
- **元数据**：设计名、pass、模型版本等，只用于分组和追踪，不进入模型。

### 3.1 样本单位

一条样本定义为：

```text
(design, pass, decision_stage, root, cut) + context -> outcome
```

不是单个节点，也不是一个冻结网络上的全局 cut 统计。

### 3.2 输入上下文

输入上下文至少包括：

- root、cut leaves、cut internal、MFFC、divisor 和外部 fanout/TFO 图；
- `K`、`N`、`M`、`F`、`fUpdateLevel`；
- root fanout、MFFC shared/private、外部除子比例；
- required level、slack、外部 fanout 层数；
- 紧凑 truth-table signature；
- `decision_stage`。

Early gate 不能包含 `DivsS` 之后才知道的精确 unate/binate 数量。Late gate 可以包含。

### 3.3 监督标签

每个样本至少记录：

| 字段 | 含义 |
|---|---|
| `status` | `NO_CUT`、`DIV_OVERFLOW`、`NO_MATCH`、`MATCH`、`APPLY_FAIL` |
| `found_graph` | resub 是否找到替换图 |
| `first_hit_stage` | `cheap/Divs1/Divs12/Divs2/Divs3/none`，仅作标签 |
| `mechanism` | `const/equal/single_or/single_and/double/double_or_and/double_and_or` |
| `estimated_gain` | resub 返回的 `nLastGain` |
| `candidate_gain` | `found_graph ? nLastGain : 0` |
| `accepted_by_min_saved` | 是否通过 `-M` 过滤 |
| `apply_result` | `not_applied/applied/failed` |
| `actual_gain` | 应用前后实际 AIG 节点数差；未应用时为 0 |
| `saved_nodes` | 实际删除节点数 |
| `added_nodes` | 实际新增节点数 |
| `reused_nodes` | 因 strash 复用、无需新建的节点数 |
| `edge_delta` | 应用前后 AIG 边数差 |
| `level_delta` | 应用前后 root 层数变化 |
| `replacement_depth` | 替换图深度 |
| `remainder_cost_ns` | 从当前 gate 到本次 cut 处理结束的耗时 |
| `search_work` | 可选，实际进入的 Divs 阶段数和除子对数 |

`nLastGain == -1` 不能同时表示“除子溢出”和“搜索失败”，采样时必须拆成明确状态。

主标签建议：

```text
actual_gain = nodes_before - nodes_after
```

分类标签：

```text
gain_class = 0      actual_gain <= 0
gain_class = 1      actual_gain == 1
gain_class = 2      actual_gain >= 2
```

辅助标签：

```text
success = actual_gain > 0
cost_bucket = 低 / 中 / 高
affected_scope = 受影响 fanout/TFO 节点数
```

如果采样时 `found_graph` 但未通过 `-M`，`actual_gain` 仍记为 0，同时保留
`candidate_gain`。否则模型会把“未应用”和“没有找到替换”混为一谈。

### 3.4 替换影响标签

为了学习外部上下文，还应记录替换的实际影响范围：

- 受影响的外部 fanout 节点数；
- 受影响边界节点数，包括 PO、latch 和高 fanout 节点；
- 受影响区域的最大 TFO 深度；
- 被删除节点中有多少是共享节点；
- 替换后有多少旧 fanout 被新节点复用；
- 替换图是否与外部电路形成新的重汇聚；
- 实际 gain 与预估 gain 的差值。

这些字段可以作为辅助监督信号，使 GNN 的 embedding 真正编码外部上下文，而不仅是记住局部
cut 结构。

### 3.5 上下文字段和标签的区别

| 数据 | 是否输入模型 | 是否监督标签 | 示例 |
|---|---|---|---|
| cut/MFFC/fanout/TFO 结构 | 是 | 否 | 外部 fanout 数、shared MFFC |
| 决策前 truth signature | 是 | 否 | 折叠 truth table |
| 实际 gain | 否 | 是 | `actual_gain` |
| 命中阶段 | 否 | 是/分析 | `first_hit_stage` |
| 剩余搜索耗时 | 否 | 是/权重 | `remainder_cost_ns` |
| 设计名、节点绝对 ID | 否 | 否 | 仅用于追踪 |

`first_hit_stage` 和 `actual_gain` 绝不能作为模型输入。

## 4. 外部上下文量化

### 4.1 Root fanout 上下文

| 特征 | 定义 |
|---|---|
| `root_fanout_count` | root 的总 fanout 数 |
| `root_ext_fanout_count` | 不属于当前 cut 内部结构的 fanout 数 |
| `root_po_fanout_count` | root 直接驱动 PO/latch 的数量 |
| `root_fanout_max_cone_depth` | 从 root fanout 到边界根的最大深度 |
| `root_fanout_branch_count` | root 后可达的不同外部分支数 |
| `root_fanin_c0/c1` | root 两个 fanin 的相位和局部角色 |

其中 `root_ext_fanout_count` 是最便宜、最强的外部信号之一。

### 4.2 MFFC 与共享上下文

| 特征 | 定义 |
|---|---|
| `mffc_total` | `Abc_NodeMffcInside()` 返回的 MFFC 大小 |
| `mffc_private` | 所有 fanout 都位于当前 cut 内的 MFFC 节点数 |
| `mffc_shared` | 至少有一个 fanout 位于 cut/MFFC 外的 MFFC 节点数 |
| `mffc_shared_ratio` | `mffc_shared / mffc_total` |
| `mffc_external_refs` | MFFC 节点指向外部节点的引用总数 |
| `mffc_external_refs_max` | 单个 MFFC 节点的最大外部引用数 |
| `mffc_fanout_hist` | MFFC 节点 fanout 数直方图 |

`mffc_external_refs` 能区分“看起来很大但完全私有”的锥和“数值大但大量共享”的锥。

### 4.3 外部除子与重汇聚

| 特征 | 定义 |
|---|---|
| `divs_total` | 进入组合搜索的除子总数 |
| `divs_tfi` | 来自 root TFI 的除子数 |
| `divs_fanout_bfs` | 通过外部 fanout 扩张获得的除子数 |
| `divs_external_ratio` | 外部扩张除子占全部除子比例 |
| `divs_up/un/binate` | 单节点 unate/binate 分类数量 |
| `divs_depth_hist` | 除子到 root 的深度分布 |
| `divs_reconv_pair_count` | 外部除子之间的重汇合对数量，可做有界估算 |
| `divs_truncated` | 是否触发 `ABC_RS_DIV1_MAX` 或搜索窗口上限 |

外部除子数量和质量决定 resub 是否能找到结构模式。只给 cut 内部图会遗漏这部分信息。

`divs_up/un/binate` 是 `DivsS` 的精确输出，只能用于 Late gate。Early gate 若需要类似信息，
必须使用不执行 `DivsS` 的近似统计，并在字段名上明确标记为 `approx_*`。

### 4.4 TFO 和可观测性上下文

对 root 和 MFFC 外引用节点做有界 TFO 遍历，建议最多 2-3 层或 64-128 个节点：

| 特征 | 定义 |
|---|---|
| `tfo_node_count` | 有界 TFO 节点数 |
| `tfo_po_count` | TFO 可达 PO/latch 数，可做截断标记 |
| `tfo_boundary_count` | 命中 PO、latch、高 fanout 或层数上限的边界数 |
| `tfo_max_depth` | 有界遍历最大深度 |
| `tfo_truncated` | 是否因节点/深度上限截断 |
| `tfo_reconv_count` | 外部路径重新汇合的次数 |
| `odc_root_count` | ODC 窗口根数量，仅 `F>0` 时有效 |
| `odc_care_density` | care set 中 1 的比例，仅 `F>0` 时有效 |

当前 flow 的 `F=0`，但记录这些字段可以支持未来 ODC 配置，也能描述共享和时序影响。

### 4.5 时序和层级上下文

| 特征 | 定义 |
|---|---|
| `root_level` | root 当前逻辑层数 |
| `required_level` | root 的 required level |
| `level_slack` | `required_level - root_level` |
| `fanout_required_min` | 外部 fanout 中最小的 required level |
| `fanout_level_max` | 外部 fanout 中最大的 level |
| `external_path_depth_max` | 到外部边界的最长路径 |
| `timing_critical_fanout_count` | 接近 required level 的 fanout 数 |

这些特征用于判断替换是否可能被 `fUpdateLevel` 拒绝，或是否会造成关键路径增长。

### 4.6 当前 pass 上下文

| 特征 | 定义 |
|---|---|
| `K` | cut 最大叶数 |
| `N` | 允许新增节点数 0..3 |
| `min_saved` | `resub -M` |
| `odc_levels` | `resub -F` |
| `update_level` | 是否维护层级 |
| `pass_id` | 当前是 K6、K9 还是 K12 阶段 |
| `network_node_count` | 当前网络规模 |
| `network_level` | 当前网络深度 |

这些是全局特征，不来自单个节点，但会影响成功率和 runtime。

## 5. 上下文图表示

建议将每个 cut 表示为一个带角色标记的有向异构图，而不是固定长度特征向量。

节点角色 mask：

- root
- cut leaf
- cut internal
- MFFC private
- MFFC shared
- TFI divisor
- external divisor
- external fanout
- TFO boundary

边类型：

- AIG fanin 0
- AIG fanin 1
- 反相 fanin
- 反向 fanout
- 共享引用边
- MFFC 归属边
- 外部重汇合边

节点特征：

- PI/AND/const/PO 类型
- level、reverse level、required level
- fanin/fanout 数
- root/cut/MFFC/divisor 角色
- 相位
- 真值表签名、popcount、折叠 truth-table 特征
- 是否为外部边界

边和节点数量上限建议：

```text
max_nodes = 128
max_edges = 512
max_tfo_depth = 3
```

超过限制时设置 `truncated` 标志，不能静默丢失上下文。

## 6. 函数信息编码

只用结构图不足以判断基于真值表的替换是否成功。建议加入：

- root 和除子的 truth-table popcount；
- root 与候选除子的函数关系近似特征；
- 64/128-bit 折叠函数签名；
- K<=9 时可直接使用部分或完整 truth table；
- K>=10 时使用固定随机投影或折叠签名，避免输入长度失控。

不要把完整的 `2^K` 真值表直接塞进每节点特征。K12 时单节点就是 4096 bit，
128 个节点会造成明显的带宽和推理开销。

## 7. 模型结构

第一版保持小模型：

```text
节点特征
  -> 2 层 directed GINE / GraphSAGE
  -> hidden 32 或 48
  -> root readout
  -> cut leaves / MFFC / external divisors pooling
  -> 全局 scalar MLP
  -> 输出头
```

输出头：

1. `P(actual_gain > 0)`
2. `P(gain_bucket = 1)`、`P(gain_bucket >= 2)`
3. 可选：`remainder_cost_bucket`
4. 可选：受影响边界数量或 TFO 范围回归

推荐损失：

```text
L = weighted_CE(gain_bucket)
  + lambda_cost * CE(cost_bucket)
  + lambda_scope * SmoothL1(affected_scope)
```

高增益 cut 被误剪的代价远高于低增益 cut，因此需要对 `gain >= 2` 使用更高权重。

部署前使用独立验证集做温度校准和 conformal threshold，保证“有增益 cut 被剪”的比例
低于预设风险。

## 8. 数据采集方式

采样必须在真实 mutating resub pass 中完成：

1. 决策点记录当前 cut 和外部上下文；
2. 继续执行完整 resub；
3. 应用替换；
4. 记录实际 deleted/added/gain；
5. 记录剩余搜索耗时；
6. 继续处理下一个节点。

不能只在冻结网络上采集，因为前面的替换会改变后续节点的 MFFC、fanout 和 divs。

采样字段应分为：

- `before`: 决策时可见特征；
- `action`: 是否进入深层搜索、命中哪个 Divs 阶段；
- `after`: 实际应用结果；
- `cost`: 从决策点到结束的耗时；
- `context`: 有界外部子图。

### 8.1 单条样本 schema

原型阶段使用 JSONL，字段如下；正式数据转成二进制时字段含义不变。

```json
{
  "schema_version": 1,
  "provenance": {
    "design": "i10",
    "network_hash": "...",
    "pass_id": "k12_n2",
    "sample_id": 12345
  },
  "decision": {
    "stage": "early",
    "root_id": 123,
    "local_cut_fingerprint": "...",
    "config": {
      "K": 12,
      "N": 2,
      "M": 1,
      "F": 0,
      "update_level": true
    }
  },
  "context": {
    "nLeaves": 10,
    "nMffc": 3,
    "mffcShared": 1,
    "mffcExternalRefs": 4,
    "nDivs": 35,
    "divsExternal": 8,
    "rootFanout": 2,
    "rootExtFanout": 2,
    "requiredLevel": 42,
    "rootLevel": 40,
    "levelSlack": 2,
    "tfoNodes": 17,
    "tfoBoundaries": 2,
    "tfoTruncated": false
  },
  "graph": {
    "num_nodes": 64,
    "num_edges": 118,
    "node_features": [],
    "edge_index": [],
    "edge_type": [],
    "role_mask": []
  },
  "label": {
    "status": "MATCH",
    "found_graph": true,
    "first_hit_stage": "Divs2",
    "mechanism": "double_and_or",
    "estimated_gain": 2,
    "candidate_gain": 2,
    "accepted_by_min_saved": true,
    "apply_result": "applied",
    "actual_gain": 2,
    "saved_nodes": 3,
    "added_nodes": 1,
    "reused_nodes": 0,
    "edge_delta": -2,
    "level_delta": 0,
    "replacement_depth": 2,
    "remainder_cost_ns": 1834,
    "affected_fanouts": 9,
    "affected_boundaries": 2,
    "affected_tfo_depth": 3
  }
}
```

`local_cut_fingerprint`、`design`、`root_id` 和 `network_hash` 不能作为模型输入。

### 8.2 采样生命周期

对一个 cut 的完整采样过程：

1. 运行到 Early gate，保存 Early 输入快照并启动 Early 计时；
2. 采样模式不剪枝，继续执行 `DivsS` 和 `Divs1`；
3. 运行到 Late gate，保存 Late 输入快照并启动 Late 计时；
4. 继续执行剩余搜索；
5. 保存 `first_hit_stage`、`mechanism` 和 `estimated_gain`；
6. 保存应用前节点数、边数和 root level；
7. 调用 `Dec_GraphUpdateNetwork()`；
8. 保存应用后节点数、边数和 root level，计算 actual delta；
9. 将共享 outcome 写入 Early 和 Late 两条样本；
10. 继续处理下一个节点。

Early 和 Late 样本必须分别计算 `remainder_cost_ns`：

```text
early_cost = 从 Early gate 到 cut 处理完成
late_cost  = 从 Late gate  到 cut 处理完成
```

不能用总 resub 时间代替，否则 runtime head 会学习错误的成本。

### 8.3 采样模式对网络的影响

采样阶段必须与真实 flow 使用相同的 `K/N/M/F/l` 配置，并完整应用成功替换。否则后续
样本上下文与生产网络不一致。

如果需要额外收集“本应因 `-M` 被拒绝”的候选，可以单独运行一个 `M=0` 的实验数据集，
但必须使用不同的 `pass_id`，不能与生产配置混在同一训练集中。

建议使用二进制 shard，而不是每个 cut 一个 JSON：

```text
samples_<design>_<pass>.bin
metadata.json
```

每个样本保存节点数组、边数组、role mask、global scalars、labels。原型阶段可先用 JSONL，
正式数据量上来后再转二进制。

数据划分必须按设计划分：

```text
train designs
validation designs
test designs
```

同时做 pass holdout：

```text
用 K6 训练，测试 K9/K12
用 pass 1 训练，测试 pass 2/3
```

节点 ID 和设计名不能作为模型输入。可以在数据文件中保留，仅用于跟踪和可视化。

## 9. 验证外部上下文是否真的有用

这是本方案最重要的一组实验。

### 9.1 同 cut 多上下文分析

对每个局部 cut 计算 analysis-only fingerprint：

```text
fingerprint = hash(标准化 cut 结构 + truth-table 签名)
```

这个 fingerprint 只用于数据分析，不能作为 GNN 输入。

在数据集中找出同一个 fingerprint 在不同外部上下文下的多个样本，统计：

- 成功率范围；
- gain 方差；
- 实际删除节点数方差；
- 剩余搜索耗时方差。

如果同一 cut 在不同上下文中的 gain 方差很大，就证明外部上下文必须进入模型。

### 9.2 消融实验

| 模型 | 输入 |
|---|---|
| Local-only | 只有 cut 内部图和标量 |
| Context-scalar | cut 图 + 外部上下文标量 |
| Context-graph | cut 图 + 外部 fanout/TFO 图 |
| Full | Context-graph + truth-signature + pass 参数 |

比较 AUPRC、gain recall、skip rate 和 runtime。如果 context-graph 相比 context-scalar
没有明显收益，就不值得支付 TFO 构图开销。

### 9.3 Counterfactual 实验

可选地对少量小设计做 clone-and-edit：

- 固定局部 cut；
- 改变外部 fanout 数量；
- 改变共享 MFFC 节点；
- 改变外部重汇聚；
- 重新运行 resub 并记录 gain。

这组实验用于验证模型真的学习了上下文，而不是把设计名或节点 ID 记住了。

## 10. 实现方法

### 10.1 ABC 采样与标签落地

建议新增：

```text
src/base/abci/abcResubMl.c
src/base/abci/abcResubMl.h
```

职责：

- 上下文特征提取；
- GNN 权重加载；
- 有界 TFO 遍历；
- C 端前向推理；
- threshold、fallback 和统计计数。

修改 `abcResub.c`：

1. 将 `Abc_ManResubEval()` 拆成 prepare、cheap-check、early-gate、divs-s、
   divs1、late-gate、deep-search；
2. 增加 `ResubMlDecisionStage`、`ResubMlStatus` 等明确枚举；
3. 在 Early skip 路径清理 `pData`、trav id、MFFC 标记和临时向量；
4. 为 cut/MFFC/div/sim/DivsS/Divs1/DivsD/Divs2/Divs3 分别计时；
5. 增加 sample、shadow 和 apply 三种模式；
6. sample 模式始终跑完整路径；
7. shadow 模式运行模型但始终执行完整路径；
8. apply 模式只在模型低分时 early return；
9. 统计 predicted skip、actual zero、false prune 和 retained gain；
10. 模型或权重异常时自动回退到完整 resub。

建议的数据结构：

```c
typedef enum {
    RESUB_ML_EARLY,
    RESUB_ML_LATE
} ResubMlDecisionStage;

typedef enum {
    RESUB_ML_NO_CUT,
    RESUB_ML_DIV_OVERFLOW,
    RESUB_ML_NO_MATCH,
    RESUB_ML_MATCH,
    RESUB_ML_APPLY_FAIL
} ResubMlStatus;
```

采样时要保证 `Dec_GraphUpdateNetwork()` 前后测量的是同一个 root 所对应的网络状态。
建议在应用前后分别记录：

```text
nodes_before, nodes_after
edges_before, edges_after
level_before, level_after
```

如果同一 cut 在 Early gate 被模型建议跳过，但 shadow/sample 模式仍继续执行，必须保留
“模型建议”和“实际执行”两个字段，便于后续做离线策略评估。

新增命令或参数：

```text
resub -S <dataset.bin> ...   # 采样
resub -G <model.bin> -T ...  # 启用剪枝
```

如果不想改动上游 `resub` 参数语义，可以新增 `resub_ml` 命令，内部复用原 resub 核心。

### 10.2 Python 训练管线

建议目录：

```text
ml/resub_gnn/
  parse_dataset.py
  dataset.py
  model.py
  train.py
  calibrate.py
  export_weights.py
  evaluate.py
```

处理顺序：

1. `parse_dataset.py` 校验 schema、数据类型、缺失字段和异常样本；
2. `dataset.py` 按 `decision_stage`、`K/N` 和设计分组，构造 PyG batch；
3. `train.py` 依次训练 Local-only、Context-scalar、Context-graph 和 Full；
4. `calibrate.py` 在独立 validation designs 上做温度和阈值校准；
5. `export_weights.py` 导出 C 端可读权重和 manifest；
6. `evaluate.py` 输出 candidate-level、pass-level 和设计级报告。

模型 manifest 至少包含：

```text
model_version
git_commit
dataset_hash
decision_stage
feature_schema_version
threshold
training_designs
validation_designs
```

训练前先固定数据切分并写入 manifest，避免后续调参时重复使用测试集。所有 baseline 使用
完全相同的 candidate 集合。

训练顺序建议：

1. 规则/Oracle 分析；
2. tabular GBDT；
3. Local-only GNN；
4. Context-scalar GNN；
5. Context-graph GNN；
6. 校准和 per-pass threshold；
7. C 端导出和 shadow 对比。

如果第 4 步没有明显超过 GBDT，不应直接进入复杂 GNN。Context-graph 的增量收益和额外
推理成本必须同时报告。

## 11. C 端推理和性能预算

`i10` 上一次 `resub -K 6` 约 0.15 s，约 2.7K 个候选，每个候选总预算约 50-60 us。
如果特征提取和推理超过 15-20 us/cut，剪枝系统可能无法带来净收益。

部署建议：

1. 原型先用 Python 离线验证模型质量；
2. 生产路径不依赖 PyTorch/PyG；
3. 将权重导出成静态 C 数组或简单二进制；
4. 使用小型 GNN，hidden 32/48，2 层；
5. 必要时按 64/256 节点分块计算全 AIG embedding，让重叠 cut 共享消息传递；
6. 每次接受替换后标记局部 dirty region，避免全图重算。

如果 GNN 推理无法压到预算内，使用以下退路：

```text
GNN teacher -> GBDT / MLP student -> C 端部署
```

这仍然保留 GNN 对图上下文建模的优势，但部署模型会便宜很多。

## 12. 评估方案

### 12.1 必须测量的原始数据

在训练模型前先测量：

- 每个 cut 的 cut/MFFC/div/sim/DivsS/Divs1/DivsD/Divs2/Divs3 耗时；
- 成功和失败 cut 的耗时分布；
- 真实 `gain=0/1/2+` 比例；
- 外部 fanout/shared MFFC 与 gain 的相关性；
- Oracle 全知剪枝能节省的 runtime。

当前 `timeRes1` 混合了 `DivsS` 和 `Divs1`，且 `Divs3` 计时槽不可见，必须先修正。

### 12.2 Oracle 上界

Oracle 规则：

```text
如果 actual_gain == 0，则跳过该 cut；
否则执行完整 resub。
```

这个实验给出理论 runtime 上界。如果 Oracle 只能节省很少的 runtime，说明单 cut 搜索已不是
主要成本，GNN 剪枝没有继续投入的价值。

### 12.3 模型指标

候选级：

- `AUPRC(gain > 0)`
- `false_prune_rate = skipped_positive / all_positive`
- `gain_recall = retained_gain / total_gain`
- `skip_rate`
- `overhead_us_per_cut`
- `net_saved_us_per_cut`

阶段级：

```text
net_speedup =
  (T_baseline - T_model_overhead - T_kept_resub) / T_baseline
```

设计级：

- ABC runtime；
- 完整 synth runtime；
- area；
- `stime` critical path；
- ORFS placement/route 后的最终 PPA；
- CEC 等价性。

### 12.4 基线

| 方案 | 目的 |
|---|---|
| 原始 resub | QoR/runtime 基线 |
| Oracle | 完美剪枝上界 |
| `nMffc/nDivs/fanout` 启发式 | 零模型成本基线 |
| Local-only GNN | 证明局部 cut 信息是否足够 |
| Context-wise GNN | 证明外部上下文价值 |
| GBDT/MLP | 低成本部署基线 |
| GNN + conformal | 正式候选方案 |

### 12.5 建议验收门槛

第一版建议：

- 有增益 cut 的错误剪枝率 `< 1-2%`
- retained gain `> 98%`
- skip rate `> 40%`
- 单 cut 预测开销 `< 15 us`
- resub 阶段 runtime `-20%`
- ABC total runtime `-10%`
- area 变化 `< 0.5%`
- critical path 变化 `< 1%`
- 在未见设计上保持相近指标

如果第二次迭代允许更激进：

- false prune `< 5%`
- retained gain `> 95%`
- skip rate `> 60%`
- resub runtime `-35%`

## 13. 实施阶段

### Phase 0：测量和 Oracle

- 拆分 resub 各阶段计时；
- 增加 typed status；
- 采样每 cut 的实际 gain 和剩余耗时；
- 计算 Oracle 上界和启发式基线。

### Phase 1：上下文数据

- 实现 bounded fanout/TFO context 提取；
- 记录 MFFC shared/private、外部 divs、required level；
- 导出二进制 shard；
- 完成同 cut 多上下文方差分析。

### Phase 2：离线模型

- 训练 Local-only、Context-scalar、Context-graph；
- 做 GNN 和 GBDT/MLP 对比；
- 做阈值校准和 cross-design/pass 验证。

### Phase 3：Shadow 模式

- 在 ABC 中运行 GNN，但不真正跳过；
- 验证预测和原始路径一致；
- 测量特征提取和推理实际开销。

### Phase 4：在线剪枝

- 扫 threshold；
- 完整跑 `abc_speed.script` 的三段 resub；
- 对 i10、EPFL 和 ORFS 设计做 A/B；
- 验证 CEC、area、delay 和 runtime。

## 14. 主要风险

1. **推理开销吃掉收益**
   这是最大风险。必须从第一天就把 overhead 当作硬约束。

2. **外部上下文采集本身太贵**
   TFO 遍历可能比模型推理更贵，必须做深度和节点数上限，并记录截断。

3. **标签漂移**
   前面的替换会改变后面 cut 的上下文，因此必须在真实 mutating pass 中采样。

4. **模型只记住局部 cut**
   通过 design split、context ablation 和同 cut 多上下文分析检测。

5. **功能信息不足**
   结构图不能完全表达 truth-table matching，需要适当加入紧凑函数签名。

6. **QoR 换取 runtime**
   剪枝不会破坏正确性，但会漏掉优化。必须同时约束 retained gain、area 和 critical path。

7. **模型不可用时的安全性**
   模型缺失、版本不匹配或推理异常时必须回退到完整 resub，不能影响 flow 正确性。

## 15. 交接执行清单

交接时建议按以下顺序评审，不要直接进入 GNN 模型实现：

1. **决策点评审**
   Early 和 Late gate 的位置是否与可获得的特征一致，是否真的能节省目标阶段。

2. **标签评审**
   `candidate_gain`、`actual_gain`、`accepted_by_min_saved` 和 `first_hit_stage`
   是否定义清楚，是否存在循环依赖。

3. **上下文评审**
   MFFC shared、外部 fanout、外部除子、TFO 和 required level 是否能以合理成本采集。

4. **泄漏评审**
   确认模型输入不包含设计名、节点绝对 ID、`first_hit_stage`、`actual_gain` 或
   `remainder_cost_ns`。

5. **Oracle 评审**
   先回答完美剪枝能节省多少 runtime，以及会损失多少输入样本覆盖度。

6. **数据划分评审**
   必须按设计隔离，并单独报告 cross-K 和 cross-pass 结果。

7. **收益评审**
   同时报告 skip rate、false prune rate、gain recall、overhead 和 net speedup，
   不能只看分类准确率。

建议第一阶段交付物：

- 一个可运行的 sample mode；
- 一份 JSONL schema 和 10 条人工检查样本；
- 一张各 Divs 阶段耗时表；
- 一张 gain class 分布表；
- 一张 Oracle/启发式上界表；
- 一份 context-only 与 local-only 的对比结果。

## 16. 最终建议

先不要直接训练大 GNN。第一步应完成：

1. 精确的阶段计时；
2. typed label；
3. context sample schema；
4. Oracle 和启发式上界；
5. 同 cut 多上下文增益方差分析。

如果这五步证明外部上下文对 gain 有显著影响，并且 Oracle 有足够 runtime 收益，再进入
Context-Graph GNN 训练和 C 端部署。否则应改用更便宜的上下文 GBDT，或者停止这条路线。
