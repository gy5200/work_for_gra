# Resub 剪枝模型训练计划

> 数据目录：`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset`
> 目标系统：ABC `resub` Early/Late gate 剪枝
> 关联设计：`/home/gy/Desktop/yosys/abc/2025_10_25_resub_idea.md`

## 评审结论（2026-11-02）

> 已对同事新增的 R1/R2/R3 逐条复核；结论如下，对应修订已落到
> §5、§6、§7、§12。复核口径：`features/*.csv`、`parsed/*.jsonl`、
> `report.json`。

| 意见 | 结论 | 处置 |
|---|---|---|
| R1 数据切分 | 方向正确，前提需修正 | 已改 §5 |
| R2 优先级理由 | 成立 | 已改 §12 |
| R3 标签与特征 | 基本成立，按影响分级 | 已改 §6/§7；补采列为升级项 |

### R1：结论是“切分要改”，但不是“正样本按 sample_id 前倾”

同事的判断方向正确，但选错了时间轴。`meta_sample_id` 不是全局时序，
而是每个 resub round 内的局部编号，round 切换时会回绕；真正可用的时间轴是
`features/*.csv` 和 `parsed/*.jsonl` 的文件行顺序。

复核结果（`k12_n2_late`，总 1,915,135 行、1,521 正样本）：

| 切分方式 | train 正样本 | valid 正样本 | test 正样本 |
|---|---:|---:|---:|
| 原 §5 `sample_id` 70/15/15 | 1,520 | 0 | 1 |
| 行序 70/15/15 | 173 | 309 | 1,039 |
| 行序 interleaved 70/15/15 | 982 | 261 | 278 |

`sample_id` 切分会让 valid/test 几乎没有正样本；行序切分则反过来让 train
只有 173 个正样本。两者都不可用。正样本在行序上明显非平稳，最后 15% 集中较多，
因此采用 interleaved block split，且 block 必须按**行序**切，不按
`sample_id` 切。具体方案见 §5。k9_late 和 k12_early 复核后同样可用。

### R2：成立

`report.json` 实测 `k12_n2_early.oracle_savable_s=34.627`，
`k12_n2_late.oracle_savable_s=33.361`，early 略高。已把 §12 的
“late oracle runtime 收益最大”改为“late 特征更强、风险更低；early oracle
略高但特征弱”。先做 late 的顺序不变。

### R3：基本成立，按影响分级

1. `remainder_ns` 零值噪声成立。全组 `deep_ran=1` 1,785,026 行中
   533,972 行 `remainder_ns=0`（29.9%）；前 20 万文件行中为 60,626。
   二分类不受影响；`remainder_cost` 回归前必须按截断/噪声处理。
2. 近常量特征成立。`k12_n2_late` 中 `gate_reached` 恒为 1、
   `divs_overflow` 恒为 0、`tfo_truncated=1` 占 69.06%。树模型无害，
   已要求记入 manifest，C 端导出时可省略。
3. 缺强特征成立。所列字段在 idea 文档 §4.1/4.2/4.3/4.5 中定义但未进入 CSV。
   列为 v1 后的优先补采，不阻塞当前训练。
4. 负采样可作为加速手段，但只用于 §7 参数搜索；正式模型仍用全量训练集，
   阈值在全量 valid 上扫描。

## V1 训练结果（2026-11-02，Claude 执行）

> 本节由 Claude（AI）写入，记录 §12 第一版四个 group 的实际训练结果。
> 工作目录：`/home/gy/Desktop/lightGBM/`（venv + 脚本 + data/ + models/）。
> 所有指标为 **test 集**结果，阈值来自 valid 集、直接套用到 test（无二次调参）。
> 全部为 same-design temporal test（§16 限制仍然适用）。

### 汇总表

| group | skip_rate | gain_recall | false_prune | valid AP | §12.5 达标 |
|---|---:|---:|---:|---:|---|
| `k12_n2_late` | **97.8%** | 99.2% | 0.47% | 0.820 | ✓ |
| `k9_n2_late` | **98.3%** | 98.9% | 0.76% | 0.950 | ✓ |
| `k12_n2_early` | 90.3% | 100.0% | 0.00% | 0.820 | ✓ |
| `k9_n2_early` | 84.6% | 100.0% | 0.05% | 0.915 | ✓ |

基线对照（同一 candidate 集合，test 集）：

| 基线 | skip_rate 范围 | 结论 |
|---|---|---|
| 规则 mffc×divs×fanout | 20.7–35.3% | 四组全部达标但 skip 太低，不实用 |
| Logistic Regression | 57.5–92.3% | late 两组 false_prune 2.8%/1.5% 不达标 → 非线性必要 |
| LightGBM (spw=1) | 84.6–98.3% | 四组全达标 |

### 执行过程关键事实

1. **切分落地（§5 修订版）**：行序 interleaved block split，cycle=60
   （valid={3,16,21,26,33,41,47,53,58}，test={6,12,18,29,37,44,50,55,59}，
   各 15%，train 70%）。正样本在文件行序上集中在头尾两段
   （如 k9_n2_late 210+5.4k/头部尾部 vs 中段几乎为 0；k12_n2_early 476/头
   3579/尾），cycle=60 保证 valid/test 同时覆盖头尾。
   gap_blocks 必须为 0：密集交错下任何 gap 都会把 train 吃掉大半
   （实测 gap=2 时 train 只剩 20k 行）。
2. **spw 扫描（§7，k12_n2_late 10% 子集）**：
   spw=1 AP 0.787 > spw=10 0.774 > spw≈29.5 0.770 > spw=30 0.764。
   **选 spw=1**——正样本极稀时 scale_pos_weight 反而伤排序质量；
   其余三组直接沿用 spw=1。
3. **训练开销**：单组全量训练 22–61 秒（16 线程 CPU），best_iter：
   k12_late 339（早停）、k9_late 608、k12_early 998、k9_early 995
   （两个 early 组顶到 1000 轮上限，未触发早停，仍有提升空间）。
4. **特征重要性（k12_n2_late，gain 口径）**：side_input_fanout_sum 21.5%、
   nMffc 18.8%、divs_un 14.0%、divs_binate 11.6%、divs_up 6.5%
   ——late 独有 unate 特征合计约 32%，验证了 late gate 特征优势的判断。

### 结论与下一步

- 四组全部满足第一版验收线；late gate skip ~98% 意味着按 report.txt
  oracle（k12_late 33.4s、k9_late 7.3s），模型可拿到 oracle 的 ~98%。
- next：§13 正式 manifest（threshold.json/features.json 已在
  models/*.eval_report.json + data/*.manifest.json 中，待合并为正式格式）；
  §14 C 端导出 + ABC shadow 模式实测 overhead。
- 遗留：两个 early 组未收敛（best_iter 顶格）；§16 same-design 限制未解。

## V1 补充：训练数据实为多设计混合（2026-11-02 更正，Claude 复核）

> **重要更正**：此前（包括本文件 §1、§16 和 V1 结果节）把训练数据描述为
> "单一设计 netlist"。复核发现这是**标签误解**，不是事实：
> `resub_capture/` 下 27 个 `*_batch.tcl` 采样文件各自对应一个真实设计
> （EPFL 20 个 + opencores 7 个），但采样时 flow 的 `DESIGN_NAME` 恒为
> `netlist`，所有样本的 `design` 字段都是 `"netlist"`，parse_dataset.py
> 按该字段分组，把 27 个设计合并成了 `netlist__*.jsonl`。
> V1 的"97.8% skip"实际是 **27 设计混合训练、混合切分** 的结果。
> i10 失效实验（见 resub_ml_apply.md §9.3/§9.5）测的才是真正的
> unseen-design 泛化——结论方向不变，但成因重新归因如下。

### 数据实情（k12_n2_late 组，1,915,135 行）

| 设计来源 | 行数占比 | 说明 |
|---|---:|---|
| opencores_minsoc | 68% | 单设计占绝对主体 |
| opencores sdcard/tiny_aes×3/vga | 26% | |
| epfl_rc_mem_ctrl | 1.3% | |
| 其余 21 个设计 | ~2% | 多数 < 5k 行，12 个设计正样本为 0 |

按行号区间把 test 切分还原到设计后的实测（deployed 阈值 7.49e-5）：

- 几乎所有设计的 gain_recall = 100%（混合切分下模型对**见过的**设计都有效）；
- 唯一例外 `epfl_rc_i2c`：recall 84.6%（该设计整体只有 574 行、12 个正样本，
  训练里基本没学到）；
- test 里的 13 个设计全部在 train 中出现过——**V1 从未做过 design holdout**。

### 重新归因：i10 为什么失效

1. **不是"单设计记忆"**：模型在 27 个混合设计上都有效，说明特征本身有
   跨设计判别力；
2. **是分布覆盖问题**：i10 不在 27 个设计里；且 i10 的
   `side_input_fanout_sum` 均值 59.8 vs 训练分布（minsoc 主导）35,831、
   正样本率 6.6% vs 训练 0.079%——i10 落在训练分布的覆盖之外；
3. **V1 的 97.8% skip 有水分**：68% 的样本来自 minsoc（正样本率 ~0.004%，
   几乎全可剪），整体 skip 率被它抬高；小而难的设计（mem_ctrl 62.6%、
   i2c 76.8%）实际 skip 远低于 97.8%。

### 修正后的下一步（替代原 §17 顺序）

1. **修采样标签**：`resub_ml -s` 的 design 字段改用真实设计名
   （ABC 端 `pNtk->pName` 在 flow 中恒为 netlist，需要从
   `RESUB_FILE`/`-P` 或环境变量注入设计名），否则 design holdout 无法实现；
2. **按设计重切分**：恢复每设计的真实标签后，按 design 分 train/valid/test
   （例如 holdout 3-4 个小设计 + i10），重训并测真正的 unseen-design 指标；
3. **重平衡采样量**：minsoc 单设计 130 万行淹没其余 26 个设计，
   多设计重训应按设计配额采样（每设计封顶等量或按正样本数加权）；
4. i10 加入 holdout 集作为独立验证设计。




## 0. 目标

训练一个轻量模型，在 `resub` 的 Early gate 或 Late gate 判断当前 cut 是否值得继续搜索。

主要目标：

```text
在保留至少 98% 正 gain 的前提下，最大化跳过率，从而降低 resub runtime。
```

第一版不要求预测精确 gain，先解决：

```text
当前 cut 是否会产生 actual_gain > 0
```

后续再考虑：

```text
gain_class = {0, 1, >=2}
remainder_cost
```

## 1. 当前数据

数据文件：

```text
parsed/*.jsonl       原始解析样本
features/*.csv       扁平表格特征，适合 LightGBM
report.txt/report.json
```

总样本数：

```text
17,509,101
```

当前只有一个设计：

```text
design = netlist
```

按 pass 和 gate 分组：

| group | 样本数 | 正样本数 | 正样本率 | 是否第一版训练 |
|---|---:|---:|---:|---|
| `k6_early` | 3,936,253 | 19,455 | 0.494% | 否 |
| `k6_late` | 1,923,228 | 0 | 0.000% | 否 |
| `k9_n2_early` | 3,912,894 | 12,305 | 0.314% | 是 |
| `k9_n2_late` | 1,922,487 | 5,717 | 0.297% | 是 |
| `k12_n2_early` | 3,899,104 | 4,136 | 0.106% | 是 |
| `k12_n2_late` | 1,915,135 | 1,521 | 0.079% | 重点 |

为什么 K6 先不做：

```text
k6 early 的 remainder 只有约 0.316 秒；
k6 late 没有 deep search，remainder 为 0；
模型 overhead 很容易大于可节省时间。
```

## 2. 模型选择

第一版选择 **LightGBM 二分类模型**，每个 group 单独训练。

原因：

1. 当前 `features/*.csv` 只有约 24 个标量特征，没有图节点和边数据；
2. 数据量为 1.9M 到 3.9M 行，LightGBM 可以快速训练；
3. 正样本率极低，LightGBM 适合不平衡数据并支持权重；
4. 导出和 C 端部署容易；
5. 每个 cut 的树推理成本通常低于 1 微秒，满足 runtime 预算。

暂不选择：

- GNN：当前数据没有图特征，且在线部署成本高；
- 大 MLP：不会明显优于 GBDT，部署复杂；
- XGBoost：可以使用，但 LightGBM 通常更快，尤其 histogram 模式。

如果后续采集了图结构或 truth-table embedding，可以再对比 GNN。

## 3. 训练任务

### 3.1 主任务

```text
二分类：

y = label_success
  = actual_gain > 0
```

模型输出：

```text
P(actual_gain > 0)
```

### 3.2 后续任务

主任务稳定后，可增加：

```text
任务 A：多分类 gain_class = {0, 1, >=2}
任务 B：回归 remainder_cost
```

`gain_class` 多分类用于区分低增益和高增益 cut。

`remainder_cost` 回归用于按“跳过成本”对候选排序。

## 4. 输入特征

### 4.1 Early gate 特征

```text
nLeaves
gate_reached
nMffc
nDivs
divs_overflow
root_fanout_count
root_po_fanout_count
root_level
required_level
level_slack
mffc_ext_refs
mffc_side_inputs
side_input_fanout_sum
root_tt_popcount
tfo_node_count
tfo_po_count
tfo_max_depth
tfo_truncated
```

可选保留：

```text
K
N
M
F
update_level
use_zeros
```

同一 group 内这些参数通常是常量，保留不会造成训练问题，但导出时要固定参数兼容性。

### 4.2 Late gate 特征

在 Early 特征基础上增加：

```text
divs_up
divs_un
divs_binate
```

这些是 `DivsS` 的精确输出，只能在 Late gate 使用。

### 4.3 禁止作为输入

以下字段绝不能进入训练特征：

```text
status
found_graph
first_hit_stage
mechanism
estimated_gain
candidate_gain
accepted_by_min_saved
apply_result
actual_gain
saved_nodes
added_nodes
replacement_ands
nodes_before
nodes_after
level_before
level_after
level_delta
deep_ran
success
gain_class
remainder_ns
timing.*
```

`remainder_ns` 可用于评估或 sample weight，但不能作为第一版分类输入。

## 5. 数据切分

当前只有一个设计，不能做跨设计验证。

第一版使用 **row-order interleaved block split**，不按 `meta_sample_id` 排序。

先明确时间轴：

```text
parsed/*.jsonl 和 features/*.csv 的行顺序就是采样器写入顺序。
meta_sample_id 是每个 resub round 内的局部编号，round 边界会回绕，
不能作为全局时间轴，也不能按它排序。
```

分块：

```text
block_size = 10,000 行
按文件行顺序分块，不 shuffle。
每个 block 是分配最小单元，块内所有行不拆分。
```

切分比例：

```text
每 20 个 block 为一组：
block_id % 20 in 0..13  -> train
block_id % 20 in 14..16 -> valid
block_id % 20 in 17..19 -> test
```

这是 interleaved block split，名义比例 70% / 15% / 15%，但正样本会被分散到
train/valid/test。

原因：

- cut 在 pass 中是顺序出现的，行序保留了实际执行顺序；
- 相邻 root 的上下文高度相关，不能随机 shuffle；
- 正样本在行序上非平稳，顺序切分会导致 train 或 valid/test 正样本失衡；
- interleaved 让每个集合都覆盖 pass 的不同阶段。

可选防泄漏增强：

```text
在每个 valid/test block 的前后丢弃 1 个 block 作为 gap。
v1 先不加 gap，优先保证训练数据量；
若泄漏审计发现相邻 root 跨集比例过高，再启用 gap。
```

验证集和测试集至少包含正样本：

```text
对 k12_n2_late：
test positive >= 100
valid positive >= 100
```

实测本方案下：

```text
k12_n2_late ：train/valid/test 正样本 = 982 / 261 / 278
k9_n2_late  ：train/valid/test 正样本 = 3780 / 929 / 1008
k12_n2_early：train/valid/test 正样本 = 2849 / 650 / 637
```

执行前先打印每个 group 的正样本-行序 block 分布，确认没有集合低于最低正样本数。

最终数据保存为 Parquet：

```text
train_k12_n2_late.parquet
valid_k12_n2_late.parquet
test_k12_n2_late.parquet
```

## 6. 数据预处理

建议工具：

```text
polars 或 DuckDB + PyArrow
```

步骤：

1. 只读取目标 group；
2. 选择对应 gate 的特征；
3. 构造 `y = label_success`；
4. 保存 float32 特征；
5. 固定 schema 和特征顺序；
6. 记录 feature manifest，并标记近常量特征（例如 late 组 `gate_reached`、
   `divs_overflow`，以及 high-ratio 的 `tfo_truncated`），C 端导出时优先省去。

树模型不需要标准化，因此特征保留原始值。

对 `remainder_ns` 做 `log1p` 后单独保存，供后续 cost 模型和 sample weight 使用。
`remainder_ns` 存在 1µs 粒度截断带来的零值；二分类不使用它，后续回归前需按
截断/噪声单独处理。

## 7. LightGBM 训练参数

初始参数：

```python
params = {
    "objective": "binary",
    "metric": "average_precision",
    "boosting_type": "gbdt",
    "num_leaves": 63,
    "learning_rate": 0.05,
    "min_data_in_leaf": 1000,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "verbose": -1,
}
```

停止条件：

```text
num_boost_round = 1000
early_stopping_rounds = 50
```

不平衡处理：

```text
不要一开始设置极大的 scale_pos_weight。
```

参数搜索阶段可使用负采样：保留全部正样本，随机抽取 20–50 倍负样本以缩短实验。
正式模型和阈值校准仍用全量训练集和全量 valid 集。

建议按以下顺序实验：

```text
1. scale_pos_weight = 1
2. scale_pos_weight = 10
3. scale_pos_weight = 30
4. scale_pos_weight = sqrt(neg / pos)
```

最终选择基于 valid 集上的 `gain_recall` 和 `skip_rate`，不是只看 AUC。

## 8. 模型训练伪代码

```python
import lightgbm as lgb

X_train = load_features("train_k12_n2_late.parquet")
y_train = load_label("train_k12_n2_late.parquet")
X_valid = load_features("valid_k12_n2_late.parquet")
y_valid = load_label("valid_k12_n2_late.parquet")

train_ds = lgb.Dataset(X_train, label=y_train)
valid_ds = lgb.Dataset(X_valid, label=y_valid, reference=train_ds)

model = lgb.train(
    params,
    train_ds,
    num_boost_round=1000,
    valid_sets=[valid_ds],
    callbacks=[lgb.early_stopping(50)],
)
```

训练完成后：

```text
model.save_model("models/k12_n2_late.txt")
```

保存校准结果：

```text
models/k12_n2_late.threshold.json
models/k12_n2_late.features.json
```

## 9. 阈值选择

模型输出概率后，在 valid 集上扫阈值。

约束：

```text
gain_recall >= 98%
false_prune_rate <= 1%
```

目标：

```text
max skip_rate
```

其中：

```text
gain_recall =
  sum(actual_gain kept) / sum(all actual_gain)

false_prune_rate =
  positive samples predicted skip / all positive samples

skip_rate =
  predicted skip / all samples
```

选择阈值时优先保护 `gain_recall`，其次看 `skip_rate`。

不同 group 使用不同阈值：

```text
k9_n2_early.threshold
k9_n2_late.threshold
k12_n2_early.threshold
k12_n2_late.threshold
```

## 10. 评估指标

候选级：

```text
average_precision
AUPRC
precision_at_recall
gain_recall
false_prune_rate
skip_rate
```

group 级：

```text
remainder_saved_s
model_overhead_s
net_speedup
```

估算 net speedup：

```text
net_speedup =
  (oracle_savable_s - model_overhead_s - lost_gain_cost)
  / original_remainder_s
```

第一版 `lost_gain_cost` 可以暂不计入 runtime，只作为 QoR 指标单独报告。

## 11. 基线实验

每个 group 至少比较：

| 模型 | 目的 |
|---|---|
| 全不剪枝 | runtime 基线 |
| Oracle 剪枝 | 理论上界 |
| `nMffc/nDivs/fanout` 规则 | 零模型成本基线 |
| Logistic Regression | 检查非线性是否必要 |
| LightGBM binary | 第一版正式模型 |

如果 LightGBM 相比规则提升很小，就不要进入复杂模型。

## 12. 第一版训练顺序

先只训练：

```text
k12_n2_late
```

原因：

- positive rate 最低，但 late gate 特征最强、风险最低；
- late gate 有精确 `divs_up/un/binate`；
- early gate oracle 略高（34.63s vs 33.36s），但缺乏精确 unate 统计、风险更高，
  先用 late 验证可行性；
- 如果连 late 都做不到有效剪枝，其他 group 的 ROI 会更低。

完成 `k12_n2_late` 后：

```text
k9_n2_late
k12_n2_early
k9_n2_early
```

## 13. 输出物

最终应生成：

```text
models/
  k12_n2_late.txt
  k12_n2_late.features.json
  k12_n2_late.threshold.json
  k9_n2_late.txt
  k9_n2_late.features.json
  k9_n2_late.threshold.json
  k12_n2_early.txt
  k12_n2_early.features.json
  k12_n2_early.threshold.json
  k9_n2_early.txt
  k9_n2_early.features.json
  k9_n2_early.threshold.json
```

每个 manifest 记录：

```text
model_file
dataset_files
dataset_sha256
group
gate
feature_names
threshold
metrics
```

## 14. ABC 部署

训练完成后，导出 LightGBM 模型为 C 可读格式：

```text
model.dump_model()
  -> tree JSON
  -> C 数组或自定义树遍历代码
```

ABC 中每个 gate：

1. 提取与训练时完全一致的特征；
2. 执行 LightGBM 树遍历；
3. 比较当前 group 阈值；
4. 低于阈值则跳过；
5. 模型加载失败则回退完整 resub。

上线前先运行 shadow 模式：

```text
模型预测但不跳过
统计模型开销和离线策略结果
```

## 15. 计算资源估计

第一版使用 CPU 即可。

单个 group：

```text
行数：1.9M 到 3.9M
特征数：约 20-24
树模型：通常可在单机 CPU 上训练
```

建议：

1. 参数搜索时先使用全正样本 + 20–50 倍负样本，或按正样本分层抽 5%–10% 子集；
2. 确定参数后再用完整训练集；
3. `k12_n2_late` 单独训练；
4. 每个模型单独保存，避免复用错误阈值。

## 16. 当前数据限制

当前最大的限制不是数据量，而是：

1. 只有一个设计 `netlist`；
2. 没有跨设计泛化验证；
3. 当前样本来自单一网络，可能记忆该设计的结构；
4. 训练模型更适合作为该设计的 same-design pruning policy；
5. 若要部署到新设计，需要增加多设计数据。

因此报告必须区分：

```text
same-design temporal test（行序 interleaved block split，不是 sample_id 顺序）
unseen-design test
```

当前只能完成前者。

## 17. 后续升级路径

如果 LightGBM 达到稳定效果：

```text
1. 增加 gain_class 多分类；
2. 增加 remainder_cost 回归；
3. 优先补采 `mffc_private/shared`、`root_ext_fanout_count`、`divs_tfi`、
   `fanout_required_min` 等廉价特征；
4. 采集更多设计；
5. 增加图特征或 truth-table embedding；
6. 再评估小型 GNN 或 GNN-teacher + GBDT-student；
7. 在 ABC shadow 模式中测量实际 overhead。
```

如果 LightGBM 无法保留 98% gain 的同时获得足够 skip rate：

```text
优先检查特征、分块和数据泄漏，
而不是直接换更复杂的模型。
```
