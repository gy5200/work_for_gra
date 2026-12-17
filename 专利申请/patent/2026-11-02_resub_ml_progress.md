# Resub ML 剪枝项目进展（2026-11-02）

> 本文件汇总 2026-11-02 当天的完整进展：V1 训练、ABC 部署、i10 泛化实验、
> 数据实情更正、design-holdout 重训，以及标签覆盖分析。
> 相关文件：
> - 训练计划与评审：`parsed_dataset/training_plan.md`
> - 部署算子文档：`yosys/abc/resub_ml_apply.md`
> - 采样器文档：`yosys/abc/resub_ml.md`
> - 原始设计：`yosys/abc/2025_10_25_resub_idea.md`
> - 训练工作区：`/home/gy/Desktop/lightGBM/`（脚本、数据、模型）

## 1. 当天完成的事

| 事项 | 产物 |
|---|---|
| 训练环境 | `/home/gy/Desktop/lightGBM/.venv`（lightgbm 4.7 / polars / sklearn，清华镜像） |
| V1 四组训练（混合切分） | `models/*.spw1_ss1.txt` + eval_report |
| C 导出与单机基准 | `c_export/`（1.2–4.0 µs/call，与 LightGBM parity 2.4e-4） |
| ABC shadow 模式 + 模型校验 | `abcResubMl.c`（`-w` 参数、gate 计时、27/24 维数校验） |
| i10 泛化实验 | AP 0.213/0.052，frontier 崩塌（详见 §4） |
| 数据实情更正 | 训练数据实为 28 设计混合（详见 §3） |
| 设计标签恢复 | `recover_design_labels.py` + `data/designs_*.parquet` |
| design-holdout 重训 | `models/k12_n2_late.dsplit.txt`（详见 §5） |

## 2. V1 训练结果（混合切分，历史口径）

四个 group 全部达标 §12.5 第一版验收线（test 集，valid 阈值直套）：

| group | skip_rate | gain_recall | false_prune | valid AP |
|---|---:|---:|---:|---:|
| k12_n2_late | 97.8% | 99.2% | 0.47% | 0.820 |
| k9_n2_late | 98.3% | 98.9% | 0.76% | 0.950 |
| k12_n2_early | 90.3% | 100.0% | 0.00% | 0.820 |
| k9_n2_early | 84.6% | 100.0% | 0.05% | 0.915 |

注意（§3 更正后）：这些数字是 **28 设计混合训练、混合切分** 的结果，
所有 test 设计都在 train 中出现过，非泛化指标。且 skip 率被 minsoc
（68% 行、正样本率 0.003%）抬高：难设计（mem_ctrl 62.6%、i2c 76.8%）
实际远低于整体值。

基线对照：规则（mffc×divs×fanout）skip 20–35%；LR 在 late 组
false_prune 不达标（非线性必要）；LightGBM 全面最优。spw 扫描确认
spw=1 最优（正样本极稀时加权伤排序）。两个 early 组 best_iter 顶到
1000 上限未收敛，仍有空间。

## 3. 数据实情更正（当日最重要发现）

**此前误认**：训练数据来自单一设计 `netlist`。

**实情**：`resub_capture/` 下 28 个 `*_batch.tcl` 各自采样一个真实设计
（EPFL 20 + opencores 7 + i10 类 1），但采样时 flow 的 `DESIGN_NAME`
恒为 `netlist`，所有样本 design 字段同名，被 parse_dataset.py 合并成
`netlist__*.jsonl`。**V1 是 28 设计混合训练**。

验证方式：每文件 meta 行的 (cis,cos) 指纹 28 个无碰撞；按 sorted(glob)
行号区间还原，各组行数与训练文件精确相等（k12_n2_late：1,915,135）。

真实分布要点（k12_n2_late 组，1,915,135 行 / 1,521 正样本）：

- minsoc 单设计占 68% 行、仅 45 正样本；
- 正样本集中在 tiny_aes 三兄弟（66% 的正样本）；
- 22 个设计正样本 < 100，只够验证 skip 侧，不够验证 recall 侧。

**标签已恢复**：`recover_design_labels.py` 生成 `data/designs_<group>.parquet`
（单列 design，与原 CSV 行序对齐；原始数据未动）。设计标签恢复无需重采样。

## 4. i10 泛化实验（unseen-design 失效实证）

在 i10 上采样后直接评估 V1 模型（k12 late 组）：

| 指标 | 数值 |
|---|---:|
| AP（valid 参考 0.82） | **0.213** |
| 部署阈值下 skip / false_prune | 57.8% / **22.8%** |
| 重扫阈值后最大可用 skip | **7.3%**（frontier 崩塌） |

结论：不是阈值漂移，是**判别力坍塌**。成因（结合 §3 更正）：
i10 不在 28 训练设计内 + 特征分布落在覆盖外
（side_input_fanout_sum 均值 60 vs 训练 3.6 万；正样本率 6.6% vs 0.08%）。

ABC 端到端 A/B（i10）：K12 净收益 -4%，K9 +5%（gate 特征提取开销
19–32 µs/call 吃掉收益）。CEC 等价性通过（剪枝不破坏功能）。

## 5. design-holdout 重训（k12_n2_late）

设置：holdout tiny_aes_128 + mem_ctrl + i2c + priority（375 正样本，
模型从未见过）；train 23 设计、每设计负样本封顶 60k（343,845 行 /
1,004 正）；valid 从 train 设计内部 interleaved 切出。

| 评估 | AP | 可用 skip |
|---|---:|---:|
| seen valid（对照） | 0.839 | —（阈值基准） |
| **unseen test（4 设计）** | **0.142** | **44.3%**（gainR 98.9% / fp 0.8%） |

三个结论：

1. 去掉 minsoc 主导 + 设计配额后，seen 设计质量不降（0.839 vs V1 0.820）；
2. unseen 判别力大幅下降（0.84→0.14），但 frontier 仍有 44.3% 可用 skip
   ——远好于 i10 上 V1 的 7.3%，说明多设计混合确有迁移；
3. **概率分布漂移严重，valid 阈值在 unseen 上失效**（skip=0%）：
   unseen 正样本概率中位数 5.7e-3，比 seen 负样本 99 分位还高一个量级。
   **固定阈值策略不可跨设计部署，需要 per-design 自适应校准**
   （如每设计前 N 个 cut 的分布校准）——部署侧新需求。

## 6. 标签覆盖分析（含当日 edge_delta 讨论）

当前每 cut 采集 21 个标签 + 13 项分段计时。idea §3.3 必采项无缺；
有意省略 4 项（文档已声明）；真缺口是 idea §3.4 的 7 个影响标签。

当日补充分析：`edge_delta` 确实冗余（AIG 全局边数恒 = 2×AND 数，
实测 `actual_gain = saved − added` 精确成立）。**但** "替换与外部电路
相关"的直觉是对的：`Abc_AigReplace_int` 的级联会沿 fanout 链向外扩散
（重建 fanout、哈希撞车再级联），扩散范围由外部结构决定，当前标签
完全未记录。修正后的补采优先级：

| 优先级 | 项目 | 理由 |
|---|---|---|
| 1 | truth-table 折叠签名（64/128-bit） | 跨设计判别的最大缺口（i10/aes_128 失效根因之一） |
| 2 | 级联影响标签：affected_fanouts、old_fanout_reused | estimated≠actual 的直接成因；需在 Abc_AigReplace 级联循环加计数器 |
| 3 | 其余 §3.4 影响标签 | GNN 辅助监督 |
| 4 | 上下文图 payload | GNN 路线前提 |

## 7. 当前结论与下一步

**核心认知**：特征有跨设计判别力（28 设计混合训练在见过的设计上全部
有效），但泛化到 unseen 设计时判别力大幅衰减（AP 0.84→0.14），
且阈值不可迁移。当前模型不可跨设计部署；same-design（或同族设计）
场景已可用。

下一步优先级（共识版）：

1. **修采样标签**：`resub_ml -s` 支持注入真实设计名（ABC 端
   `pNtk->pName` 恒为 netlist，需从 `-P` 或环境变量注入）；
2. **per-design 阈值校准机制**：部署时用每设计前 N cut 校准阈值
   （解决 §5 发现的分布漂移）；
3. **补 truth-table 签名特征**后多设计重训（§6 优先级 1）；
4. 级联影响标签（§6 优先级 2）；
5. 扩大设计集（含 i10 类）后重做 design holdout 验证。

**遗留问题清单**：

- 两个 early 组未收敛（best_iter 顶格 1000）；
- gate 特征提取开销（MFFC/TFO 遍历 19–32 µs/call）占 gate 开销大头，
  纯树推理仅 1–4 µs；跨设计部署时开销/收益比更差；
- k9 gate 在小收益场景净负（深搜便宜、剪了也不省多少）——
  跨设计版模型可能需要按 pass 评估是否值得部署；
- batch 采样数据不含 flow 前置脚本完整效果（i10 手测只做了 strash，
  真实 flow 里 resub 前还有 6 轮重写）——评估时注意分布差异。

## 8. 文件索引

```text
/home/gy/Desktop/lightGBM/
  split_dataset.py            # V1 行序 interleaved 切分
  train_lgbm.py               # V1 训练（spw/子集参数化）
  eval_baselines.py           # 规则/LR/LightGBM 基线对照
  export_c.py                 # C 数组导出
  recover_design_labels.py    # 设计标签恢复（行号区间 + 指纹校验）
  split_by_design.py          # design-holdout 切分（含配额）
  train_dsplit.py             # design-holdout 训练评估
  c_export/                   # C 推理 + bench（1.2–4.0 µs/call）
  data/                       # 切分 parquet + designs_*.parquet + manifest
  models/                     # V1 + dsplit 模型、metrics、eval_report

/home/gy/Desktop/yosys/abc/
  resub_ml_apply.md           # 部署算子文档（含 §9.5 归因更正）
  resub_ml.md                 # 采样器文档
  src/base/abci/abcResubMl.c      # 采样 + apply/shadow 命令
  src/base/abci/abcResubMlModel.c # LightGBM 文本模型解析与推理
```
