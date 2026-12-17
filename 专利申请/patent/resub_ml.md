# ABC `resub_ml` 命令 —— resub 逐 cut ML 采样器

> 实现：[src/base/abci/abcResubMl.c](src/base/abci/abcResubMl.c)（采样器 + 部署 + 命令）、
> [src/base/abci/abcResubMlModel.c](src/base/abci/abcResubMlModel.c)（LightGBM 文本模型加载/推理）
> 共享头：[src/base/abci/abcResubInt.h](src/base/abci/abcResubInt.h)（导出的 manager 结构 + typed 枚举）
> 引擎仪表化：[src/base/abci/abcResub.c](src/base/abci/abcResub.c)（拆分计时 + typed status）
> 注册：`src/base/abci/abc.c`（Synthesis 组，命令名 `resub_ml`）；编译：`module.make` 已加入
> 设计出处：`2025_10_25_resub_idea.md`（§2 决策点、§3 标签、§4 上下文、§8 采集、§12.2 Oracle）
> 新增 `resub_ml -a` 部署模式查阅：[resub_ml_apply.md](resub_ml_apply.md)

## 一句话

`resub_ml -s` 跑一遍**与生产 `resub` 完全同轨迹**的 mutating pass，在两个决策点（Early/Late gate）
把每个 cut 的**输入上下文 + 分阶段耗时 + typed 标签**写成 JSONL，用于训练"这个 cut 值不值得进昂贵
resub 搜索"的剪枝模型，并同时给出 Oracle 上界。

`resub_ml -a` 是部署模式：加载训练好的 LightGBM 模型，在同一 Late/Early gate 上预测成功概率，
低于阈值就直接跳过昂贵的 `Divs12/DivsD/Divs2/Divs3` 深搜。

## 定位

| | `resub` | `hist`（refactor 版） | **`resub_ml`（本命令）** |
|---|---|---|---|
| 引擎 | 经典 resub | refactor | 经典 resub（复用同一引擎） |
| 改网络 | 是 | `-s` 否 / `-a` 是 | **是**（采样必须跑真实 mutating pass，见 §8） |
| 采样单位 | — | 每节点一行 `<hash> <saved> <added> <score>` | **每 cut 一到两行 JSONL**（early/late gate） |
| 决策点 | — | 单一（是否 refactor） | **两级**（Early / Late gate，防特征泄漏） |
| 上下文 | — | 结构 hash | MFFC 共享 / 外部 fanout / TFO / 除子桶 / 时序 |

`resub_ml` 借用了 `hist` 的 sample 模式骨架（`-s` 开关、`-S/-F` 指定文件、append 写、结构哈希式
provenance），但把"单点打分"升级成"两级 gate + 丰富上下文 + 分阶段计时"。

## 用法与参数

```text
usage: resub_ml -s [-S <file>] [-P <str>] [-KNMF <num>] [-lzv]
       resub_ml -a -m <model.txt> -t <prob> [-g early|late] [-KNMF <num>] [-lzv]
  -s        采样模式（完整 mutating resub）
  -a        部署模式（ML 剪枝 mutating resub）
  -S <file> JSONL 输出文件，append 打开 [默认 resub_samples.jsonl]
  -P <str>  provenance 里的 pass 标签 [默认 k<K>_n<N>，M≠1 时追加 _m<M>]
  -m <file> LightGBM 文本模型（部署模式必填）
  -t <num>  概率阈值；低于该值的 cut 被剪枝（部署模式必填）
  -g <str>  剪枝 gate：late 或 early [默认 late]
  -K <num>  cut 最大叶数 (4..16)         [默认 8，同 resub]
  -N <num>  最多新增节点数 (0..3)        [默认 1，同 resub]
  -M <num>  单步最少省节点数 (0..)        [默认 1，同 resub]
  -F <num>  ODC 观测锥层数               [默认 0=关，同 resub]
  -l        切换是否维护层数             [默认开，同 resub]
  -z        切换是否允许零收益替换       [默认关；开启等价于 -M 0]
  -v        额外打印引擎分阶段计时表     [默认关]
  -h        打印用法
```

参数语义与 `resub` **逐一对齐**（`-K/-N/-M/-F/-l/-z/-v` 同义），因此可以用与生产 flow 完全相同的
配置采样。示例（对应 `abc_speed.script` 的三段阶梯，追加到同一文件）：

```text
read i10.aig; strash
resub_ml -s -S i10.jsonl -K 6          -P k6
resub_ml -s -S i10.jsonl -K 9  -N 2    -P k9_n2
resub_ml -s -S i10.jsonl -K 12 -N 2    -P k12_n2
```

部署示例：

```text
resub_ml -a -g late -K 12 -N 2 \
  -m /home/gy/Desktop/lightGBM/models/k12_n2_late.spw1_ss1.txt \
  -t 7.491380959555752e-05
```

Flow 中可直接选择新增的 [abc_speed_resub_apply.script](../../syn_work/flow/scripts/abc_speed_resub_apply.script)
（注意根据仓库路径修正链接），或在 `make synth` 时覆盖：

```bash
ABC_SCRIPT=abc_speed_resub_apply.script ABC_EXE=/home/gy/Desktop/yosys/abc/abc make synth
```

## 核心性质（务必了解）

1. **轨迹一致（drop-in faithful）**：采样器镜像 `Abc_NtkResubstitute` 的每一处跳过、eval、`-M`
   过滤、apply 顺序，成功的替换**照常落地**。已实测 **18/18** 与生产 `resub` 逐节点相等
   （6 设计 × 3 阶段）。因此采样得到的网络演化 = 生产网络演化，后续 cut 的上下文不会漂移。
2. **append 写 + meta 行分隔**：文件以 `"a"` 打开，每次调用先写一行 `"type":"meta"` 再写样本。
   多次运行自动累积；换设计/换阶段前若不想混，请先 `rm` 目标文件。
3. **防泄漏是结构性的**：Early gate 在 DivsS 之前，看不到 unate/binate 桶；因此 **early 行根本不写**
   `divs_up/divs_un/divs_binate`，只有 late 行才写。这不是靠解析脚本自觉，而是 C 端物理上不输出。
4. **计时粒度**：底层 `Abc_Clock()` 是 µs 级，所以 `timing_ns` 字段都是 1000 的整数倍（ns 单位）。
5. **改网络**：采样会修改当前网络（与 `resub` 一样）。要对同一设计跑多阶段，请像 flow 那样串联。

## 输出文件格式（JSONL，每行一个 JSON 对象）

文件里有两类行，用 `type` 区分：

- `"type":"meta"`：每次调用一行，记录本次 pass 的全局配置与网络规模。
- `"type":"sample"`：每个被评估的 cut 一行 **early**，若该 cut 到达 Late gate 再追加一行 **late**。
  同一 cut 的 early/late 两行共享 `sample_id`，可 join。

解析时用 `type` 过滤 meta，用 `provenance.row`（`"early"`/`"late"`）区分两级样本。

### meta 行字段

| 字段 | 含义 |
|---|---|
| `schema_version` | 数据 schema 版本（当前 `1`） |
| `design` | 网络名（`pNtk->pName`，通常是文件路径） |
| `pass_id` | 本次 pass 标签（`-P`，或默认 `k<K>_n<N>`） |
| `timestamp` | 采样时刻（`Extra_TimeStamp()`） |
| `config{K,N,M,F,update_level,use_zeros}` | 本次 pass 的完整配置 |
| `nodes` | pass 开始时的 AND 节点数 |
| `levels` | pass 开始时的网络层数 |
| `cis`/`cos`/`latches` | 输入/输出/寄存器数 |
| `tfo_depth_max`/`tfo_nodes_max` | 有界 TFO 遍历的深度/节点上限（当前 3 / 128） |

meta 行示例：

```json
{"type":"meta","schema_version":1,"design":".../i2c","pass_id":"k6","timestamp":"Sun Oct 25 21:07:08 2026","config":{"K":6,"N":1,"M":1,"F":0,"update_level":1,"use_zeros":0},"nodes":1342,"levels":20,"cis":147,"cos":142,"latches":0,"tfo_depth_max":3,"tfo_nodes_max":128}
```

---

## sample 行字段（详解：具体采样了哪些内容）

一条 sample 行分五个块：`provenance` / `decision` / `context` / `timing_ns` / `label`。
下面逐字段给出**名称、含义、如何计算、何时为 -1、early/late 可见性**。

### (1) `provenance` —— 分组与追踪（**不进模型**）

| 字段 | 含义 |
|---|---|
| `design` | 网络名，同 meta |
| `pass_id` | pass 标签，同 meta |
| `sample_id` | 本 pass 内 cut 的顺序号；同一 cut 的 early/late 两行共享此 id |
| `row` | `"early"` 或 `"late"`，标记该行属于哪个 gate |

> `design`、`sample_id`、以及下文 `decision.root_id` 都是**元数据**，只能用于分组/追踪/可视化，
> **绝不能作为模型输入**（会记住设计名与绝对节点 id，见设计文档 §3.5、§15 泄漏评审）。

### (2) `decision` —— 决策点与配置

| 字段 | 含义 / 计算 |
|---|---|
| `stage` | `"early"` 或 `"late"`，同 `row` |
| `root_id` | 当前 cut 的 root 节点 id（`pNode->Id`；跨 pass 因 `Abc_NtkReassignIds` 不可比，仅追踪用） |
| `nLeaves` | cut 的叶数（`Vec_PtrSize(vLeaves)`），≤ K |
| `gate_reached` | **early 行有效**：该 cut 是否真的走到了 Early gate 决策位（即 cheap check 没直接命中）。const/Divs0 命中时为 0（它们在 gate 之前就返回了）。late 行恒为 1。 |
| `config{K,N,M,F,update_level,use_zeros}` | 本次 pass 配置（全局特征，见设计文档 §4.6） |

### (3) `context` —— 决策点可见的输入特征（**模型输入 x**）

这是采样的核心。字段分四组：MFFC/除子、root fanout、时序、TFO。

**MFFC 与除子：**

| 字段 | 含义 / 计算 | early | late | -1 条件 |
|---|---|:--:|:--:|---|
| `nMffc` | root 的 MFFC 大小（`Abc_NodeMffcInside` 返回），= 删除 root 可回收的独占扇出锥节点数（含 root），是 gain 的理论上界 | ✓ | ✓ | NO_CUT |
| `nDivs` | 进入匹配的候选除子数（cut 叶 + root TFI 锥 + fanout 扩张；不含末尾追加的 MFFC 节点）。被 `ABC_RS_DIV1_MAX=150` 卡 | ✓ | ✓ | NO_CUT |
| `divs_overflow` | 1 = 除子池超容量，CollectDivs 直接放弃该节点（status=DIV_OVERFLOW）。此时 `nDivs` 记为放弃时已收集的部分除子数（非 stale） | ✓ | ✓ | — |
| `divs_up` | DivsS 输出的**正向 unate** 除子数（`d⊆f`，可进 OR 桶 `vDivs1UP`） | ✗ | ✓ | DivsS 未跑 |
| `divs_un` | DivsS 输出的**负向 unate** 除子数（`d⊇f`，可进 AND 桶 `vDivs1UN`） | ✗ | ✓ | DivsS 未跑 |
| `divs_binate` | DivsS 输出的**双调**除子数（`vDivs1B`） | ✗ | ✓ | DivsS 未跑 |

> `divs_up/un/binate` 是 DivsS 的精确输出，**只能在 Late gate 用**（设计文档 §4.3）。UP/UN 桶里一个
> 节点和它的补可能各占一项（DivsS 会把 `Abc_ObjNot(pObj)` 也 push），所以桶大小是"带相位"的计数。

**root fanout 上下文（外部信号，设计文档 §4.1）：**

| 字段 | 含义 / 计算 | -1 条件 |
|---|---|---|
| `root_fanout_count` | root 的总 fanout 数（`Abc_ObjFanoutNum`） | NO_CUT |
| `root_po_fanout_count` | 其中直接驱动 CO（PO/latch 输入）的数量 | NO_CUT |

**MFFC 共享上下文（设计文档 §4.2）：** 由 `Rsml_ContextMffc` 在 eval 后、apply 前算，读 `vTemp`
（本次 cut 的 MFFC 节点表，含 root）。

| 字段 | 含义 / 计算 | -1 条件 |
|---|---|---|
| `mffc_ext_refs` | 从 MFFC 节点指向**非 MFFC、非 const** 节点的 fanin 边总数（锥对外的引用次数） | NO_CUT |
| `mffc_side_inputs` | 上述去重后的**不同侧输入**个数（锥的边界支撑集大小） | NO_CUT |
| `side_input_fanout_sum` | 这些不同侧输入的 `Abc_ObjFanoutNum` 之和（侧输入被外部共享的程度） | NO_CUT |

> 这三个字段区分"看着大但完全私有"的锥与"数值大但大量共享"的锥——共享度高意味着可删节点少、
> gain 更可能低于 `nMffc` 上界。

**紧凑函数签名（设计文档 §6）：**

| 字段 | 含义 / 计算 | -1 条件 |
|---|---|---|
| `root_tt_popcount` | root 仿真真值表的置位数（`2^nLeavesMax` bit，即 `nWords` 个字的 popcount）。一个廉价的函数指纹 | 未跑仿真（DIV_OVERFLOW / NO_CUT） |

**时序与层级上下文（设计文档 §4.5）：**

| 字段 | 含义 / 计算 | -1 条件 |
|---|---|---|
| `root_level` | root 当前逻辑层数（`Abc_ObjLevel`） | NO_CUT |
| `required_level` | root 的 required level（`Abc_ObjRequiredLevel`） | `-l` 关（fUpdateLevel=0）或 NO_CUT |
| `level_slack` | `required_level - root_level`（可用层数余量） | required<0 时 |

**有界 TFO / 可观测性上下文（设计文档 §4.4）：** 由 `Rsml_ContextTfo` 从 root 沿 fanout 做 BFS，
深度 ≤ `tfo_depth_max`(3)、节点 ≤ `tfo_nodes_max`(128)，CO 计数但不展开。

| 字段 | 含义 / 计算 |
|---|---|
| `tfo_node_count` | 有界 BFS 覆盖的 AND 节点数（不含 CO） |
| `tfo_po_count` | 有界 BFS 可达的 CO（PO/latch）数 |
| `tfo_max_depth` | BFS 实际到达的最大深度 |
| `tfo_truncated` | 1 = 撞到节点上限(128) 或深度上限且仍有未展开 fanout |

> 当前 flow `F=0`（不开 ODC），但保留 TFO 字段以支持未来 `-F>0`，也刻画替换的外部影响范围。

### (4) `timing_ns` —— 分阶段耗时（ns；**runtime head 标签 / 权重**）

对应引擎各阶段（本次已把原来混在一起的槽拆开）：

| 字段 | 对应引擎阶段 |
|---|---|
| `cut` | `Abc_NodeFindCut`（重汇聚 cut 生成） |
| `odc` | don't-care 计算（仅 `-F>0`；否则 0） |
| `mffc` | `Abc_NodeMffcInside` |
| `div` | `Abc_ManResubCollectDivs` |
| `sim` | `Abc_ManResubSimulate`（穷举真值表仿真） |
| `res0` | cheap check：`Abc_ManResubQuit`(const) + `Abc_ManResubDivs0`(equal) |
| `resS` | `Abc_ManResubDivsS`（unate/binate 分桶） |
| `res1` | `Abc_ManResubDivs1`（1 新节点） |
| `res12` | `Abc_ManResubDivs12`（三元 OR/AND，2 新节点） |
| `resD` | `Abc_ManResubDivsD`（两两配对生成二级除子） |
| `res2` | `Abc_ManResubDivs2`（OR-AND / AND-OR，2 新节点） |
| `res3` | `Abc_ManResubDivs3`（3 新节点；**本 flow N≤2，恒 0**） |
| `apply` | `Dec_GraphToNetwork` + `Abc_AigReplace`（仅被接受的替换；否则 0） |
| `remainder` | **从本行 gate 到该 cut 处理结束的总耗时**（runtime head 的学习目标） |

`remainder` 按行分别定义（设计文档 §8.2，不能用总时间代替）：

- **early 行** = `resS + res1 + res12 + resD + res2 + res3 + apply`（Early gate 之后的一切）
- **late 行** = `res12 + resD + res2 + res3 + apply`（Late gate 之后的一切）

### (5) `label` —— 决策点之后才知道的监督标签（**y，绝不进模型输入**）

| 字段 | 含义 / 取值 |
|---|---|
| `status` | `NONE` / `DIV_OVERFLOW` / `MATCH` / `NO_MATCH`（typed，消除 `nLastGain==-1` 的二义） |
| `found_graph` | 1 = `status==MATCH`（找到替换图） |
| `first_hit_stage` | `none`/`const`/`Divs0`/`Divs1`/`Divs12`/`Divs2`/`Divs3`（首个命中的阶梯级；仅标签/分析） |
| `mechanism` | 精确结构模式，见下方枚举（由 used-node 计数器增量推出） |
| `estimated_gain` | `nLastGain` = 预估 gain（`nMffc − 用掉节点数`；无匹配时 -1） |
| `candidate_gain` | `found_graph ? nLastGain : 0`（resub *提议*的 gain） |
| `accepted_by_min_saved` | 1 = 通过 `-M` 过滤（`nLastGain ≥ nMinSaved`） |
| `apply_result` | `not_applied` / `applied` / `failed` |
| `actual_gain` | `nodes_before − nodes_after`（**实测**净省节点；未 apply 为 0） |
| `saved_nodes` | apply 删除的节点数（`nNodesMid − nNodesAfter`） |
| `added_nodes` | `Dec_GraphToNetwork` 新建的节点数（`nNodesMid − nodes_before`） |
| `replacement_ands` | 替换图的 AND 数（`Dec_GraphNodeNum`） |
| `nodes_before` / `nodes_after` | apply 前/后的 AIG 节点数 |
| `level_before` / `level_after` | root 层数 apply 前/后（`level_after` 取新 root 节点） |
| `level_delta` | `level_after − level_before` |
| `deep_ran` | 1 = 过了 Late gate 且真的跑了 Divs12+（`fEvalDeep`） |

**恒等式（可做数据校验）：** `actual_gain == saved_nodes − added_nodes`。
`estimated_gain`(预估) 常 ≠ `actual_gain`(实测)，差异来自 strash 合并与共享节点复用——这正是设计
文档 §1.6/§3.4 要显式记录的"预估 vs 实测"偏差。

**三类"零收益"必须区分**（设计文档 §3.3 核心要求）：

| 情形 | status | found_graph | candidate_gain | accepted | actual_gain |
|---|---|---|---|---|---|
| 除子溢出，没评估 | `DIV_OVERFLOW` | 0 | 0 | 0 | 0 |
| 评估了没找到 | `NO_MATCH` | 0 | 0 | 0 | 0 |
| 找到但被 `-M` 拒 | `MATCH` | 1 | >0 | **0** | **0** |
| 找到且落地 | `MATCH` | 1 | >0 | 1 | >0 |

---

## 枚举取值附录

- **status**：`NONE`（未评估，如无 cut）、`DIV_OVERFLOW`、`MATCH`、`NO_MATCH`
- **first_hit_stage**：`none`、`const`、`Divs0`、`Divs1`、`Divs12`、`Divs2`、`Divs3`
- **mechanism**：`const`、`equal`、`single_or`、`single_and`（Divs1）、`double_or`、`double_and`
  （Divs12 三元）、`double_or_and`、`double_and_or`（Divs2）、`triple_or_and`、`triple_and_or`
  （Divs3）、`none`
- **apply_result**：`not_applied`、`applied`、`failed`（现网 `Abc_AigReplace` 恒返回 1，故 `failed`
  实际不可达，字段为防未来变化保留）
- **行类型**：`early`（每个被评估 cut 一行）、`late`（仅 DivsS 跑过且 Divs1 未命中的 cut）

**行发射规则：**
- Early 行：只要 Eval 被调用就写；`gate_reached` 标记是否真的到了决策位。
- Late 行：`fEvalDivsS && first_hit_stage != Divs1` 时写；`deep_ran` 再区分是进了 Divs12+（1）
  还是被 `nSteps==1 / nMffc==2` 结构门槛挡住（0）。

---

## stdout 摘要与 Oracle 上界

每次采样结束打印（`-v` 会额外打印引擎的分阶段计时表）：

```text
resub_ml: cuts N (no-cut .., overflow .., match .., no-match ..)  applied ..  rejected-M ..  apply-failed ..
  hits by stage : const ..  Divs0 ..  Divs1 ..  Divs12 ..  Divs2 ..  Divs3 ..
  actual_gain   : <=0 ..  ==1 ..  >=2 ..
  records       : <行数> rows (<cut 数> cuts, early+late)
  stage times   : cut .. mffc .. div .. sim .. 0 .. S .. 1 .. 12 .. D .. 2 .. 3 .. apply ..
  early gate    : reached <n>  remainder <s>  oracle-savable <s> (<p>% of eval time)
  late gate     : reached <n> (deep ran <m>)  remainder <s>  oracle-savable <s> (<p>% of eval time)
```

- **actual_gain 分布**（`<=0 / ==1 / >=2`）= 设计文档 §3.3 的 gain class 分布表。
- **stage times** = §12.1 要求的各阶段耗时表（已拆分 DivsS/Divs1、Divs12/Divs2，恢复 Divs3）。
- **oracle-savable** = 对所有到达该 gate 且 `actual_gain==0` 的 cut，累加其 `remainder`——即
  "完美剪枝（gain 0 就跳过）能省下的时间"，是 §12.2 的 Oracle 上界。
- **% of eval time** = oracle-savable / 整个 resub pass 的 eval 总时间。
- 比值 `oracle-savable / remainder` = 深搜里"白跑"(gain 0) 的占比，反映分类空间大小。

**读法（K6 vs K9/K12）：** K6-N1 结构上无深搜（`nSteps==1` 恒在 Divs1 后返回），故 late gate 的
`deep ran=0`、oracle-savable=0——**K6 只能用 Early gate**。K9/K12 的 late gate 才有真实空间。

---

## 完整真实样例

**early 行**（i2c，K6，Divs1 命中 `single_or`，已落地，gain 1）：

```json
{"type":"sample","schema_version":1,"provenance":{"design":".../i2c","pass_id":"k6","sample_id":9,"row":"early"},"decision":{"stage":"early","root_id":299,"nLeaves":4,"gate_reached":1,"config":{"K":6,"N":1,"M":1,"F":0,"update_level":1,"use_zeros":0}},"context":{"nMffc":2,"nDivs":9,"divs_overflow":0,"root_fanout_count":6,"root_po_fanout_count":0,"root_level":2,"required_level":10,"level_slack":8,"mffc_ext_refs":3,"mffc_side_inputs":3,"side_input_fanout_sum":14,"root_tt_popcount":60,"tfo_node_count":19,"tfo_po_count":0,"tfo_max_depth":3,"tfo_truncated":1},"timing_ns":{"cut":4000,"odc":0,"mffc":4000,"div":5000,"sim":4000,"res0":4000,"resS":4000,"res1":4000,"res12":0,"resD":0,"res2":0,"res3":0,"apply":17000,"remainder":25000},"label":{"status":"MATCH","found_graph":1,"first_hit_stage":"Divs1","mechanism":"single_or","estimated_gain":1,"candidate_gain":1,"accepted_by_min_saved":1,"apply_result":"applied","actual_gain":1,"saved_nodes":2,"added_nodes":1,"replacement_ands":1,"nodes_before":1342,"nodes_after":1341,"level_before":2,"level_after":3,"level_delta":1,"deep_ran":0}}
```

**late 行**（i2c，K9-N2，Divs2 命中 `double_and_or`，含 `divs_up/un/binate`，early 行无此三字段）：

```json
{"type":"sample","schema_version":1,"provenance":{"design":".../i2c","pass_id":"k9_n2","sample_id":425,"row":"late"},"decision":{"stage":"late","root_id":715,"nLeaves":4,"gate_reached":1,"config":{"K":9,"N":2,"M":1,"F":0,"update_level":1,"use_zeros":0}},"context":{"nMffc":3,"nDivs":7,"divs_overflow":0,"divs_up":1,"divs_un":1,"divs_binate":5,"root_fanout_count":1,"root_po_fanout_count":0,"root_level":3,"required_level":8,"level_slack":5,"mffc_ext_refs":4,"mffc_side_inputs":4,"side_input_fanout_sum":45,"root_tt_popcount":320,"tfo_node_count":3,"tfo_po_count":0,"tfo_max_depth":3,"tfo_truncated":1},"timing_ns":{"cut":5000,"odc":0,"mffc":4000,"div":5000,"sim":4000,"res0":4000,"resS":4000,"res1":4000,"res12":4000,"resD":5000,"res2":4000,"res3":0,"apply":6000,"remainder":19000},"label":{"status":"MATCH","found_graph":1,"first_hit_stage":"Divs2","mechanism":"double_and_or","estimated_gain":1,"candidate_gain":1,"accepted_by_min_saved":1,"apply_result":"applied","actual_gain":1,"saved_nodes":3,"added_nodes":2,"replacement_ands":2,"nodes_before":1301,"nodes_after":1300,"level_before":3,"level_after":4,"level_delta":1,"deep_ran":1}}
```

---

## 构建与依赖

- 已加入 `src/base/abci/module.make`，直接 `make` 即可（Makefile 已固化
  `ABC_USE_NAMESPACE=abc`、`ABC_USE_LIBSTDCXX=1`，见 `hist_command.md` 的构建注意）。
- 依赖 `abcResub.c` 的引擎（本命令要求它已带拆分计时 + typed status 仪表化）。
- `abcResubInt.h` 只被 `abcResub.c` 与 `abcResubMl.c` include；`abcOrchestration.c` 仍用它自己的
  private static 副本，二者无链接冲突（符号表已确认只有一份 external `Abc_ManResubStart/Eval`）。

## 已知局限 / 未实现（Phase 1+）

- **上下文图 payload 未采集**：`node_features / edge_index / edge_type / role_mask`（设计文档 §5）
  尚未写入；当前只有标量上下文 + popcount 签名。GNN 训练需要 Phase 1 补图构建与序列化。
- **完整真值表签名未采集**：只记了 `root_tt_popcount`；§6 的 64/128-bit 折叠签名待补。
- **`reused_nodes`/`edge_delta` 未单列**：可由 `replacement_ands − added_nodes`（复用数）与节点数
  推导，AIG 里边数 = 2×AND 数，故未冗余存储。
- **`affected_scope`（替换影响范围）标签未采集**：设计文档 §3.4 的外部 fanout 影响面、重汇聚等
  辅助标签待 Phase 1。
- **shadow 模式未实现**：当前已有 `-s` 采样和 `-a` 在线剪枝；shadow 模式（基线 `resub` 与 `resub_ml -a` 同轮对比）尚未实现。
- **单设计单趟数字**：随附 Oracle 表是单次运行，正式 Phase 0 需在 ISCAS+EPFL+ORFS 全集、三阶段
  重跑，并补 `nMffc/nDivs/fanout` 启发式基线对照（§12.4）。
