# 发明专利交底书

## 一、发明名称

基于重替换搜索中间状态的低开销在线剪枝方法、电子设计自动化工具及存储介质

备选名称：

- 面向 AIG 重替换的分阶段搜索门控方法、装置及计算机可读存储介质
- 基于已计算除子分类状态的重替换剪枝方法及 EDA 工具

## 二、技术领域

本发明涉及电子设计自动化（EDA）、逻辑综合、布尔网络优化、与反图（AIG）重替换（resubstitution）以及机器学习辅助的编译优化，具体涉及在重替换搜索阶梯的特定阶段之间插入低开销预测门控，跳过高成本、低收益的剩余搜索，从而降低逻辑综合运行时间并控制面积/时序质量损失。

## 三、背景技术

### 3.1 重替换算子的计算结构

在 ABC 等逻辑综合工具中，经典 `resub` 对 AIG 的每个目标节点执行局部重替换。其单 cut 处理通常包括：

1. 生成目标节点的重汇聚 cut；
2. 计算 MFFC（maximum fanout-free cone）；
3. 收集 cut 叶、MFFC 外 TFI 节点、扇出闭包等 divisor；
4. 对 cut 的 `2^K` 个输入模式做位并行真值表仿真；
5. 依次执行常量/直连检查、Divs0、DivsS、Divs1；
6. 在允许新增节点数大于 1 时，继续执行 Divs12、DivsD、Divs2，必要时执行 Divs3；
7. 找到替换图后，在满足级数和最小增益条件时更新网络。

其中 Divs12/DivsD/Divs2 的组合搜索是主要耗时来源。大量 cut 在完成 MFFC、divisor 收集、仿真、DivsS 和 Divs1 后，仍然无法在剩余深搜中产生正的实际节点增益。对这类 cut 继续执行深搜会造成无效运行时间。

### 3.2 现有机器学习剪枝方案

已有工作尝试用机器学习预测局部逻辑优化是否有效：

- PruneX 将 Resub/Mfs2 的节点级变换抽象为“有效/无效”二分类，在算子执行前对节点一次性评分，选择 top-k 节点执行变换，并研究跨电路 OOD 泛化。
- EffiSyn 使用轻量结构/功能特征和历史评估/增益特征，对 cut 或预计算子图动态评分，剪除无效计算。
- ELF 针对 refactor 算子，用小型 MLP 和轻量 cut 特征预剪 unsuccessful cuts，并明确指出可扩展到 rewrite/resubstitution。
- 另有工作用 GNN/强化学习预测综合 recipe 的 QoR，或预测 AIG 的面积/延迟，但通常作用于 flow 级或图级，不是 resub 深搜内部的逐 cut 在线决策。

### 3.3 现有方案的技术缺陷

1. **决策点偏早**：在算子执行前或 cut 刚形成时预测，会同时跳过常量检查、Divs0、DivsS、Divs1 等便宜且成功率相对较高的搜索，容易损失本可获得的增益；或者需要更复杂的模型和上下文特征来补偿。
2. **上下文特征成本高**：MFFC 外部引用、TFO 遍历、外部 fanout 图等特征采集本身可能比模型推理更贵。实测中旧 27 维 gate 的 `MFFC/TFO` 特征使单次调用开销达到约 25 us，超过可节省的搜索时间，导致净收益为负。
3. **跨设计分布漂移**：`nDivs`、`root_level`、`level_slack` 等绝对量纲在不同设计间差异很大。固定阈值或全设计分位数归一化在 unseen 设计上不稳定；逐设计概率阈值校准又需要标签或探索，部署困难。
4. **冻结网络采样导致标签漂移**：若只在冻结网络上离线生成样本，前面的替换不会改变后续 cut 的 MFFC/divisor/上下文，训练分布与真实 mutating pass 不一致。
5. **小 pass 净收益为负**：当 pass 很小、剩余搜索时间很少时，gate 调用和特征提取成本可能超过可节省时间。若不按成本旁路，小设计会变慢。
6. **GNN 部署成本高**：图上下文、truth-table 大张量和 GNN 推理不适合 resub 每 cut 几十微秒的预算；需要更便宜的标量特征和树模型。
7. **QoR 约束不足**：只追求 skip rate 会剪掉真实增益，导致面积或时序退化；需要把 gain recall、false prune、net runtime 和 delay/area 同时纳入阈值选择和验收。

## 四、发明目的

本发明的目的在于提供一种低开销、可跨设计部署、功能等价的重替换在线剪枝方法，解决以下问题：

1. 只剪 resub 搜索阶梯中昂贵且低成功率的剩余深搜，保留便宜且高成功率的早期搜索；
2. 使用搜索过程中已经计算出的中间状态作为特征，避免额外 MFFC/TFO 图遍历；
3. 通过因果 warmup 统计实现设计内在线归一化，不使用未来行或全设计分位数；
4. 通过成本感知旁路、级联门控和 shadow/apply 一致性检查，保证净运行时间收益；
5. 通过真实 mutating pass 的 actual_gain 标签和防泄漏特征划分，提高跨设计泛化和 QoR 可控性。

## 五、技术方案

### 5.1 总体流程

一种重替换在线剪枝方法，包括：

1. 获取待优化的 AIG/布尔网络；
2. 对网络中的目标节点执行重替换搜索，所述搜索至少包括 cut 生成、MFFC 计算、divisor 收集、真值表仿真、常量/直连检查、DivsS 单除子分类和 Divs1 单节点替换搜索；
3. 在 DivsS 和 Divs1 之后、Divs12/DivsD/Divs2 之前设置 Late gate；
4. 在所述 Late gate 处采集已经由前序搜索计算出的中间状态特征，包括 unate/binate 桶大小、MFFC 大小、divisor 数量、目标节点层级、required level、level slack、真值表 popcount 中的一种或多种；
5. 使用当前 pass 前 N 个门控调用的统计量，对至少部分特征进行因果在线归一化；
6. 将归一化后的特征输入轻量树模型，得到剩余深搜产生正实际节点增益的概率；
7. 当概率低于阈值，且当前 pass 满足成本启用条件时，跳过剩余深搜；否则执行 Divs12/DivsD/Divs2；
8. 对找到的替换图执行网络更新，输出功能等价的优化网表。

### 5.2 决策点

Late gate 位于：

```text
Cut -> MFFC -> CollectDivs -> Simulate -> CheapCheck
     -> DivsS -> Divs1 -> [Late gate] -> Divs12 -> DivsD -> Divs2 -> Divs3
```

该位置的技术意义：

- 常量/直连、Divs0、DivsS、Divs1 等便宜搜索已经执行，不会因剪枝而丢失；
- DivsS 已经产生精确的 UP/UN/binate 桶，这些量是现成的，不需要额外图遍历；
- Divs1 未命中后，剩余 Divs12/DivsD/Divs2 才是主要耗时；此时预测的目标更聚焦；
- 只剪剩余深搜，不改变已经完成的等价替换，功能正确性由原 resub 的等价替换机制保证。

### 5.3 特征构造

主实施例使用 37 维特征：

#### 5.3.1 免费原始量（12 维）

| 特征 | 含义 |
---|---|
| `nLeaves` | cut 叶数 |
| `nMffc` | MFFC 大小 |
| `nDivs` | 搜索用 divisor 数 |
| `divs_overflow` | divisor 是否溢出 |
| `root_fanout_count` | 目标节点扇出数 |
| `root_level` | 目标节点逻辑层级 |
| `required_level` | 保持级数约束下的 required level |
| `level_slack` | `required_level - root_level` |
| `divs_up` | 单除子蕴含/被蕴含分类后的 UP 桶大小 |
| `divs_un` | UN 桶大小 |
| `divs_binate` | binate 桶大小 |
| `root_tt_popcount` | 目标节点真值表 popcount |

#### 5.3.2 比值特征（8 维）

```text
r_unate_frac   = (divs_up + divs_un) / (nDivs + 1)
r_binate_frac  = divs_binate / (nDivs + 1)
r_up_over_un   = divs_up / (divs_un + 1)
r_un_frac      = divs_un / (nDivs + 1)
r_divs_per_leaf = nDivs / (nLeaves + 1)
r_mffc_per_leaf = nMffc / (nLeaves + 1)
r_slack_frac   = level_slack / (required_level + 1)
r_tt_density   = root_tt_popcount / 2^K
```

#### 5.3.3 对数特征（7 维）

对 `nDivs`、`divs_up`、`divs_un`、`divs_binate`、`nMffc`、`level_slack`、`root_level` 做 `log1p`，降低长尾量纲影响。

#### 5.3.4 因果 warmup 归一化特征（10 维）

在当前 pass 的前 N 个 gate 调用中只收集统计、不剪枝。N 可取 256、512、1024 或 2000。对第 i 个待归一化原始量 `x_i`，计算：

```text
dw_x_i = log1p(x_i) - log1p(median_warmup(x_i))
```

其中 `median_warmup` 只使用当前 pass 前 N 个 gate 调用的数据，不使用未来行、全设计分位数或测试设计标签。N 个调用完成后冻结中位数，或改用 64 桶对数直方图持续更新。

待归一化列包括：

```text
nDivs, root_fanout_count, nMffc, divs_binate, divs_un, divs_up,
root_level, level_slack, root_tt_popcount, required_level
```

### 5.4 模型训练

#### 5.4.1 样本生成

采样模式必须运行与生产一致的真实 mutating resub pass：

1. 在 Early gate 和/或 Late gate 保存输入快照；
2. 继续执行完整搜索，不跳过；
3. 对找到的替换图执行网络更新；
4. 记录应用前后 AIG 节点数、边数、root level，计算 `actual_gain = nodes_before - nodes_after`；
5. 记录 `candidate_gain`、`found_graph`、`first_hit_stage`、`accepted_by_min_saved`、`apply_result`；
6. 记录从当前 gate 到 cut 处理结束的 `remainder_ns`；
7. 将同一 outcome 写入 Early/Late 两条样本，但分别计算剩余耗时；
8. 继续处理下一个节点，保持 mutating 轨迹。

#### 5.4.2 标签

主标签：

```text
y = 1 if actual_gain > 0 else 0
```

辅助标签可包括：

```text
gain_class = 0 / 1 / >=2
cost_bucket = low / middle / high
first_hit_stage = cheap / Divs1 / Divs12 / Divs2 / Divs3 / none
```

#### 5.4.3 数据划分

- 按设计划分 train/validation/test，不按随机行划分；
- 可同时做 pass holdout：K9 训练测试 K12，K6 训练测试 K9/K12；
- 设计名、节点绝对 ID、`first_hit_stage`、`actual_gain`、`remainder_ns` 不进入模型输入；
- Early 样本不得包含 DivsS 之后才产生的 `divs_up/un/binate` 精确量；
- Late 样本可以使用 DivsS/Divs1 后的精确量；
- 采样标签中的设计名应通过 `-D` 或环境变量注入，避免 flow 中 `pNtk->pName` 恒为 `netlist`。

#### 5.4.4 模型

主实施例使用 LightGBM GBDT，每个 pass（K9-N2、K12-N2）单独训练：

```text
objective = binary
num_leaves = 63
learning_rate = 0.05
min_data_in_leaf = 1000
feature_fraction = 0.8
bagging_fraction = 0.8
lambda_l2 = 1.0
num_boost_round = 250
```

训练集按设计做负样本封顶，例如每设计最多 80k 负样本；正样本全部保留。固定轮数或使用设计均衡的早停，避免极低正样本率下 AP 早停导致树数剧烈波动。可使用 3-5 个随机种子 bagging，取平均概率，并把模型分歧度作为 OOD 信号：分歧大时不剪。

#### 5.4.5 阈值

在独立 validation 设计上扫描全局概率阈值，选择满足：

```text
gain_recall >= 98%
false_prune_rate <= 1%
```

且 skip rate 最大的阈值。阈值按 pass 分别保存，不跨 K9/K12 混用。当前部署阈值示例：

```text
K9-N2 late  : 4.0945542945084444e-04
K12-N2 late : 1.029816331765795e-03
```

阈值不按设计单独校准；实验表明 per-design 概率阈值、先验校正、epsilon 探索和分位 floor/cap 在当前数据上无效或有害，因此主实施例保留全局阈值。

### 5.5 在线推理与成本控制

#### 5.5.1 C 端推理

模型导出为 LightGBM 文本格式，由 ABC 内嵌 C 代码解析为连续数组：

```text
Rsml_Node_t { feature, left, right, threshold, value }
```

预测时按树遍历，输出 raw score，再做 sigmoid：

```text
prob = 1 / (1 + exp(-raw))
```

不依赖 Python、PyTorch、PyG 或 LightGBM runtime。模型加载时校验：

- 特征维数必须为 37；
- 模型 group 与 `-K/-N` 匹配；
- gate 类型与模型匹配；
- 特征名称/顺序与 manifest 匹配；
- 阈值在 `[0,1]`。

校验失败时拒绝执行；可选地回退到完整 resub。

#### 5.5.2 小 pass 旁路

当 pass 预计 gate 调用数少于阈值，或预计剩余搜索时间小于 gate 开销的预设倍数时，不启用 gate，直接执行完整 resub。示例条件：

```text
nodes * 0.4 < 5000
```

或运行中：

```text
mean(remainder) < 10 * gate_cost
```

前者是静态估计，后者需要在线统计。小 pass 旁路避免小设计因 gate 调用成本变慢。

#### 5.5.3 级联门控

可选两级级联：

1. 第一级只用免费 tier0 特征，模型 D 先剪掉大部分明显无效 cut；
2. 幸存者才计算 tier1 的 MFFC 外部引用、side-input fanout、PO fanout 等较贵特征；
3. 第二级模型 C 对幸存者做更精确判断；
4. 仅当两级都判断为低收益时才跳过剩余深搜。

该结构把昂贵特征的成本只花在少数幸存 cut 上。离线复核中，级联 E 的净收益从 D 的 +23.32 s 提升到 +25.26 s，但 pooled gain recall 从 99.72% 降到 97.20%；应根据 QoR 约束选择 D 或 E。

#### 5.5.4 Shadow 与 Apply

Shadow 模式：

- 模型照常提取特征并预测；
- 只累计 `would-prune`，不实际跳过；
- 输出 gate 调用数、would-prune、分项耗时；
- 用于验证 C/Python 特征 parity、离线/在线 skip 一致性和开销。

Apply 模式：

- 概率低于阈值时返回剪枝；
- 统计 `pruned`、`applied`、`pass_s`、`gate_s`；
- 每条 resub_ml 调用可 append 一行机器可读统计；
- flow 的 runtime report 自动汇总。

### 5.6 可替代实施例

1. **Early gate**：在 DivsS 之前预测，剪掉 DivsS/Divs1/Divs12/DivsD/Divs2；特征不得包含精确 unate/binate 量。适合 K6-N1 等没有 Late 深搜的场景，但模型难度和 QoR 风险更高。
2. **双 gate**：Early gate 先剪明显无效 cut，Late gate 再对幸存者做低成本二次判断。
3. **不同模型**：GBDT、随机森林、MLP、小型 GNN、GBDT student；只要满足在线预算均可。
4. **不同 pass**：K6/K8/K9/K12/K16，N=0/1/2/3；每个 pass 独立模型和阈值。
5. **不同归一化**：warmup 中位数、对数直方图、指数滑动统计；不得使用未来行。
6. **不同成本条件**：节点数、预计 gate 调用数、平均 remainder、单次 gate 开销、pass 剩余时间。
7. **不同标签**：actual_gain、candidate_gain、gain_class、remainder cost、affected scope。
8. **不同部署**：CPU C 推理、ONNX、GPU 批量、编译器 intrinsic、SIMD。

## 六、有益效果

本方法的有益效果主要体现在工程可落地的运行时间收益、低部署开销和可控制的 QoR 风险。

| 工程效果 | 关键数据 | 说明 |
|---|---:|---|
| resub 阶梯加速 | **-16.67%** | OpenTitan ASAP7，`1.86 s -> 1.55 s` |
| K12-N2 pass 加速 | **-34.51%** | `1.42 s -> 0.93 s`，主要收益来源 |
| 离线 LODO 净收益 | **+23.32 s** | 旧上下文 gate 为 `-14.63 s`，免费 Late gate 转正 |
| pooled gain recall | **99.72%** | 10 个 holdout 设计，`deep_ran=1` |
| false prune rate | **0.20%** | 保留绝大多数真实增益 |
| 芯片面积 | **-1.225%** | OpenTitan，`10266.915 -> 10141.090 um^2` |
| gate 部署开销 | **约 2-7 us/call** | 37 维标量特征，C 端树推理，无 Python/GPU |
| 功能检查 | **0 problems** | OpenTitan 两组 `synth_check` 均通过 |

**降低深搜开销**：Late gate 放在 DivsS/Divs1 之后、Divs12/DivsD/Divs2 之前，只剪昂贵且低成功率的剩余深搜，保留常量检查、Divs0、DivsS、Divs1 等便宜搜索。K12 的剩余搜索最贵，因此加速最明显；K9 剩余搜索较便宜，gate 开销占比高，需按 pass 启用。离线 LODO 中，旧上下文 gate 虽然剪得更多，但特征采集开销使净收益为负；本方法用免费中间状态换来更高的净收益和 gain recall。

**部署开销低**：主实施例只使用 gate 处已经计算出的 37 维标量特征，不执行 MFFC/TFO 图遍历；模型导出为平铺树数组，由 ABC 内嵌 C 代码推理，不依赖 Python、PyTorch、PyG 或 LightGBM runtime。单次 gate 开销约 2-7 us/call，具体随缓存和设计变化。小 pass 旁路、shadow 模式、模型校验和统计报告降低了工程接入风险。

**QoR 可控**：阈值在按设计隔离的 validation 上按 `gain_recall>=98%`、`false_prune<=1%` 选择，实际 LODO 达到 99.72%/0.20%。OpenTitan 面积下降 1.225%，但同一阶段 `stime` 延迟增加 9.04%，说明当前阈值更偏向面积/运行时间；工程上可通过 timing-aware 阈值、per-pass 回退、shadow 监控和级联门控把延迟纳入约束。28 个 ASAP7 设计中 7 个面积下降、15 个基本不变、6 个上升，说明收益与风险都依赖设计，不能把单设计结果写成普遍保证。

**工程可落地**：方法与现有 ABC resub 流程共用同一引擎和等价替换机制，剪枝只跳过“尝试”，不引入未验证的逻辑修改。小 pass 旁路避免小设计净负收益；shadow/apply 双模式支持上线前一致性检查；模型缺失、维数不匹配或阈值非法时可拒绝执行或回退完整 resub；统计报告可直接接入综合 flow。

## 七、具体实施方式

### 实施例 1：K12-N2 Late gate（主实施例）

输入：ASAP7 OpenTitan，ABC 经典 AIG 流程，K12-N2 resub。

步骤：

1. 运行至 Late gate。此时已完成 cut、MFFC、divisor 收集、仿真、DivsS、Divs1。
2. 读取 `nLeaves=...`、`nMffc`、`nDivs`、`divs_up/un/binate`、`root_fanout_count`、`root_level`、`required_level`、`level_slack`、`root_tt_popcount`。
3. 计算 8 个比值、7 个 `log1p`、10 个 `dw_*`。
4. 前 256 个 gate 调用只收集中位数，不剪枝；之后冻结中位数。
5. 输入 37 维 LightGBM 模型，阈值 `1.029816331765795e-03`。
6. 若 `prob < threshold` 且 pass 不满足小 pass 旁路条件，则跳过 Divs12/DivsD/Divs2；否则继续。
7. 对找到的替换图执行 `Dec_GraphUpdateNetwork`。
8. 输出统计：`calls`、`pruned`、`applied`、`pass_s`、`gate_s`。

### 实施例 2：K9-N2 与 K12-N2 分 pass 模型

K9 和 K12 分别训练、分别设置阈值：

```text
K9  model: k9_n2_late.t0c_deploy.txt,  threshold 4.0945542945084444e-04
K12 model: k12_n2_late.t0c_deploy.txt, threshold 1.029816331765795e-03
```

K9 的剩余搜索 cheaper，gate 开销占比更高；K12 的剩余搜索更贵，收益更大。分 pass 模型避免用一个模型同时服务不同搜索预算。

### 实施例 3：免费特征第一级、上下文特征第二级的级联

第一级模型 D 只使用 12 个免费原始量 + 比值/log + warmup 特征，先剪掉约 87.9% 的明显无效 cut。幸存者再计算 `mffc_ext_refs`、`mffc_side_inputs`、`side_input_fanout_sum`、`root_po_fanout_count` 等 tier1 特征，由第二级模型 C 判断。两级都低分才剪。该实施例适合对 QoR 要求略低、但希望最大化 net runtime 的场景。

### 实施例 4：Early/Late 双 gate

Early gate 在 DivsS 前使用 cut、MFFC、divisor、真值表 popcount 等不包含精确 unate/binate 的特征，剪掉明显无效 cut；Late gate 再使用 DivsS 后的精确桶大小做二次判断。Early 和 Late 样本分别记录 `remainder_ns`，不能混用。该实施例适合 K6-N1 或希望进一步降低 Late gate 调用数的场景。

### 实施例 5：采样与训练

1. 用 `resub_ml -s` 跑真实 mutating pass；
2. 每个 cut 写 Early/Late 两条样本；
3. 记录 `actual_gain`、`candidate_gain`、`first_hit_stage`、`apply_result`、`remainder_ns`；
4. 按 design 分割，按 pass 分组；
5. 训练 LightGBM，固定 250 轮，负样本按设计封顶 80k；
6. 在 validation 上按 `gain_recall>=98%`、`false_prune<=1%` 选全局阈值；
7. 导出 C 模型，记录 manifest：模型版本、git commit、dataset hash、feature schema、threshold、训练/验证设计。

### 实施例 6：异常回退与监控

- 模型文件缺失、特征维数不匹配、模型 group 不匹配、阈值非法时，拒绝执行或回退完整 resub；
- shadow 模式先验证 would-prune 与离线 skip 的一致性；
- 统计 `net_saved_us_per_cut`、`gain_recall`、`false_prune`、`skip_rate`、`overhead_us_per_cut`；
- 当 pass 平均 remainder 小于 gate cost 的预设倍数时自动旁路；
- 当模型分歧度/OOD 分数超过阈值时不剪。

## 八、权利要求书（建议稿）

### 权利要求 1

一种逻辑综合中的重替换在线剪枝方法，其特征在于，包括：

获取与反图 AIG 中的目标节点和对应的 cut；

对所述目标节点执行重替换搜索，所述重替换搜索至少包括：计算所述 cut 的最大无扇出锥 MFFC，收集 divisor，对所述 cut 进行真值表仿真，执行单除子分类 DivsS 和单节点替换搜索 Divs1；

在所述 DivsS 和 Divs1 之后、多节点组合深搜之前，采集由前序搜索已经计算出的中间状态特征，所述中间状态特征至少包括 unate 桶大小、unate 负桶大小、binate 桶大小、MFFC 大小、divisor 数量、目标节点层级、required level、level slack 和真值表 popcount 中的一种或多种；

使用当前 pass 的前 N 个门控调用的统计量，对至少部分所述中间状态特征进行因果在线归一化，其中 N 为正整数，所述统计量不使用当前门控调用之后的样本；

将归一化后的中间状态特征输入轻量树模型，得到剩余多节点组合深搜产生正实际节点增益的概率；

当所述概率低于阈值，且当前 pass 满足成本启用条件时，跳过所述剩余多节点组合深搜；否则执行所述剩余多节点组合深搜；

对所述重替换搜索找到的替换图执行网络更新，得到功能等价的优化网表。

### 权利要求 2

根据权利要求 1 所述的方法，其特征在于，所述剩余多节点组合深搜包括 Divs12、DivsD 和 Divs2 中的至少一种；当新增节点数上限 N 为 2 时，不执行 Divs3。

### 权利要求 3

根据权利要求 1 所述的方法，其特征在于，所述中间状态特征包括 12 个免费原始量、8 个比值特征、7 个对数特征和 10 个因果 warmup 归一化特征，共 37 维。

### 权利要求 4

根据权利要求 1 所述的方法，其特征在于，所述因果在线归一化包括：

在当前 pass 的前 N 个门控调用中只收集统计量、不执行剪枝；

对每个待归一化原始量计算 `log1p(x) - log1p(median_warmup(x))`，其中 `median_warmup(x)` 仅由所述前 N 个门控调用的原始量得到；

在所述前 N 个门控调用完成后冻结所述中位数，或使用对数直方图持续更新所述中位数。

### 权利要求 5

根据权利要求 1 所述的方法，其特征在于，所述成本启用条件包括以下至少一种：

当前 pass 的预计门控调用数小于第一阈值；

当前 pass 的预计剩余搜索时间小于单次门控开销的预设倍数；

当前 pass 的平均剩余搜索时间小于单次门控开销的预设倍数。

### 权利要求 6

根据权利要求 1 所述的方法，其特征在于，还包括级联门控：

第一级门控仅使用在 DivsS/Divs1 处已经计算出的免费特征，对第一级判断为低收益的 cut 执行剪枝；

对第一级门控的幸存 cut，采集 MFFC 外部引用、side-input fanout、PO fanout 中的至少一种上下文特征；

第二级门控使用所述上下文特征对所述幸存 cut 进行第二次判断；

仅当第一级和第二级均判断为低收益时，跳过所述剩余多节点组合深搜。

### 权利要求 7

根据权利要求 1 所述的方法，其特征在于，所述轻量树模型为 LightGBM GBDT；模型文件被解析为连续数组，预测时在 EDA 工具内部以 C 语言遍历树节点，不依赖 Python 运行时或 LightGBM 运行时。

### 权利要求 8

根据权利要求 1 所述的方法，其特征在于，还包括 shadow 模式：

在 shadow 模式下，提取特征并计算概率，但仍然执行完整重替换搜索；

累计 would-prune 数量、门控调用数和分项耗时；

将 shadow 模式的 would-prune 比例与离线评估的 skip rate 进行一致性校验。

### 权利要求 9

根据权利要求 1 所述的方法，其特征在于，所述轻量树模型的训练样本通过真实 mutating resub pass 生成：

在 Early gate 和/或 Late gate 保存输入快照；

继续执行完整重替换搜索并应用找到的替换图；

记录应用前后 AIG 节点数、边数、层级，得到 actual_gain；

记录 candidate_gain、found_graph、first_hit_stage、apply_result 和 remainder_ns；

将同一 outcome 写入 Early 样本和 Late 样本，并分别计算剩余搜索耗时。

### 权利要求 10

根据权利要求 1 所述的方法，其特征在于，所述阈值通过以下方式确定：

在按设计隔离的 validation 集上扫描全局概率阈值；

选择满足 gain recall 不低于 98%、false prune rate 不高于 1% 且 skip rate 最大的阈值；

K9-N2 和 K12-N2 分别使用不同的模型和阈值。

### 权利要求 11

根据权利要求 1 所述的方法，其特征在于，还包括模型校验与回退：

校验模型特征维数、模型 group、gate 类型、特征名称顺序和阈值范围；

当校验失败时，拒绝执行所述重替换在线剪枝，或回退到完整重替换搜索。

### 权利要求 12

一种电子设计自动化工具，包括存储器和一个或多个处理器，所述存储器存储计算机程序，所述处理器执行所述计算机程序时实现权利要求 1 至 11 中任一项所述的方法。

### 权利要求 13

一种非临时计算机可读存储介质，其上存储有计算机程序，所述计算机程序被处理器执行时实现权利要求 1 至 11 中任一项所述的方法。

### 权利要求 14

一种重替换剪枝系统，包括：

重替换搜索模块，用于执行 cut 生成、MFFC 计算、divisor 收集、真值表仿真、DivsS 和 Divs1；

特征提取模块，用于在 DivsS/Divs1 之后、多节点组合深搜之前，采集已计算出的中间状态特征；

在线归一化模块，用于使用当前 pass 前 N 个门控调用的统计量对至少部分特征进行因果归一化；

树模型推理模块，用于输出剩余深搜产生正实际节点增益的概率；

剪枝控制模块，用于在概率低于阈值且满足成本启用条件时跳过剩余深搜；

网络更新模块，用于对找到的替换图执行网络更新。

## 九、附图说明

建议附图：

1. 图 1：AIG resub 单 cut 处理流程及 Late gate 位置；
2. 图 2：DivsS/Divs1 后的 UP/UN/binate 桶与剩余深搜的关系；
3. 图 3：37 维特征分层（12 原始量、8 比值、7 log、10 warmup）；
4. 图 4：采样、训练、导出、C 端推理、shadow/apply 的系统结构；
5. 图 5：OpenTitan 基线与 ML 的 resub 阶梯时间、面积、延迟对比；
6. 图 6：LODO 中 A/C/D/E 四种配置的净收益对比；
7. 图 7：小 pass 旁路和级联门控的决策流程。

## 十、检索与规避提示

### 10.1 最接近的现有技术

- PruneX，arXiv:2309.03208，2023：Resub/Mfs2 无效节点变换学习剪枝，算子执行前一次性 top-k 选择，GCNN+多头 MLP，OOD 泛化。
- EffiSyn，ICCAD 2023，DOI:10.1109/ICCAD57390.2023.10323902：轻量结构/功能特征、历史评估/增益特征、动态评分剪枝，drw 实例。
- ELF，DAC 2025，arXiv:2508.08073：refactor cut 分类预剪，6 维轻量特征，小 MLP，per-design mean-variance normalization，明确可扩展 resubstitution。
- DAG-Aware Synthesis Orchestration，TCAD 2024：node-level 多优化编排，非 ML 剪枝。
- SNS v2、LOSTIN、MTLSO、OpenLS-DGF、Bulls-Eye：flow 级/QoR 预测，不是 resub 深搜内部 gate。

### 10.2 最接近专利

- WO2026049839A1，GDM Holding，Performance-driven logic optimization for logic synthesis：ML 预测 AIG area/delay，XGBoost。
- WO2026106925A1，Synopsys，Machine-learning-aided logic synthesis using do-not-care-based backpropagation。
- EP4742079A1，GDM Holding，Resynthesis for post-mapping optimization。
- US20250045492A1，MERL，Agile Hardware Implementation System with Learning-Based Synthesis Assistance。
- US11010511B2，Synopsys，Scalable boolean methods in a modern synthesis flow：Boolean difference based resubstitution。
- TWI880196B，TSMC，Method of executing design flow with machine learning technique。

### 10.3 规避与撰写建议

1. 不要把“用机器学习预测 resub 是否成功并剪枝”作为独立权利要求，PruneX 已覆盖大方向。
2. 不要把“轻量 cut 特征 + 小模型 + recall 约束”作为唯一区别，ELF 已覆盖 refactor 并明确可扩展。
3. 把区别集中在：
   - Late gate 的具体位置：DivsS/Divs1 后、Divs12/DivsD/Divs2 前；
   - 使用搜索过程已经产生的 unate/binate 桶、MFFC/divisor/level/slack/popcount 等免费中间状态；
   - 因果 warmup 中位数归一化，不使用未来行；
   - 小 pass 成本旁路和免费->上下文级联；
   - 真实 mutating pass 的 actual_gain 监督和 early/late 防泄漏；
   - C 端低开销树推理和 shadow/apply 一致性。
4. 说明书中主动区分 PruneX/EffiSyn/ELF，强调本发明不是算子前一次性分类，而是在便宜搜索已经完成后、昂贵深搜之前做在线门控。
5. 用实验数据证明“旧上下文 gate 净负、免费 Late gate 净正且 gain recall 更高”的非显而易见技术效果。
6. 对“时序退化”不要隐瞒；在从属权利要求中写 timing-aware 回退、per-pass 阈值、shadow 监控和 QoR 约束。
7. 正式申请前补查 PruneX/EffiSyn/ELF 对应专利族，特别是 Huawei/USTC/HKUST/MERL/Synopsys/GDM。

## 十一、待补充事项

1. **时序**：OpenTitan t0c 版 `stime` 延迟 +9.04%，需要 timing-aware 阈值、延迟约束特征或按 pass 回退，才能声称“保持时序”。
2. **多设计 CEC**：ASAP7 全设计尚未逐一形式验证；需要至少对代表设计做 CEC/等价性检查。
3. **QoR 方差**：`epfl_arith_div` 面积 +14.886%，`vga_lcd` +1.956%，需要 per-design shadow 和阈值保护。
4. **K9 特征一致性**：当前 C 端 `r_tt_density` 对 K9/K12 都按 4096 计算，训练脚本 K9 按 512 计算；实施前需统一。
5. **Early gate 契约**：当前代码统一构建 37 维，但文档/脚本仍提 24/27 维 early 模型；需固定特征契约。
6. **真实设计名**：采样器 `-D`/`-X` 尚未提供，数据扩充时需从 flow 注入设计名和 per-pass 上限。
7. **专利检索**：Google Patents 全文页限流，CNIPA 未查；正式申请前需代理人补做权利要求级检索。
8. **发明人/申请人**：确认职务发明、合作单位、AI 辅助代码的 human inventorship。

## 附录 A：实验数据来源

| 数据 | 路径 |
---|---|
| 原始 idea | `/home/gy/Desktop/yosys/abc/2025_10_25_resub_idea.md` |
| 训练计划 | `/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/training_plan.md` |
| 进展 | `/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/2026-11-02_resub_ml_progress.md` |
| 效率复核 | `/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/2026-11-02_pruning_efficiency_fix.md` |
| LODO 汇总 | `/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/exp/results_summary.txt` |
| OpenTitan 基线 | `/home/gy/Desktop/syn_work/flow/outdir/asap7/DE30_opentitan_resub/DE30_opentitan_resub/runtime.log` |
| OpenTitan ML | `/home/gy/Desktop/syn_work/flow/outdir/asap7/DE30_opentitan_resub_cut/DE30_opentitan_resub_cut/runtime.log` |
| OpenTitan ML 统计 | `/home/gy/Desktop/syn_work/flow/outdir/objects/asap7/DE30_opentitan_resub_cut/DE30_opentitan_resub_cutS/resub_ml_stats.txt` |
| OpenTitan 面积/延迟 | `/home/gy/Desktop/syn_work/flow/outdir/logs/asap7/DE30_opentitan_resub*/1_2_yosys.log` |
| DE20 旧模型 | `/home/gy/Desktop/syn_work/flow/outdir/asap7/DE20_opentitan_resub/opentitan_without_resub_test/runtime.log` |
| DE20 基线 | `/home/gy/Desktop/syn_work/flow/outdir/asap7/DE20_opentitan_resub_without_cut/opentitan_without_resub_test_cut/runtime.log` |

## 附录 B：代码位置

| 模块 | 文件 |
---|---|
| 采样/apply 命令 | `src/base/abci/abcResubMl.c` |
| 模型解析/推理 | `src/base/abci/abcResubMlModel.c`、`abcResubMlModel.h` |
| resub 引擎 hook | `src/base/abci/abcResub.c:1977`、`:2009` |
| 导出 manager | `src/base/abci/abcResubInt.h` |
| t0c 训练 | `/home/gy/Desktop/lightGBM/train_t0c.py` |
| t0c 模型 | `/home/gy/Desktop/lightGBM/models/k9_n2_late.t0c_deploy.txt`、`k12_n2_late.t0c_deploy.txt` |
| flow 脚本 | `/home/gy/Desktop/syn_work/flow/scripts/abc_speed.script` |
| 统计解析 | `/home/gy/Desktop/syn_work/flow/scripts/parse_resub_stats.py` |
