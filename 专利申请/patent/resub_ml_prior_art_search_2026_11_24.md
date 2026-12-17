# Resub ML 在线剪枝专利查新与规避建议

检索日期：2026-11-24  
对应交底书：`resub_ml_patent_disclosure_2026_11_24.md`  
性质：技术查新和撰写风险初评，不是法律意见，也不是完整的自由实施（FTO）分析。

## 1. 结论摘要

1. **宽泛方案风险高**：PruneX 已公开 Resub/Mfs2 无效节点变换的学习剪枝；EffiSyn 已公开轻量特征动态评分剪枝；ELF 已公开 refactor cut 分类预剪，并明确可扩展到 resubstitution。以“用 ML 预测 resub 成功并剪枝”“用轻量模型剪无效 cut”作为独立权利要求，创造性风险很高。
2. **窄化方案有机会**：把保护重点放在 `DivsS/Divs1 后、Divs12/DivsD/Divs2 前` 的 Late gate，以及使用已计算出的 unate/binate 桶、MFFC/divisor/level/slack/popcount 等免费中间状态，配合因果 warmup 归一化、小 pass 成本旁路、免费->上下文级联、mutating pass actual_gain 监督和 C 端低开销推理。
3. **创造性主战场**：审查员可能组合 PruneX + ELF/EffiSyn + 常规工程手段。需要用“旧上下文 gate 净负、免费 Late gate 净正且 gain recall 更高”的实验结果，证明非显而易见的技术效果。
4. **不要写入主权利要求的内容**：未实现的 GNN 图上下文、TFO 图 payload、per-design 概率校准、在线 conformal、epsilon 探索、级联影响标签。这些要么未落地，要么实验已否定。
5. **申请前必须补做**：PruneX/EffiSyn/ELF 对应专利族检索，尤其是 Huawei/USTC/HKUST/MERL/Synopsys/GDM；CNIPA/USPTO/EPO 全文检索；多设计 CEC；时序退化控制。

## 2. 检索范围与限制

### 2.1 已使用来源

- Google Patents 检索接口：获取英文专利检索结果、元数据、摘要片段。
- OpenAlex：论文标题、年份、DOI、摘要。
- Crossref：DOI、出版信息、部分摘要。
- Semantic Scholar：EffiSyn/ELF/DAG-aware 摘要和作者。
- arXiv PDF：PruneX `2309.03208`、ELF `2508.08073` 全文。
- 本地代码、实验日志、报告：确认实施状态和实验数据。

### 2.2 未覆盖/受限来源

- WeKnora：`http://192.168.229.128/api/v1/knowledge-bases` 返回 502，本次未检索内部知识库。
- Google Patents 全文页：多次 503 限流；Justia/Espacenet/PatentGuru/USPTO.report 等镜像出现 403/TLS 失败。因此专利部分主要基于检索结果、元数据和摘要片段，**未完成权利要求全文比对**。
- CNIPA 官方专利检索系统：未登录/未检索。
- Bing/DuckDuckGo：返回验证页或无关区域结果，未作为有效证据。

因此，本报告的“未发现”只表示本次公开检索未发现，不表示不存在。正式申请前必须由专利代理人补做权利要求级检索。

### 2.3 主要成功检索式

| 来源 | 检索式 | 结果数 |
|---|---|---:|
| Google Patents | `"logic synthesis" "machine learning"` | 812 |
| Google Patents | `"resubstitution" "pruning"` | 19 |
| Google Patents | `"logic synthesis" "gradient boosting"` | 22 |
| Google Patents | `"resubstitution" "machine learning"` | 57 |
| Google Patents | `"logic synthesis" "pruning" "machine learning"` | 35 |
| Google Patents | `"logic synthesis" "runtime" "prediction"` | 161 |
| Google Patents | `"and-inverter graph" "machine learning"` | 23 |
| OpenAlex | `resubstitution pruning logic synthesis` | 15 |
| OpenAlex | `logic synthesis runtime prediction machine learning` | 15 |
| OpenAlex | `graph neural network logic synthesis resubstitution` | 15 |
| OpenAlex | `EffiSyn Efficient Logic Synthesis Dynamic Scoring Pruning` | 8 |
| arXiv | `2309.03208`、`2508.08073` | 全文 |

尝试但受限的检索式包括：`"resubstitution" "predict"`、`"MFFC" "machine learning"`、`"logic synthesis" "skip" "machine learning"`、`PruneX`、`"domain generalization" "logic synthesis"`、中文“逻辑综合 重替换 剪枝 / 机器学习 / 运行时间预测”、`"resubstitution" "unate"`。这些需要代理人在可访问数据库中补查。

## 3. 最接近论文现有技术

| 文献 | 公开时间 | 与本项目关系 | 重合点 | 主要差异 |
|---|---|---|---|---|
| PruneX, arXiv:2309.03208 | arXiv v1 2023-08-22 | **最接近** | Resub/Mfs2 无效节点变换；学习分类器预测 effective node；在线避免无效变换；跨电路 OOD；Resub 加速最高 3.1x | 算子执行前一次性对所有节点评分/top-k；GCNN+多头 MLP；Resub 特征为 root/child 结构、inv、fanout、level、leaves/cuts、node ID 等；未看到 DivsS/Divs1 后 Late gate、unate/binate 桶、warmup 中位数归一化、小 pass 成本旁路 |
| EffiSyn, ICCAD 2023, DOI:10.1109/ICCAD57390.2023.10323902 | 2023-10-28 | 很接近 | 轻量结构/功能特征；历史 evaluation/gain 特征；预测 synthesis gain；剪 invalid cuts/subgraphs；降低 overhead；drw 约 35% 加速 | 主要实例是 drw/rewrite；动态评分/遍历顺序；未看到 resub Late gate 和已计算 unate/binate 中间状态 |
| ELF, DAC 2025, arXiv:2508.08073 | arXiv 2025-08-11；DAC 2025 | 很接近 | 分类器预剪 unsuccessful cuts；轻量 hand-crafted cut 特征；小 MLP；C++/ONNX 部署；recall-driven；明确说可扩展到 rewrite/resubstitution | 实例是 refactor；特征 root fanout/root level/total cut fanout/cut size/reconvergent nodes/leaves；批量预分类；per-design mean-variance normalization；不是 resub 深搜前在线 Late gate |
| DAG-Aware Synthesis Orchestration, TCAD 2024 | online 2023-10-11 | 背景 | node-level 多优化编排，涉及 rewrite/resub/refactor | 不是 ML 剪枝，主要是算法编排/QoR |
| SNS v2, MICRO 2023 | 2023 | 背景 | 跨设计迁移、预训练/微调/域适应、电路等价对比学习 | 预测硬件综合成本，不是 resub cut 级剪枝 |
| LOSTIN, ASAP 2022 | 2022 | 背景 | hybrid GNN 预测 synthesis flow QoR，seen/unseen 泛化 | flow 级 QoR 预测，不是算子内 gate |
| MTLSO, ASP-DAC 2025 | 2025 | 背景 | 多任务学习、层次图表示、AIG+recipe QoR | 图级/flow 级预测，不是 resub 深搜 gate |
| OpenLS-DGF, TCAD 2025 | 2025 | 背景 | 逻辑综合 ML 数据集生成框架，支持 QoR/probability prediction | 数据集框架，不直接公开本项目 gate |
| Bulls-Eye, TCAD 2022 | 2022 | 背景 | few-shot 微调预测 synthesis recipe QoR | recipe 级，不是 cut 级 |
| Area-Driven FPGA Logic Synthesis Using RL, ASP-DAC 2023 | 2023 | 背景 | RL 选择综合变换 | flow/命令级，不是 resub 内部免费特征 gate |
| Efficient Majority-Based Resubstitution via Two-Step Filtering, ISEDA 2026 | 2026 | 背景 | resub 候选剪枝、位运算过滤 | 代数/规则过滤，不是 ML；对象是 MAJ/XMG |
| Area-Oriented Resubstitution For Networks of Look-Up Tables, TCAD 2025 | 2025 | 背景 | simulation-based resub，多节点替换 | LUT 网络算法，不是 ML runtime gate |
| ALSRAC, DAC 2020 | 2020 | 背景 | approximate resubstitution + care set | 近似综合，不是完全等价 runtime 剪枝 |

### 3.1 PruneX 全文核对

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

### 3.2 ELF 全文核对

ELF 的 6 维 cut 特征为 root fanout、root level、total cut fanout、cut size、reconvergent nodes、leaf nodes。模型是 `6->12->12->6->1` 小 MLP，325 参数，批量 tensor 推理，ONNX Runtime/C++ 集成。它明确：

- 高 recall 优先，避免 QoR 损失；
- 特征必须几乎零额外采集成本；
- GNN 推理太贵，不适合 per-cut 时间预算；
- 每个 dataset 单独 mean-variance normalization；
- 方法可扩展到 rewrite/resubstitution。

这对本项目的“轻量特征 + 小模型 + recall 约束 + 归一化”创造性构成很强压力。本项目需要把区别落在 **resub 搜索中间状态、Late gate 位置、因果在线 warmup、成本分层/旁路、actual_gain mutating 采样** 上。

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

## 5. 特征对比

| 技术特征 | PruneX | ELF | EffiSyn | 本项目 |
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

## 6. 可专利性风险评级

| 方案 | 新颖性 | 创造性 | 结论 |
|---|---|---|---|
| “用 ML 预测 resub 是否成功并剪枝” | 低 | 低 | 不建议作为独立权利要求 |
| “用轻量 cut 特征和小模型剪无效逻辑优化” | 低 | 低 | ELF/EffiSyn 已覆盖大方向 |
| “GNN + 外部 TFO 图上下文 + resub 剪枝” | 中 | 中 | 未实现，且当前消融显示 TFO 无稳定收益；不建议主权利要求 |
| “Late gate + 免费中间状态 + 因果 warmup + 成本旁路” | 中 | 中高 | 建议作为主权利要求，但需实验和检索补强 |
| “级联免费特征->上下文特征 + 小 pass 旁路” | 中 | 中高 | 可作为从属/独立方案，需证明净收益 |
| “mutating pass actual_gain 监督 + early/late 防泄漏” | 中 | 中 | 可作为从属方案，单独保护偏弱 |

## 7. 规避与撰写建议

### 7.1 独立权利要求

建议写成“方法 + 装置 + 存储介质”三组：

- 方法独立权利要求聚焦 Late gate 位置、免费中间状态特征、因果 warmup、成本启用条件、跳过剩余深搜、网络更新；
- 装置独立权利要求聚焦 EDA 工具中的模块划分：重替换搜索模块、特征提取模块、在线归一化模块、树模型推理模块、剪枝控制模块、网络更新模块；
- 存储介质独立权利要求聚焦计算机程序。

### 7.2 从属权利要求

建议覆盖：

- K9/K12 分 pass 模型和阈值；
- 12 原始量 + 8 比值 + 7 log + 10 warmup；
- warmup 中位数/对数直方图；
- `gain_recall>=98%`、`false_prune<=1%` 的阈值扫描；
- 小 pass 旁路；
- 免费特征第一级、上下文特征第二级的级联；
- mutating pass 采样 actual_gain/candidate_gain/apply_result/remainder；
- Early/Late 样本防泄漏；
- shadow 模式与 C/Python parity；
- 模型缺失/维数不匹配/异常时回退完整 resub；
- 平铺树数组 C 推理；
- flow 统计报告。

### 7.3 避免写入主权利要求

- 泛泛“GNN 预测 resub 成功”；
- 未实现的 context-graph/TFO/级联影响标签；
- 已被实验否定的 per-design 概率校准/在线 conformal/epsilon 探索；
- 仅“提高准确率/减少运行时间”的功能性描述；
- 把 LightGBM 本身作为发明点。

### 7.4 需要补强的实验

1. 本项目 Late gate vs PruneX-like 算子前 early gate；
2. 免费中间状态 vs ELF-like cut 特征；
3. 有/无 warmup 归一化；
4. 有/无小 pass 旁路；
5. 有/无级联；
6. 至少 3-5 个 unseen 家族设计的端到端 runtime/area/delay/CEC；
7. worst-design gain recall 和置信区间；
8. 时序退化控制：timing-aware 阈值、延迟约束特征、按 pass 回退。

## 8. 检索结论

本项目**不适合**以“机器学习加速逻辑综合”或“预测 resub 成功并剪枝”作为宽泛发明点。建议以“resub 搜索阶梯中的 Late gate 免费中间状态在线门控”作为核心，配合因果 warmup、成本旁路、级联和 mutating pass 监督，形成较窄但更稳定的权利要求。

在正式提交前，必须完成：

- PruneX/EffiSyn/ELF 对应专利族检索；
- CNIPA/USPTO/EPO 全文检索；
- 权利要求级特征对比；
- 多设计 CEC 和时序控制实验；
- 发明人/申请人/公开时间线确认。
