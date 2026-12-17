# Resub ML 剪枝项目梳理与发明专利查新报告

检索/整理日期：2026-11-24  
代码与文档基线：`/home/gy/Desktop/yosys/abc`、`/home/gy/Desktop/lightGBM`、`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset`  
性质：技术查新与可专利性初评，不是法律意见；正式申请前应由专利代理人/律师做权利要求级检索和侵权/新颖性判断。

## 0. 执行摘要

1. **项目现状**：原始文档中的“Context-Graph GNN 剪枝”设想已经收敛为可运行的 **ABC `resub_ml` LightGBM Late gate 在线剪枝**。当前默认 `abc_speed.script` 在 K9/K12 阶段调用 `resub_ml -a`，K6 保留原 `resub`。采样、训练、C 端推理、shadow/apply、flow 统计报告均已打通。
2. **最有价值的已验证结果**：在 `k12_n2_late` 的 leave-one-design-out 离线复核中，去掉昂贵 TFO/MFFC 上下文、只用 Late gate 已算出的免费特征后，净收益从 **-14.63 s** 变为 **+23.32 s**，pooled gain recall 从 93.72% 提升到 99.72%。jpeg 全 flow 实测 resub 阶梯约 **27-30% 加速**，CEC 等价，最终 AND 数约 +0.4%。
3. **查新核心结论**：宽泛主张“用机器学习预测并剪掉无效 resub/局部逻辑优化”新颖性很低。PruneX 已明确针对 Resub/Mfs2 的无效节点变换做学习剪枝；EffiSyn 已提出轻量特征动态评分剪枝；ELF 已用分类器预剪 refactor cut，并明确可扩展到 resubstitution。
4. **可专利性判断**：不建议以“GNN/ML 加速逻辑综合”或“预测 resub 是否成功并剪枝”作为独立权利要求。建议收窄到 **resub 搜索阶梯中的特定 Late gate 决策点 + 已计算中间状态免费特征 + 因果 warmup 归一化 + 成本感知旁路/级联 + mutating pass 实际增益监督 + C 端低开销部署** 的组合。该窄化方案有中等、有条件的申请可行性，但创造性风险仍高，需要补强对比实验和权利要求级检索。
5. **最大风险**：PruneX/EffiSyn/ELF 及其可能对应的华为/高校专利族；项目文档/代码/PPT 若先公开再申请会破坏新颖性；当前实验对 unseen 家族和 worst-design QoR 的覆盖不足。

## 1. 目前正在做什么：从设想 to 已落地系统

### 1.1 原始目标

`2025_10_25_resub_idea.md` 的目标是在 ABC `resub` 逐节点循环中插入小型预测器，判断当前 cut 是否值得进入昂贵搜索，从而降低 runtime 并尽量保留面积收益。原始设想强调：

- Early/Late 两个决策点；
- cut 内部结构 + 外部 fanout/TFO/MFFC/除子/时序上下文；
- truth-table 签名；
- 小型 GNN，必要时蒸馏到 GBDT/MLP；
- 真实 mutating pass 采样，记录 actual gain、剩余耗时、影响范围；
- 以 Oracle 上界、overhead、gain recall、false prune、net speedup 和 CEC 验收。

注意：文件名写 `2025_10_25`，但文档修订记录和文件时间指向 **2026-10-25**。申请时必须确认真实发明完成日/最早公开日；本报告按检索日 2026-11-24 的公开状态评估。

### 1.2 已实现并验证

| 模块 | 当前状态 | 关键证据 |
|---|---|---|
| 采样器 | `resub_ml -s` 已实现；真实 mutating pass；typed status、hit stage、分段计时、actual gain、early/late remainder | `src/base/abci/abcResubMl.c`；`resub_ml.md`；idea 文档修订记录称 18/18 parity |
| 数据集 | 17,509,101 条样本，28 个真实设计；原 design 字段均误为 `netlist`，后按行号区间恢复 | `parsed_dataset/report.json`；`2026-11-02_resub_ml_progress.md` |
| 模型 | V1 LightGBM 四组；后续 t0c 37 维 Late 模型，固定 250 轮、warmup=256、`deep_ran=1`、每设计负样本封顶 80k | `lightGBM/train_t0c.py`；`models/*.t0c_deploy.json` |
| C 端推理 | LightGBM 文本模型解析，平铺连续节点数组；不依赖 LightGBM runtime | `abcResubMlModel.c/h`；`resub_ml_apply.md` §9.6 |
| 在线 gate | `Rsml_ApplyGate` 使用 12 免费原始量 + 8 比值 + 7 log1p + 10 warmup 归一化；不再调用 MFFC/TFO 上下文遍历 | `abcResubMl.c:476` 起 |
| 部署模式 | apply/shadow；小 pass 旁路；gate 分项计时；`RESUB_ML_STATS` 统计 | `abcResubMl.c`；`synth_preamble.tcl`；`parse_resub_stats.py` |
| Flow 集成 | 当前 `scripts/abc_speed.script` 的 K9/K12 已替换为 `resub_ml -a`；K6 保留原 `resub` | `syn_work/flow/scripts/abc_speed.script` |
| 实测 | jpeg：resub 阶梯 0.30 s -> 0.21-0.22 s，AND +0.4%，CEC 等价；31 电路 shadow 正确性通过 | `resub_ml_apply.md` §9.7-9.8；`objects/nangate45/jpeg/*/resub_ml_stats.txt` |

### 1.3 当前技术路线的关键修正

1. **K6 Late gate 无意义**：当前 flow K6 为 N=1，结构上没有可剪深搜；K6 只能考虑 Early gate，且绝对收益小。
2. **Divs3 在 N=2 下是死代码**：K9/K12 Late gate 实际剪的是 Divs12/DivsD/Divs2，不含 Divs3。
3. **GNN 暂缓**：当前数据没有图 payload；标量外部上下文消融显示 TFO 特征昂贵且无稳定收益。数据扩充前不上 GNN。
4. **免费特征优先**：Late gate 当场已有的 `nLeaves/nMffc/nDivs/divs_up/un/binate/root_level/required/slack/root_tt_popcount` 等是主要部署特征。
5. **成本收益必须看净秒数**：只看 skip rate 会误判。旧 27 维 gate 虽然 skip 高，但 25 us/call 开销导致净亏损。
6. **per-design 阈值校准路线被否定**：先验校正、epsilon 探索、分位 floor/cap 在实验中无效或有害；当前保留全局概率阈值。
7. **早停不稳定**：极低正样本率下 AP 早停导致树数剧烈波动；t0c 部署模型改为固定轮数。

### 1.4 尚未实现/需要修正的事项

| 项 | 状态 | 影响 |
|---|---|---|
| GNN 图 payload、truth-table 折叠签名、级联影响标签 | 未实现 | 原始 idea 的 Phase 1/2 核心升级未完成 |
| 采样器真实设计名注入 `-D`、per-pass 上限 `-X` | 当前 usage 未提供 | 数据扩充和 design holdout 仍需外部恢复标签 |
| Early gate 部署 | 代码统一构建 37 维，但文档/脚本仍提 24/27 维 early 模型 | Early 模型与 gate 特征契约不一致，不能直接作为已验证方案 |
| K9 truth-table density | C 端 `r_tt_density` 硬编码 `/4096.0`，训练脚本 K9 用 `/512.0` | K9 C/Python 特征一致性需复核 |
| 小 pass 旁路 | 当前按节点数静态估算 `<12500` 节点旁路 | 文档中“运行中 mean remainder 动态旁路”未实现 |
| 级联 D->C、bagging OOD 分歧、浅树 `max_depth` 重训 | 离线建议/候选，未部署 | 不能作为已实现技术效果写入专利实施例 |
| 多设计端到端 A/B | jpeg 单设计较完整；31 电路主要是 shadow | 专利技术效果需更多 unseen 家族 A/B 支撑 |
| worst-design gain recall | LODO 中 sdcard_fifo 77.8%，正样本仅 6 个 | 不能把 pooled 99.7% 当作单设计保证 |

## 2. 查新范围与方法

### 2.1 已使用来源

- Google Patents 检索接口：成功获取若干英文检索结果和专利元数据/摘要片段。
- OpenAlex：论文标题、年份、DOI、摘要倒排索引。
- Crossref：DOI、出版信息、部分摘要。
- Semantic Scholar：EffiSyn/ELF/DAG-aware 摘要和作者。
- arXiv PDF：PruneX `2309.03208`、ELF `2508.08073` 全文。
- 本地代码/文档/实验结果：用于确认项目实际实施状态。

### 2.2 未覆盖/受限来源

- WeKnora：`http://192.168.229.128/api/v1/knowledge-bases` 返回 502，本次未能检索内部知识库。
- Google Patents 全文页：多次 503 限流；Justia/Espacenet/PatentGuru/USPTO.report 等镜像也出现 403/TLS 失败。因此专利部分目前基于检索结果、元数据和摘要片段，**未完成权利要求全文比对**。
- CNIPA 官方专利检索系统：未登录/未检索。中国申请前必须补做 CNIPA、USPTO、EPO 全文及同族检索。
- Bing/DuckDuckGo：返回验证页或无关区域结果，未作为有效证据。

### 2.3 主要成功检索式

| 来源 | 检索式 | 结果数 | 备注 |
|---|---|---:|---|
| Google Patents | `"logic synthesis" "machine learning"` | 812 | 过宽，含大量非综合专利 |
| Google Patents | `"resubstitution" "pruning"` | 19 | 命中 Synopsys Boolean resubstitution 专利 |
| Google Patents | `"logic synthesis" "gradient boosting"` | 22 | 命中时序预测/XGBoost 相关，非 resub gate |
| Google Patents | `"resubstitution" "machine learning"` | 57 | 多数为噪声，Synopsys resub 专利相关 |
| Google Patents | `"logic synthesis" "pruning" "machine learning"` | 35 | 命中 MERL learning-based synthesis assistance |
| Google Patents | `"logic synthesis" "runtime" "prediction"` | 161 | 多为流程/调度/时序预测 |
| Google Patents | `"and-inverter graph" "machine learning"` | 23 | 命中 GDM/Synopsys AIG ML 专利 |
| OpenAlex | `resubstitution pruning logic synthesis` | 15 | ELF、PruneX、Area-Oriented Resub 等 |
| OpenAlex | `logic synthesis runtime prediction machine learning` | 15 | SNS v2、Pragmatic EDA Runtime、survey |
| OpenAlex | `graph neural network logic synthesis resubstitution` | 15 | LOSTIN、MTLSO、OpenLS-DGF、PruneX |
| OpenAlex | `EffiSyn Efficient Logic Synthesis Dynamic Scoring Pruning` | 8 | EffiSyn ICCAD 2023 |
| arXiv | `2309.03208`、`2508.08073` | 全文 | PruneX、ELF |

尝试但受限的检索式包括：`"resubstitution" "predict"`、`"MFFC" "machine learning"`、`"logic synthesis" "skip" "machine learning"`、`PruneX`、`"domain generalization" "logic synthesis"`、中文“逻辑综合 重替换 剪枝 / 机器学习 / 运行时间预测”、`"resubstitution" "unate"`。这些需要代理人在可访问数据库中补查。

## 3. 最接近论文现有技术

| 文献 | 公开时间 | 与本项目关系 | 重合点 | 主要差异 |
|---|---|---|---|---|
| PruneX: A Circuit Domain Generalization Framework for Efficient Logic Synthesis in Chip Design, arXiv:2309.03208 | arXiv v1 2023-08-22；正式出版信息需复核 | **最接近** | 明确指出 Resub/Mfs2 大量无效节点变换；学习分类器预测 effective node；在线避免无效变换；处理 unseen circuit OOD；Resub 加速最高 3.1x | 算子执行前一次性对所有节点评分/top-k；GCNN+多头 MLP；Resub 特征为 root/child 结构、inv、fanout、level、leaves/cuts、node ID 等；未看到 DivsS/Divs1 后 Late gate、unate/binate 桶、warmup 中位数归一化、小 pass 成本旁路 |
| EffiSyn: Efficient Logic Synthesis with Dynamic Scoring and Pruning, ICCAD 2023, DOI:10.1109/ICCAD57390.2023.10323902 | 2023-10-28 | 很接近 | 轻量结构/功能特征；历史 evaluation/gain 特征；预测 synthesis gain；剪 invalid cuts/subgraphs；降低 overhead；drw 约 35% 加速 | 主要实例是 drw/rewrite；动态评分/遍历顺序；未看到 resub Late gate 和已计算 unate/binate 中间状态 |
| ELF: Efficient Logic Synthesis by Pruning Redundancy in Refactoring, DAC 2025, arXiv:2508.08073 | arXiv 2025-08-11；DAC 2025 | 很接近 | 分类器预剪 unsuccessful cuts；轻量 hand-crafted cut 特征；小 MLP；C++/ONNX 部署；recall-driven；明确说可扩展到 rewrite/resubstitution | 实例是 refactor；特征 root fanout/root level/total cut fanout/cut size/reconvergent nodes/leaves；批量预分类；per-design mean-variance normalization；不是 resub 深搜前在线 Late gate |
| DAG-Aware Synthesis Orchestration, TCAD 2024, DOI:10.1109/TCAD.2024.3397052 | online 2023-10-11 | 背景 | node-level 多优化编排，涉及 rewrite/resub/refactor | 不是 ML 剪枝，主要是算法编排/QoR |
| Fast, Robust and Transferable Prediction for Hardware Logic Synthesis (SNS v2), MICRO 2023, DOI:10.1145/3613424.3623794 | 2023 | 背景 | 跨设计迁移、预训练/微调/域适应、电路等价对比学习 | 预测硬件综合成本，不是 resub cut 级剪枝 |
| LOSTIN, ASAP 2022, DOI:10.1109/ASAP54787.2022.00013 | 2022 | 背景 | hybrid GNN 预测 synthesis flow QoR，seen/unseen 泛化 | flow 级 QoR 预测，不是算子内 gate |
| MTLSO, ASP-DAC 2025, DOI:10.1145/3658617.3697721 | 2025 | 背景 | 多任务学习、层次图表示、AIG+recipe QoR | 图级/flow 级预测，不是 resub 深搜 gate |
| OpenLS-DGF, TCAD 2025, DOI:10.1109/TCAD.2025.3555506 | 2025 | 背景 | 逻辑综合 ML 数据集生成框架，支持 QoR/probability prediction | 数据集框架，不直接公开本项目 gate |
| Bulls-Eye, TCAD 2022, DOI:10.1109/TCAD.2022.3226668 | 2022 | 背景 | few-shot 微调预测 synthesis recipe QoR | recipe 级，不是 cut 级 |
| Area-Driven FPGA Logic Synthesis Using Reinforcement Learning, ASP-DAC 2023, DOI:10.1145/3566097.3567894 | 2023 | 背景 | RL 选择综合变换 | flow/命令级，不是 resub 内部免费特征 gate |
| Efficient Majority-Based Resubstitution via Two-Step Filtering, ISEDA 2026, DOI:10.1109/ISEDA70083.2026.11751436 | 2026 | 背景 | resub 候选剪枝、位运算过滤 | 代数/规则过滤，不是 ML；对象是 MAJ/XMG |
| Area-Oriented Resubstitution For Networks of Look-Up Tables, TCAD 2025, DOI:10.1109/TCAD.2025.3525617 | 2025 | 背景 | simulation-based resub，多节点替换 | LUT 网络算法，不是 ML runtime gate |
| ALSRAC, DAC 2020, DOI:10.1109/DAC18072.2020.9218627 | 2020 | 背景 | approximate resubstitution + care set | 近似综合，不是完全等价 runtime 剪枝 |

### 3.1 PruneX 全文核对要点

PruneX 的在线范式是：先提取所有节点特征，分类器一次性预测分数，选 top-k 节点，再对这些节点顺序应用算子。其 Resub 节点特征表包含：

- functionality：`inv0`、`inv1`；
- child1/child2 features；
- fanout number、level、total level、node ID、leaves number、cuts number。

它强调 transformation-invariant domain knowledge、circuit aggregation、GCNN 表示、domain-aware distributional classifier、focal loss、top-k 阈值。它没有在本项目意义上使用：

- `DivsS` 后的 UP/UN/binate 桶大小；
- `Divs1` 已执行但未命中后的剩余深搜决策；
- 每个 cut 在线 warmup 中位数 log-ratio 归一化；
- 按 gate 调用成本/剩余搜索成本做小 pass 旁路；
- 免费特征先剪、幸存者再付上下文成本的级联。

因此，PruneX 破坏宽泛新颖性，但未必完全覆盖窄化 Late gate 组合。

### 3.2 ELF 全文核对要点

ELF 的 6 维 cut 特征为 root fanout、root level、total cut fanout、cut size、reconvergent nodes、leaf nodes。模型是 6->12->12->6->1 小 MLP，325 参数，批量 tensor 推理，ONNX Runtime/C++ 集成。它明确：

- 高 recall 优先，避免 QoR 损失；
- 特征必须几乎零额外采集成本；
- GNN 推理太贵，不适合 per-cut 时间预算；
- 每个 dataset 单独 mean-variance normalization；
- 方法可扩展到 rewrite/resubstitution。

这对本项目的“轻量特征 + 小模型 + recall 约束 + 归一化”创造性构成很强压力。本项目需要把区别落在 **resub 搜索中间状态、Late gate 位置、因果在线 warmup、成本分层/旁路、actual_gain mutating 采样** 上，而不是泛泛说“轻量模型剪 cut”。

## 4. 最接近专利现有技术

以下基于 Google Patents 检索结果/摘要片段；全文权利要求未成功获取，需代理人补查。

| 专利 | 申请人 | 优先权/申请/公开 | 相关点 | 初步判断 |
|---|---|---|---|---|
| WO2026049839A1, Performance-driven logic optimization for logic synthesis | GDM Holding LLC | 优先权 2024-08-26；申请 2025-06-18；公开 2026-03-05 | 训练 ML 模型预测 AIG area/delay；权利要求片段提到 XGBoost | 覆盖 AIG+ML 预测性能，可能影响宽泛 ML 综合优化主张；未看到 resub Late gate |
| WO2026106925A1, Machine-learning-aided logic synthesis using do-not-care-based backpropagation | Synopsys | 优先权 2024-11-18；申请 2025-11-10；公开 2026-05-21 | ML-aided logic synthesis，don't-care backpropagation | 覆盖 ML 辅助逻辑综合大方向；需查是否涉及 cut/search pruning |
| EP4742079A1, Resynthesis for post-mapping optimization | GDM Holding LLC | 优先权 2024-11-12；申请 2025-10-21；公开 2026-05-13 | resynthesis、design-space exploration、ML 学习 performance metric 评估 cost | 与 post-mapping resynthesis/ML cost 相关；非经典 resub Late gate |
| US20250045492A1, Agile Hardware Implementation System with Learning-Based Synthesis Assistance | MERL | 优先权 2023-08-04；申请 2023-11-13；公开 2025-02-06 | learning-based synthesis assistance；多种 ML 模型 | 宽泛 ML 综合辅助；需查具体决策点 |
| US11010511B2, Scalable boolean methods in a modern synthesis flow | Synopsys | 优先权 2018-08-31；申请 2019-08-30；授权 2021-05-18 | Boolean difference based resubstitution；reconvergent MFFC；truth table/BDD/SAT 选择 | 覆盖 resubstitution 算法本身，不是 ML runtime gate；是重要背景 |
| TWI880196B, Method of executing design flow with machine learning technique | TSMC | 优先权 2023-02-06；申请 2023-04-07；授权 2025-04-11 | ML 执行 design flow，reference ML model | flow 级 ML，可能影响宽泛主张 |
| CN122549310A, A Logic Circuit Modeling and Analysis Method Based on Graph Neural Networks | 大连海事大学 | 申请 2026-04-23；公开 2026-08-11 | GNN 建模分析 AIG | 早于本次检索日；属于 AIG 图建模背景，未看到 resub Late gate |

**目前成功检索中未发现**明确公开以下完整组合的专利：

> 在 AIG resub 的 DivsS/Divs1 之后、Divs12/DivsD/Divs2 之前，使用已计算的 unate/binate 桶大小、MFFC/divisor/level/slack/truth-table popcount 等免费中间状态，经因果 warmup 归一化后由轻量树模型预测 actual_gain>0，低于阈值则跳过剩余深搜，并结合小 pass 成本旁路/级联上下文门控。

但这只是“未检索到”，不是“不存在”。尤其需要补查 Huawei Noah's Ark / USTC / HKUST 对应 PruneX、EffiSyn、ELF 的专利族。

## 5. 本项目与最接近现有技术的特征对比

| 技术特征 | PruneX | ELF | EffiSyn | 本项目当前实现 |
|---|---|---|---|---|
| 目标算子 | Resub/Mfs2，可扩展 | Refactor，明确可扩展 resub | drw/rewrite 实例，通用框架 | ABC 经典 resub K9/K12 Late |
| 决策点 | 算子执行前，节点级一次性预测 | cut 形成后、refactor 前，批量预分类 | 动态评分/剪 invalid cuts/subgraphs | DivsS+Divs1 后、深搜前，逐 cut 在线 |
| 是否保留 cheap search | 未强调 | 未强调 | 未强调 | 保留 Quit/Divs0/DivsS/Divs1，只剪剩余深搜 |
| 关键特征 | root/child、inv、fanout、level、leaves/cuts、ID | root fanout/level、cut fanout/size、reconv、leaves | 轻量结构/功能、历史 gain | nLeaves/nMffc/nDivs、UP/UN/binate、root fanout/level/required/slack、tt popcount、比值/log/warmup |
| 模型 | GCNN + 多头 MLP，focal loss | 小 MLP，BCE/MixUp | 轻量预测模型 | LightGBM GBDT，C 端树遍历 |
| 跨设计泛化 | circuit domain generalization | leave-one-design-out + per-design normalization | 多电路/序列验证 | LODO + warmup median log-ratio + 全局阈值 |
| 在线归一化 | Min-Max normalization | per-design mean-variance | 未详 | 前 256 gate calls 收集中位数，之后冻结；因果可部署 |
| 阈值/选择 | top-k score | recall-driven threshold | dynamic scoring | valid 上 gainR>=98%、fp<=1% 的全局概率阈值 |
| 成本约束 | 模型总时间占比低，GPU 批量 | 强调 per-cut 推理预算 | 强调 lightweight overhead | 明确净秒数；免费特征；小 pass 旁路；TFO 消融 |
| 标签 | effective node transformation | cut refactor success | synthesis gain | mutating pass actual_gain、candidate_gain、apply_result、remainder |
| 部署 | 研究原型/GPU | C++/ONNX | 研究原型 | ABC 内嵌 C，无 Python runtime，shadow/apply/stats |

## 6. 发明专利申请可行性评估

### 6.1 专利客体/技术方案

有希望。若权利要求写成：

- 对 AIG/Boolean 网络执行 resubstitution；
- 在特定搜索阶段之间采集已计算中间状态；
- 用训练模型预测后续搜索产生实际节点增益的概率；
- 根据阈值和成本条件跳过后续搜索；
- 输出功能等价的优化网表；

则属于 EDA/集成电路设计中的具体技术处理，改善计算机系统运行效率并保留电路功能，不是纯数学算法或智力活动规则。应避免只 claim “训练一个模型预测 gain”或“用 GNN 做逻辑综合”。

### 6.2 新颖性

- **宽泛方案：低**。PruneX 已公开 Resub 无效变换学习剪枝；EffiSyn/ELF 公开轻量分类器剪无效 cut/subgraph。
- **窄化方案：中等，待权利要求级确认**。区别集中在：
  1. Late gate 位于 DivsS/Divs1 后、Divs12/DivsD/Divs2 前；
  2. 使用搜索过程已产生的 unate/binate 桶、MFFC/divisor/level/slack/tt popcount 等免费中间状态；
  3. 前 N 个 gate call 的因果 warmup 中位数 log-ratio 归一化；
  4. 全局阈值 + gain recall/false prune 约束；
  5. 小 pass 成本旁路和/或免费特征->上下文特征级联；
  6. 真实 mutating pass 中 actual_gain/remainder 监督采样；
  7. ABC 内嵌 C 树推理、shadow/apply 一致性、模型加载校验；异常自动回退可作为从属方案，但当前代码主要是加载失败拒绝执行。

### 6.3 创造性

风险较高。审查员可能组合：

- PruneX：resub 无效变换 ML 剪枝 + OOD；
- ELF：轻量 cut 特征 + 小模型 + recall 约束 + per-design normalization；
- EffiSyn：历史 gain/动态评分 + 低 overhead；
- 常规工程：阈值、旁路、C 部署、warmup 统计。

要支撑创造性，需要强调并证明**非显而易见的技术效果**：

1. 不是“剪得越多越好”，而是把 gate 放在 cheap search 后，避免剪掉高成功率 Divs1，同时只剪昂贵剩余深搜。
2. 使用 DivsS 后免费 unate/binate 中间状态，比外部 TFO 图上下文更便宜且更稳；TFO 消融无收益甚至有害。
3. 旧上下文 gate 净亏损，免费特征 gate 净收益为正且 gain recall 更高；这是成本约束下的反直觉效果。
4. 因果 warmup 中位数归一化避免使用未来行/全设计分位数，且不需要 per-design 阈值校准。
5. 小 pass 旁路避免 gate 调用成本超过可省搜索时间。
6. mutating pass actual_gain 标签避免冻结网络采样导致的上下文漂移。

### 6.4 实用性

基本满足。已有可运行代码、模型、flow 集成和 jpeg A/B。但专利说明书应给出可复现实施例：特征定义、阈值选择、warmup 长度、模型导出、gate 位置、回退、统计指标、至少一个完整 A/B。

### 6.5 建议保护主题

建议名称方向：

- “基于重替换搜索中间状态的低开销在线剪枝方法、电子设计自动化工具及存储介质”
- “面向 AIG 重替换的分级搜索门控方法、装置及计算机可读存储介质”

独立权利要求骨架（供代理人改写，不是提交文本）：

1. 一种逻辑综合中的重替换剪枝方法，包括：
   - 获取与反图 AIG 中目标节点对应的 cut、MFFC 和 divisor 集合；
   - 执行常量/直连检查、单节点除子分类和单节点替换搜索；
   - 在所述单节点替换搜索之后、多节点组合深搜之前，采集已计算的中间状态特征，至少包括 unate/binate 桶大小、MFFC 大小、divisor 数量、目标节点层级/要求层级/ slack、真值表 popcount；
   - 基于当前 pass 前 N 个门控调用统计的因果归一化参数，对部分特征做在线归一化；
   - 将归一化特征输入轻量树模型，得到后续深搜产生正实际节点增益的概率；
   - 当概率低于阈值时跳过剩余多节点组合深搜，否则执行剩余深搜；
   - 对找到的替换图执行网络更新，得到功能等价的优化网表。

从属权利要求可覆盖：

- K9/K12 分 pass 模型和阈值；
- 12 免费原始量 + 比值 + log1p + warmup dw 特征；
- warmup 中位数/对数直方图；
- gain_recall/false_prune 约束阈值扫描；
- 小 pass 旁路：节点数/预计 gate calls/平均 remainder 与 gate cost 比较；
- 免费特征第一级门控，幸存者再计算 MFFC-side 上下文并第二级门控；
- mutating pass 采样 actual_gain/candidate_gain/apply_result/remainder；
- early/late 样本防泄漏；
- shadow 模式与 C/Python parity；
- 模型缺失/维数不匹配/异常时回退完整 resub；
- 平铺树数组 C 推理；
- flow 统计报告。

不建议作为主权利要求：

- 泛泛“GNN 预测 resub 成功”；
- 未实现的 context-graph/TFO/级联影响标签；
- 已被实验否定的 per-design 概率校准/在线 conformal/epsilon 探索；
- 仅“提高准确率/减少运行时间”的功能性描述；
- 把 LightGBM 本身作为发明点。

## 7. 申请前补强清单

1. **确认时间线**：发明完成日、最早内部/外部公开日、代码是否已 push、PPT/论文是否已公开。若已公开，需评估宽限期/新颖性丧失。
2. **代理人全文检索**：重点补查 PruneX/EffiSyn/ELF 对应专利族，申请人 Huawei/USTC/HKUST/MERL/Synopsys/GDM；检索词包括 resubstitution、MFFC、divisor、unate、binate、cut pruning、logic optimization、runtime prediction、warmup normalization、gradient boosting。
3. **补对比实验**：
   - 本项目 Late gate vs PruneX-like 算子前 early gate；
   - 免费中间状态 vs ELF-like cut 特征；
   - 有/无 warmup 归一化；
   - 有/无小 pass 旁路；
   - 有/无级联；
   - 至少 3-5 个 unseen 家族设计的端到端 runtime/area/delay/CEC；
   - worst-design gain recall 和置信区间。
4. **修复实施一致性**：K9 `r_tt_density`、early gate 特征契约、真实 design 名注入、per-pass 采样上限、模型 manifest 校验。
5. **说明书实施例**：给出完整特征表、阈值、warmup N、模型轮数、C 推理布局、gate 位置、回退、统计口径、A/B 表。
6. **权属与发明人**：确认职务发明/委托开发/合作单位；AI 辅助写代码不改变人类发明人认定，需记录实际构思贡献。
7. **开源合规**：ABC 为 Berkeley 宽松许可，保留版权/许可声明；专利保护与开源分发并行，但公开代码前应先提交申请。

## 8. 证据索引

### 8.1 本地关键文件

- 原始设想：`/home/gy/Desktop/yosys/abc/2025_10_25_resub_idea.md`
- 训练计划：`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/training_plan.md`
- 进展：`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/2026-11-02_resub_ml_progress.md`
- 效率复核：`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/2026-11-02_pruning_efficiency_fix.md`
- 摘要：`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/2026-11-02_pruning_fix_summary.md`
- 部署记录：`/home/gy/Desktop/yosys/abc/resub_ml_apply.md`
- 采样/部署代码：`/home/gy/Desktop/yosys/abc/src/base/abci/abcResubMl.c`
- 模型推理：`/home/gy/Desktop/yosys/abc/src/base/abci/abcResubMlModel.c`
- gate hook：`/home/gy/Desktop/yosys/abc/src/base/abci/abcResub.c:1977`、`:2009`
- 当前 flow：`/home/gy/Desktop/syn_work/flow/scripts/abc_speed.script`
- t0c 训练：`/home/gy/Desktop/lightGBM/train_t0c.py`
- t0c 模型元数据：`/home/gy/Desktop/lightGBM/models/k12_n2_late.t0c_deploy.json`、`k9_n2_late.t0c_deploy.json`
- LODO 结果：`/home/gy/Desktop/syn_work/flow/outdir/resub_capture/parsed_dataset/exp/results_summary.txt`
- jpeg 统计：`/home/gy/Desktop/syn_work/flow/objects/nangate45/jpeg/p1/resub_ml_stats.txt` 等

### 8.2 论文 URL

- PruneX: https://arxiv.org/abs/2309.03208
- ELF: https://arxiv.org/abs/2508.08073 ; https://doi.org/10.1109/DAC63849.2025.11132893
- EffiSyn: https://doi.org/10.1109/ICCAD57390.2023.10323902
- DAG-Aware Synthesis Orchestration: https://doi.org/10.1109/TCAD.2024.3397052
- SNS v2: https://doi.org/10.1145/3613424.3623794
- LOSTIN: https://doi.org/10.1109/ASAP54787.2022.00013
- MTLSO: https://doi.org/10.1145/3658617.3697721
- OpenLS-DGF: https://doi.org/10.1109/TCAD.2025.3555506
- Bulls-Eye: https://doi.org/10.1109/TCAD.2022.3226668
- Area-Driven FPGA RL: https://doi.org/10.1145/3566097.3567894
- Efficient Majority-Based Resubstitution: https://doi.org/10.1109/ISEDA70083.2026.11751436
- Area-Oriented Resubstitution: https://doi.org/10.1109/TCAD.2025.3525617
- ALSRAC: https://doi.org/10.1109/DAC18072.2020.9218627

### 8.3 专利 URL

- WO2026049839A1: https://patents.google.com/patent/WO2026049839A1/en
- WO2026106925A1: https://patents.google.com/patent/WO2026106925A1/en
- EP4742079A1: https://patents.google.com/patent/EP4742079A1/en
- US20250045492A1: https://patents.google.com/patent/US20250045492A1/en
- US11010511B2: https://patents.google.com/patent/US11010511B2/en
- TWI880196B: https://patents.google.com/patent/TWI880196B/en
- CN122549310A: https://patents.google.com/patent/CN122549310A/en

## 9. 最终建议

可以申请，但**不要按原始 GNN 大方案申请**。建议把申请重心放在已落地、可证明、与 PruneX/ELF/EffiSyn 有具体结构差异的 **resub Late gate 免费中间状态 + 因果在线归一化 + 成本感知剪枝**。在提交前完成权利要求级检索和至少多设计 A/B 补强；若无法证明相对 early-gate/轻量 cut 特征方案的稳定净收益和 QoR 优势，创造性风险会显著升高。
