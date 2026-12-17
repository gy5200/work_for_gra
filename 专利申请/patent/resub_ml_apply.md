# ABC 新算子 `resub_ml -a`：resub LightGBM 在线剪枝

> 本文只记录新增的**部署/剪枝算子** `resub_ml -a`。  
> 采样模式 `resub_ml -s` 的字段、JSONL schema、Oracle 统计见 [resub_ml.md](resub_ml.md)。

## 1. 作用

`resub_ml -a` 在经典 `resub` 流程中插入一个 LightGBM 二分类剪枝门：

```text
P(cut 最终 actual_gain > 0) < threshold  ==>  跳过昂贵的深搜
```

被剪掉的是 Late gate 之后的：

```text
Divs12 / DivsD / Divs2 / Divs3
```

Early gate 被启用时，被剪掉的是：

```text
DivsS / Divs1 / Divs12 / DivsD / Divs2 / Divs3
```

因此只有模型认为收益大的 cut 才会继续进入完整 resub 搜索。

## 2. 命令接口

```text
usage: resub_ml -a -m <model.txt> -t <prob> [-g early|late] [-w] [-KNMF <num>] [-lzv]
```

示例：

```text
resub_ml -a -g late -K 12 -N 2 \
  -m /home/gy/Desktop/lightGBM/models/k12_n2_late.spw1_ss1.txt \
  -t 7.491380959555752e-05
```

关键参数：

| 参数 | 含义 |
|---|---|
| `-a` | 进入 apply/deployment 模式 |
| `-m <file>` | LightGBM v4 文本模型，必填 |
| `-t <prob>` | 概率阈值，必填；`prob < t` 时剪掉该 cut |
| `-g early\|late` | 剪枝门位置，默认 `late` |
| `-w` | **shadow 模式**：模型照常预测并计数，但永不剪枝 |
| `-K/-N/-M/-F/-l/-z` | 与经典 `resub` 参数逐一对齐 |

注意：`-m` 与 `-t` 只在 `-a` 模式有效；`-t` 未显式提供时命令会报 usage 错误。
加载模型时会校验特征维数与 `-g` 匹配（late=27、early=24），
模型 group 与 gate 不一致时直接拒绝执行。

## 3. 当前模型与阈值

模型来自 `/home/gy/Desktop/lightGBM/models/`，必须保证模型 group 与 `-K/-N` 一致。

### Late gate

| group | 模型文件 | 阈值 |
|---|---|---:|
| `k9_n2_late` | `k9_n2_late.spw1_ss1.txt` | `0.0009625330508304194` |
| `k12_n2_late` | `k12_n2_late.spw1_ss1.txt` | `7.491380959555752e-05` |

### Early gate

| group | 模型文件 | 阈值 |
|---|---|---:|
| `k9_n2_early` | `k9_n2_early.spw1_ss1.txt` | `1.3541577943845647e-06` |
| `k12_n2_early` | `k12_n2_early.spw1_ss1.txt` | `3.572012820499384e-06` |

## 4. 实现位置

| 文件 | 作用 |
|---|---|
| [src/base/abci/abcResubMl.c](src/base/abci/abcResubMl.c) | `resub_ml` 命令、`Rsml_ApplyGate`、apply 主循环 |
| [src/base/abci/abcResubMlModel.c](src/base/abci/abcResubMlModel.c) | LightGBM 文本模型解析与 GBDT 推理 |
| [src/base/abci/abcResubMlModel.h](src/base/abci/abcResubMlModel.h) | 模型与树的 C 结构 |
| [src/base/abci/abcResubInt.h](src/base/abci/abcResubInt.h) | resub 引擎对外暴露的 `Abc_ManRes_t` 与 ML gate 回调 |
| [src/base/abci/abcResub.c](src/base/abci/abcResub.c) | Early/Late gate hook |
| [src/base/abci/abc.c](src/base/abci/abc.c) | 命令注册到 `Synthesis` 组 |

核心入口：

- apply gate：[abcResubMl.c:441](src/base/abci/abcResubMl.c:441)
- apply 主循环：[abcResubMl.c:517](src/base/abci/abcResubMl.c:517)
- 命令解析：[abcResubMl.c:991](src/base/abci/abcResubMl.c:991)
- 模型推理：[abcResubMlModel.c:208](src/base/abci/abcResubMlModel.c:208)
- Early hook：[abcResub.c:1977](src/base/abci/abcResub.c:1977)
- Late hook：[abcResub.c:2009](src/base/abci/abcResub.c:2009)

## 5. 在线决策逻辑

`Rsml_ApplyGate` 的流程：

1. 判断当前是 Early 还是 Late gate，只处理用户选择的那一侧。
2. 采集对应 gate 的特征向量。
3. `Rsml_ModelPredictRaw` 计算 GBDT raw score。
4. 输出概率：

```text
prob = sigmoid(raw_score)
```

5. 若 `prob < threshold`：正常模式返回 1（跳过深搜）；
   shadow 模式（`-w`）只累计 `nWouldPrune`，返回 0 继续完整搜索。

gate 累计耗时（特征提取+推理）由 `timeGate` 记录，结束时打印
`gate overhead` 与 `us/gate-call`，供部署预算核对。

## 6. 特征向量

### Early gate：24 维

```text
feat_nLeaves
feat_gate_reached
feat_nMffc
feat_nDivs
feat_divs_overflow
feat_root_fanout_count
feat_root_po_fanout_count
feat_root_level
feat_required_level
feat_level_slack
feat_mffc_ext_refs
feat_mffc_side_inputs
feat_side_input_fanout_sum
feat_root_tt_popcount
feat_tfo_node_count
feat_tfo_po_count
feat_tfo_max_depth
feat_tfo_truncated
feat_K
feat_N
feat_M
feat_F
feat_update_level
feat_use_zeros
```

### Late gate：27 维

在 Early 特征基础上增加 DivsS 输出：

```text
feat_divs_up
feat_divs_un
feat_divs_binate
```

这三个字段只在 Late gate 可见，Early 模型不会读取，避免特征泄漏。

## 7. 模型加载

- 不依赖 LightGBM 运行时库。
- 读取 `Booster::SaveModel` 生成的 v4 文本模型。
- 只解析 GBDT 需要的字段：`num_leaves`、`split_feature`、`threshold`、`left_child`、`right_child`、`leaf_value`。
- 原始输出为 GBDT margin，ABC 端统一做 `sigmoid(raw)` 得到概率。

## 8. Flow 集成

新增脚本：

```text
/home/gy/Desktop/syn_work/flow/scripts/abc_speed_resub_apply.script
```

脚本对 K9/K12 使用 `resub_ml -a`，K6 保留原 `resub`：

```text
resub -K 6
rewrite -z
resub_ml -a -g late -K 9 -N 2 ... -t 0.0009625330508304194
refactor -z
resub_ml -a -g late -K 12 -N 2 ... -t 7.491380959555752e-05
rewrite -z
balance
```

命令行覆盖方式：

```bash
cd /home/gy/Desktop/syn_work/flow
ABC_SCRIPT=abc_speed_resub_apply.script \
ABC_EXE=/home/gy/Desktop/yosys/abc/abc \
make synth
```

## 9. 已验证内容（2026-11-02 更新：shadow 模式 + A/B 实测）

### 9.1 编译与 smoke

- `make abc -j2 CC=gcc CXX=g++` 编译通过。
- `resub_ml -h` 正常输出用法。
- `i10.aig` smoke：
  - 基线 `resub -K 12 -N 2`：gain 598。
  - `resub_ml -a -g late`：落地 456 个替换。
  - `resub_ml -a -g early`：落地 478 个替换。
- `bar.aig` 上 late/early 均无 crash。
- C 模型推理与 Python LightGBM 首行 raw score 一致。

### 9.2 正确性（CEC）

- `i10`：基线 `resub -K 12 -N 2` 与 `resub_ml -a -g late` 输出
  `cec` 等价（剪枝只损失优化机会，不破坏功能）。
- 最终节点数：基线 2077 vs ML 2099（+1.06%，被剪掉的 405 个 cut 中
  有少量真实增益）。

### 9.3 shadow 模式实测（i10，跨设计场景）

shadow 模式（`-w`）回答两个问题：模型在此设计上想剪多少、gate 本身多贵。

| pass | gate 调用 | would-prune | 占比 | gate 开销 |
|---|---:|---:|---:|---:|
| K12-N2 late | 879 | 400 | 45.5% | 0.017 s（19.2 µs/call） |
| K9-N2 late  | 850 | 608 | 71.5% | 0.027 s（32.0 µs/call） |

注意这是**训练设计 netlist 之外的另一个设计**（i10）——skip 率
45–72% 远低于训练设计的 97.8/98.3%，符合预期：单设计训练的模型在
跨设计场景判别力下降（§16 限制的实证）。作为对照，i10 上的净收益：

| pass | 基线 | resub_ml -a | 差 |
|---|---:|---:|---:|
| K12-N2 | 0.24 s | 0.23 s | -4% |
| K9-N2  | 0.20 s | 0.21 s | **+5%（变慢）** |

gate 开销 19–32 µs/call 中，特征提取（MFFC/TFO 遍历）占大头，
纯树遍历推理只有 1–4 µs（见 lightGBM/c_export bench）。i10 上
被剪 cut 的深搜均值不高，K9 出现净负收益；结论：**跨设计部署
当前不可行，模型必须用多设计数据重训后才有意义**（与训练计划
§16/§17 一致）。

### 9.4 online vs offline 一致性

shadow 的 would-prune 计数与离线 valid 集的 skip_rate 语义相同，
可在多设计重训后作为 deployment 前的一致性检查：
`shadow would-prune% ≈ 离线 skip_rate`（±few %，因采样轨迹差异）。

### 9.5 归因更正（2026-11-02 复核）：训练数据实为多设计混合

§9.3/§9.4 曾把 i10 失效归因为"单设计模型跨设计泛化差"。复核训练数据后
发现归因需要更正：

- `resub_capture/` 的 27 个 `*_batch.tcl` 采样文件**各自是一个真实设计**
  （EPFL 20 + opencores 7），但采样时 flow 的 `DESIGN_NAME` 恒为
  `netlist`，所有样本 `design` 字段同名，被 parse_dataset.py 合并成
  `netlist__*.jsonl`。**V1 模型实际是 27 设计混合训练的**；
- 混合切分下模型在所有（见过的）设计上 gain_recall≈100%，包括 EPFL 和
  opencores——特征有跨设计判别力；
- i10 失效的真正原因：**i10 不在 27 设计训练集内**（真正的 unseen
  design），且其特征分布（side_input_fanout_sum 均值 60 vs 训练分布
  均值 3.6 万、正样本率 6.6% vs 0.08%）落在训练覆盖之外；
- 另一个后果：V1 的 97.8% skip 被 minsoc（68% 样本、近零正样本率）
  抬高；难设计（mem_ctrl/i2c）实际 skip 只有 63-77%。

结论不变：当前模型不可跨设计部署；但"模型只会记单一设计"的说法不成立，
问题重新定位为 **(a) 设计标签丢失导致无法 design holdout、(b) 训练集被
单一大设计主导、(c) 覆盖外的设计（i10 类）无保护**。修复路径见
training_plan.md「V1 补充」节：修采样标签 → 按设计切分 → 配额重采样 →
i10 入 holdout。

### 9.6 tier0 gate 部署与模型数组平铺化（2026-11-03，Claude 实施记录）

按 `2026-11-02_pruning_fix_summary.md` 的 P0/P1 落地，并把 gate 推理
重写为平铺数组。以下为实施后的实测结论。

**gate 改造（abcResubMl.c）**

- gate 特征从 27 维（含 MFFC/TFO 遍历）换成 37 维 t0c：12 个免费原始量
  + 8 个比值 + 7 个 log1p + 10 个 warmup 归一化（前 256 个 gate call 收
  中位数，`dw_x = log1p(x) − log1p(med)`）；`Rsml_ContextMffc` /
  `Rsml_ContextTfo` 不再从 apply 路径调用（采样器保留）；
- warmup 期间不剪枝不计数；小 pass 旁路（>5000 调用后停 gate）；
- 模型/gate 维数校验改为 37；顺带修了模型解析器 bug：
  `max_feature_idx` 在 header 行、旧解析器跳过 header 导致特征数恒报 27。

**gate 分项计时（P0-2，仅 shadow 模式开启）**

每 gate call 4 次 `clock()` 本身就有 ~2 µs 成本，因此分项计时只在
`-w` shadow 模式启用，生产 apply 不受仪表拖累。i10 K12 late（879
calls，3 轮稳定）：

```text
raw 4.4us  feat 4.5us  pred 14.1us  warmup 1.4us   -> 合计 ~24.4 us/call
```

同机 A/B（应用模式，无计时污染）：基线 0.24 s → resub_ml 0.21–0.22 s，
CEC 等价，节点数 2110（+1.59%），5 轮稳定。C↔Python 特征向量逐元素
parity 4.4e-6，shadow 与离线 skip 率 67.30% 双侧一致。

**模型数组平铺化（abcResubMlModel.c/h 重写）**

- 加载后把每棵树平铺进**单个连续 `Rsml_Node_t` 数组**（16 B/节点：
  feat/left/right/thr/value），预测循环从"每节点 5 个分散 malloc 数组"
  变成单数据流；解析阶段数组全部释放；
- 途中修复一个格式理解错误：LightGBM 子节点是**不对称的**（左叶右内部
  节点很常见，树 0 中即有 8 处），第一版"左右同为叶子"的假设导致
  segfault，改为逐子节点内联发射；
- 平铺后决策 parity：would-prune 420/879、67.42% scored，与平铺前逐位
  一致；CEC 等价，A/B 维持 0.24 → 0.21/0.22 s。

**关键发现：pred 没有变快（~15 µs），瓶颈是分支预测而非缓存**

模型为 leaf-wise 生长，**最大树深 34**（非平衡二叉树），每次预测实走
250 树 × ~15–25 层数据依赖的间接跳转。平铺解决了局部性（260 KB 全在
L2 内），但每次比较走哪边由特征值随机决定，**分支预测失败主导耗时**。
float 比较微优化无效果。perf 在此 VM 不可用（PMU 受限），未能进一步
确认，但 ~3 ns/跳转与 mispredict 画像吻合。

**结论与候选实验**

1. 平铺化保留：布局正确、代码更简单、为后续优化铺路；
2. "pred 降到 2–3 µs"的假设不成立于 leaf-wise 深树。要让 pred 真正
   降下来，候选方案是**训练时限制 `max_depth`（如 8）**，用少量精度
   换浅树（配合固定轮数重训后验证 AP/skip 损失），列为下一轮实验；
3. 当前 ~25 µs/call 在 K12 late 预算（~50–80 µs/cut）下占 20–30%，
   i10 端到端仍是净正收益，可先按现状部署；
4. 剩余优化空间在 feat/raw 段（~9 µs，其中一半是 `log1p` 调用，可查表
   化），优先级低于 max_depth 实验。

### 9.7 实战 A/B：jpeg 全 flow（2026-11-04，Claude 实测）

脚本 `abc_speed_resub_apply.script` 已更新为 t0c 模型
（`k9_n2_late.t0c_deploy.txt` / `k12_n2_late.t0c_deploy.txt`，
阈值 4.0946e-04 / 1.0298e-03），旧 27 维模型被 gate 维数校验拒绝，
**不再可用**。

**测试对象**：`nangate45/jpeg`（`jpeg_encoder`，经典 ABC 路径，
进入 stage-1 时 53,869 AND）。这是有效测试——`gcd`/`i2c` 太小，
gate 被小 pass 旁路（<12500 节点，实测输出与基线逐字节相同）；
`aes`/`dynamic_node` 等设了 `SWAP_ARITH_OPERATORS=1`，走 abc_new
GIA 流程，`abc_speed_resub_apply.script` 根本不会被调用（输出同样
逐字节相同，属预期）。

**shadow 统计（stage-1 阶梯内，jpeg）**

| gate | late calls | would-prune | 开销 |
|---|---:|---:|---:|
| K9-N2 | 15,964 | 81.6% | 6.3 µs/call |
| K12-N2 | 16,335 | **97.6%** | 6.6 µs/call |

jpeg 是训练集外设计；K12 的 97.6% 接近训练分布内水平，K9 的 81.6%
是合理退化。gate 开销 6.3 µs/call 明显低于 i10 的 25 µs——jpeg 的
树遍历命中缓存更稳定（树相同，路径分布更集中）。

**resub 阶梯 A/B（3 轮，可复现）**

```text
基线   resub -K6; rewrite; resub -K9; refactor; resub -K12
       ladder 0.30 s   最终 46,095 AND
ML 版  resub -K6; rewrite; resub_ml -a K9; refactor; resub_ml -a K12
       ladder 0.21–0.22 s   最终 46,280 AND
```

- **resub 阶梯本身 -27~-30%**；
- 最终 AND 数 +0.4%（185 个节点，被剪 cut 中的真实增益损失），
  **CEC 等价**；
- 全 flow 实测（`make synth`，含 stage-2 &空间映射）：
  基线 81,532 µm² / ABC 11 s，ML 版 **80,437 µm²** / ABC 11 s
  （-1.3% 面积，巧合收益来自下游映射轨迹不同，不能当作普遍结论）；
  两轮独立运行网表 md5 完全一致，可复现。

**结论**：真实 flow 中功能正确、阶梯加速约 30%、面积影响在 ±1%
噪声内。整个 ABC 阶段的总收益被 stage-2（&-空间映射，占 ~11s 中
大头）稀释，因为 resub 阶梯只占 ABC 总时间的一小部分。若要更大
端到端收益，需要按 2026-11-02_pruning_fix_summary.md 的口径报
"净秒数"，且验收看 resub 段而非 ABC total。

### 9.8 多设计 shadow 扫描（2026-11-04，Claude 实测）

对 EPFL / ISCAS89 / ITC99 / jpeg 共 31 个电路跑 stage-0+1 全阶梯
shadow（`resub_ml -a -w`，不剪枝），验证两件事：shadow 输出与基线
等价、模型在各电路上的 would-prune 分布。

**正确性（全部通过）**：31 个电路全部满足 shadow 输出与基线网络
等价（md5 相同或 `cec` 通过）。shadow 模式不改变功能的性质在
benchmark 全集上被证实。

**gate 实际激活的电路**（>12500 节点，K9/K12 均触发）：

| design | 来源 | 节点 | K9 prune | K12 prune | K12 开销 |
|---|---|---:|---:|---:|---:|
| epfl_div | 训练内 | 40,818 | 86.9% | 94.6% | 4.1 µs/call |
| epfl_hyp | 训练内 | 211,714 | 67.2% | 96.9% | 3.5 µs/call |
| epfl_log2 | 训练内 | 29,394 | 73.9% | 77.4% | 8.7 µs/call |
| epfl_multiplier | 训练内 | 24,575 | 35.5% | 86.5% | 9.4 µs/call |
| epfl_mem_ctrl | 训练内 | 46,114 | 68.5% | 83.4% | 10.8 µs/call |
| epfl_sqrt | 训练内 | 19,437 | 82.0% | 88.9% | 4.5 µs/call |
| epfl_square | 训练内 | 16,632 | 46.3% | 0.0%（166 次调用） | 11.7 µs/call |
| **itc99_b17** | **训练外** | 23,779 | 48.4% | **77.0%** | 9.4 µs/call |
| **itc99_b22** | **训练外** | 14,397 | 58.5% | **87.0%** | 10.2 µs/call |
| jpeg (§9.7) | 训练外 | 53,869 | 81.6% | 97.6% | 6.6 µs/call |

**小电路全部被 bypass 旁路**（<12500 节点，符合 P0-3 设计预期）：
adder/bar/max/sin(EPFL arithmetic)、arbiter/voter 及全部 ctrl 类、
ISCAS89 全集（最大 s35932 只有 8,129 节点）、ITC99 b14/b20/b21。

**读表结论**：

1. **训练外的大电路泛化可用**：itc99_b17/b22（训练集从未包含
   ITC99）K12 would-prune 77–87%，与训练内电路同一量级；jpeg
   97.6%。跨设计退化主要体现在 K9（35–58% vs 训练内 68–87%），
   K12 依然高。
2. **gate 开销 3.5–11.7 µs/call**，低于 i10 的 25 µs（i10 是手造
   AIG、树路径分布更散）。对应 K12 late 预算（50–80 µs/cut）
   占比 10–20%，净收益安全边际充足。
3. **实际部署覆盖面有限**：经典 benchmark 多数 <12500 节点会走
   bypass，gate 只在较大电路上生效——这正是 P0-3 想要的
   （小 pass 不值得付 gate 开销），但也意味着汇报收益时要区分
   "gate 激活的电路"和"被旁路的电路"。
4. epfl_square 的 K12 只有 166 次 late 调用且 would-prune 0%：
   该电路 K12 阶段几乎没有 deep-search 可剪（与 report.txt 的
   oracle 表一致，square 的 K12 deep 本来就少）。

### 9.9 综合流程内置剪枝报告（2026-11-06，Claude 实施）

综合日志此前不显示剪枝比例（ABC stdout 被 yosys 吞掉）。现在
`make synth` 的 runtime 报告会自动附带剪枝统计，**对综合结果与
耗时零影响**（不碰网络；每次 resub_ml 调用只在 pass 结束时
append 一行文件）。

**实现**（三层，均为附加式改动）：

1. `abcResubMl.c`：apply 模式结束时，若环境变量 `RESUB_ML_STATS`
   非空，把一行统计 append 到该文件：
   `gate=late K=12 N=2 nodes=46286 cuts=46286 calls=16337
   pruned=15945 would=0 applied=5 bypassed=0 pass_s=2.645 gate_s=...`；
2. `synth_preamble.tcl`：脚本含 `resub_ml -a` 时把
   `RESUB_ML_STATS` 指向 `OBJECTS_DIR/resub_ml_stats.txt` 并先清空
   （无论何种脚本都清空，避免同 variant 换回基线时显示陈旧数据）；
3. `Makefile` 的 `runtime.log` 规则：若 stats 文件非空，用
   `scripts/parse_resub_stats.py` 追加"resub_ml 剪枝报告"表。

**实测（jpeg，ML 脚本）**：

```text
== resub_ml 剪枝报告 ==
gate     K   N    nodes     cuts    calls   pruned  prune%  applied   pass_s
late     9   2    46389    46389    15964    13020  81.56%       97    2.672
late    12   2    46286    46286    16337    15945  97.60%        5    2.645
```

**验证**：

- netlist md5 与加报告前逐字节一致（`af7b1928...`），面积不变；
- ABC 阶段耗时 64s vs 基线 66s（在原有噪声范围内，无新增开销）；
- 基线脚本运行不产生报告；同 variant 先 ML 后基线重跑，无陈旧
  报告残留；
- 小电路（i2c）正确显示 calls=0 的旁路行，说明 pass 被小 pass
  旁路——这正是有用的诊断信息。

## 10. 当前限制与下一步

- ~~模型来自单一设计~~（已更正，见 §9.5）：训练数据实为 27 设计混合，
  但设计标签在采样时丢失（全部记为 `netlist`），导致无法 design holdout。
  i10 作为真正 unseen design 实测 skip 退化到 45-72%、K9 净收益为负。
- 训练设计 `netlist` 本体（OpenTitan AES，DE20 结果目录）暂无法单独
  复现 AIG 入口（flow 输入是 RTL，重建需走完整 synth），same-design
  端到端 A/B 留待用 batch 流程跑。
- Early 模型 overhead 较明显（特征提取相同但 995–998 棵树推理更贵），
  正式部署建议先用 Late gate。
- 下一步优先级：
  1. 多设计采样（复用 `abc_speed_resub_capture.script`，覆盖
     EPFL/opencores 全集）；
  2. 多设计重训 + design holdout 验证（训练计划 §16/§17）；
  3. 重训通过后，用 `abc_speed_resub_apply.script` 做全 flow A/B
     （resub 段 runtime、ABC total、面积、stime）；
  4. `max_depth`（如 8）受限浅树重训，降低 pred 段的分支预测开销
     （见 §9.6；当前 pred ~14 µs 是 gate 最大单项，源于 leaf-wise
     树深达 34）。
