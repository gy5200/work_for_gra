# ABC `resub` 算子详解（PPT 素材）

> 代码基线：`/home/gy/Desktop/yosys/abc`
> 主角：经典 `resub` 命令，入口 `Abc_CommandResubstitute`（`src/base/abci/abc.c:8728`）
> 引擎：`Abc_NtkResubstitute`（`src/base/abci/abcResub.c:72`）与 `Abc_ManResubEval`（`src/base/abci/abcResub.c:1877`）
>
> 本文按 PPT 页面组织：每页给出「页面内容」和「讲解要点」。方框图和表格可以直接照着画，
> 代码引用用于备查页。建议总页数 18–22 页，讲解 30–40 分钟。

## 核心速览（如果只做一页纸）

```
每个节点 → 重汇聚 cut(K) → MFFC → divisors → 2^K 位并行仿真
        → Quit/Divs0（0 新节点）→ Divs1（1 个）→ Divs12/Divs2（2 个）→ Divs3（3 个，-N 3）
        → gain = MFFC - 新增节点数，默认 gain >= 1 才替换
```

- **本质**：用网络中已有节点重新实现当前节点，而不是从头综合。
- **收益**：删掉 MFFC，换入少量新节点；净减少节点数。
- **关键剪枝**：unate/binate 分类，把 `O(D^3)` 的组合限制在极性兼容的桶内。
- **关键开关**：`-K` 看多大范围，`-N` 允许多少新节点，`-M` 接受门槛，`-F` 是否用 ODC，`-l` 是否保持级数。
- **一句话调参**：K 从小到大多轮，N 先 1 后 2；K16/N3 收益递减、成本很高。

---

## 目录

1. 一句话理解 resub
2. 为什么需要 resub：与 rewrite / refactor 的分工
3. 问题定义与关键术语
4. 一个直观例子
5. 命令接口与常用参数
6. 算法总览：网络级 + cut 级两层循环
7. 网络级流程：节点遍历与 cut 计算
8. MFFC 与 divisor 收集
9. 位并行仿真与相位归一化
10. Care set 与 ODC
11. 搜索阶梯：resub 的核心
12. Unate / binate 分类：搜索空间的剪枝
13. 接受条件与网络更新
14. 复杂度分析
15. 实测数据与调参直觉
16. 边界条件、局限与常见误解
17. ABC 中的其他 resub 实现与 ML 扩展
18. 总结
- 附录 A：代码地图
- 附录 B：一个 cut 的完整伪代码
- 附录 C：verbose 输出字段对照
- 附录 D：术语表
- 附录 E：PPT 排版与讲稿建议

---

## Slide 1. 一句话理解 resub

### 页面内容

**resub（resubstitution，重替换）**

> 对一个 AIG 节点，用网络中**已有的其他节点**（divisor）加**少量新节点**重新实现它的功能；
> 如果新结构比原来的局部锥（MFFC）小，就替换掉，从而减少节点数/面积。

一句话公式：

```
gain = |MFFC| - 新增节点数
```

默认只有 `gain >= 1` 才接受。

### 讲解要点

- 先讲直觉：不是从头综合，而是“看看周围有没有现成的积木可以拼出这个节点”。
- “重替换”强调 **re-substitute**：把当前节点的函数，用别的节点重新表示。
- 它和 `rewrite`、`refactor` 都是 AIG 上的局部重构，但信息来源不同，后面一页专门对比。

---

## Slide 2. 为什么需要 resub：与 rewrite / refactor 的分工

### 页面内容

ABC technology-independent 阶段的三类局部重构：

| 算子 | 主要信息来源 | 典型动作 | 擅长 |
|---|---|---|---|
| `rewrite` | 当前 cut 的真值表 + 预计算 NPN 库 | 查表找等价/更优的 4 输入结构 | 标准局部简化 |
| `refactor` | 当前 cut 的 SOP，做代数分解 | 用 factoring 生成多节点结构 | 打破不适合查表的结构 |
| `resub` | **网络中已存在的节点**（divisor） | 用 divisor 组合出 root 函数 | 利用跨 cone 的**重汇聚冗余** |

### 讲解要点

- rewrite/refactor 更像“只看这个局部锥内部”；resub 会主动看锥外、甚至扇出方向上的节点。
- resub 的优势场景：AIG 经过多轮优化后，存在大量**功能重复/重汇聚**的节点，可以直接复用。
- 三者通常交替使用，形成 `balance → rewrite → resub → refactor → ...` 的阶梯；K 从小到大多轮。
- 提醒：ABC 里 resub 有多套实现，本页和后续默认讲经典 `resub` 命令（`Abc_ManResub` 引擎）。

---

## Slide 3. 问题定义与关键术语

### 页面内容

给定 AIG 节点 `root`、一个 fanin-limited cut（叶数 ≤ K）：

| 术语 | 含义 |
|---|---|
| **root** | 当前要重综合的 AND 节点 |
| **cut / leaf** | 截断 root 的 TFI 的边界节点集合；cut 内所有逻辑都能用这些叶表示 |
| **MFFC** | root 的最大无扇出锥（maximal fanout-free cone）；替换 root 后这些节点会变成死节点 |
| **divisor** | 可用来表达 root 的节点：cut 叶、MFFC 外的 TFI 节点、部分 TFO 邻居 |
| **replacement graph** | 用 divisor 作叶子、由 ≤ N 个新 AND 节点组成的小图 |
| **care set** | 替换只需要匹配 root 的模式集合；默认是全 1（完全等价），开启 ODC 后是可观测模式 |
| **gain** | `MFFC 大小 - 新增节点数`；MFFC 大小包含 root 本身 |

形式化目标：

```
找一个图 G(divisors)，使得  G ≡ root  在 care set 上成立
并且  new_nodes(G) <= N，  |MFFC| - new_nodes(G) >= M
```

### 讲解要点

- 强调 MFFC 是“替换后会消失的节点”，所以它是收益的上界。
- divisor 不能来自 MFFC，因为那些节点马上要被删掉。
- care set 是“允许不等价的范围”；默认不用 ODC 时就是完全等价。

---

## Slide 4. 一个直观例子

### 页面内容

逻辑表达式示例（AIG 中 OR 用带反相的 AND 实现，图中省略反相圈）：

```
替换前：  R = a·b + a·c
          MFFC = {n1 = a·b, n2 = a·c, old_R}   共 3 个节点

如果网络中已经存在 divisor：x = b + c

替换后：  R = a·x
          新增 1 个节点（a & x），删除 3 个节点

          gain = 3 - 1 = 2
```

示意：

```
   a ──┬── n1(a·b) ──┐
       │              ├── old_R = n1 + n2      ──►      a ──┐
   b ──┘              │                                     ├── new(a·x) = R
   a ──┬── n2(a·c) ──┘                             x = b+c ─┘
       │
   c ──┘
```

### 讲解要点

- 这个例子不是“消掉某个节点”，而是“用已有节点 x 把两个乘积项合并”。
- 真实 AIG 没有 OR 门，`n1 + n2` 会表示成 `~(~n1 & ~n2)`，所以 old_R 也是一个 AND 节点；收益计算不受影响。
- 对应到代码，这是 `Divs1` 类命中：`d0 | d1` 形式，新增 1 个 OR 节点（AIG 中是一个带反相的 AND）。
- 注意：例子中的 x 必须已经是网络中的 divisor，resub 不会凭空造出 `b+c`。

---

## Slide 5. 命令接口与常用参数

### 页面内容

```text
usage: resub [-KNMF <num>] [-lzvwh] [-PDV <num>]

-K <num> : cut 最大叶数 (4 <= num <= 16)          [default = 8]
-N <num> : 最多新增节点数 (0 <= num <= 3)          [default = 1]
-M <num> : 单步最少节省节点数 (0 <= num)            [default = 1]
-F <num> : 计算 ODC 的扇出层数                     [default = 0，关闭]
-l       : 关闭“保持逻辑级数”（默认保持）            [default = 保持]
-z       : 允许零收益替换（等价于 -M 0）            [default = 关]
-v       : 打印统计
-w       : 打印 ODC 详细统计
-P/-D/-V : 不执行 resub，导出 resub 问题到二进制文件  [默认关闭]
```

约束：网络必须已经 `strash`（AIG 表示），且不能包含 choice 节点。

### 讲解要点

- `-K` 是能力上限：cut 越大，能看到的重汇聚逻辑越多，但仿真和搜索都更贵。
- `-N` 是“允许新增几个节点”：0 只做常量/直连替换，1 做单节点模式，2 做双节点模式，3 才会进入 Divs3。
- `-M 0` / `-z`：允许 gain = 0 的替换，用于“结构重组但不省面积”，常与后续 rewrite 配合。
- `-l` 是反逻辑：默认保持级数，传 `-l` 表示**不**保持级数（允许加深）。
- `-P/-D/-V` 是数据导出模式，不修改网络，后面 ML 扩展会用到。

---

## Slide 6. 算法总览：网络级 + cut 级两层循环

### 页面内容

**网络级**（对每个节点做一次）：

```
for each node root in AIG:                  // 只遍历进入循环时的节点
    if persistant or fanout(root) > 1000: skip
    cut = FindCut(root, K)                  // 重汇聚驱动，叶数 <= K
    care = ODC(cut, F) or all-ones
    graph = ResubEval(root, cut, N)         // 核心搜索
    if graph and gain >= M:
        apply graph to AIG
```

**cut 级**（`Abc_ManResubEval`）：

```
MFFC = MffcInside(root, cut)
divs = CollectDivs(cut, root, MFFC)         // 叶 + MFFC 外 TFI + TFO 闭包
Simulate(divs)                              // 2^K 个模式，位并行
if root 在 care set 上为常量: return 常量
if 某个 divisor 等于 root:   return 直连
DivsS()                                     // unate / binate 分类
if N >= 1: Divs1()                          // 1 个新节点
if N >= 2: Divs12(), DivsD(), Divs2()       // 2 个新节点
if N >= 3: Divs3()                          // 3 个新节点
return 第一个命中，或 NULL
```

### 讲解要点

- 两层循环：外层决定“在哪个节点、看多大范围”，内层决定“用什么结构替换”。
- 搜索是**贪心、第一个命中即返回**，不做全局最优；顺序按代价从低到高。
- 每个节点只处理一次；替换产生的新节点不会在这一轮被再次访问（`nNodes` 快照）。
- 这是单遍 pass，通常在脚本里用不同 K 跑多遍。

---

## Slide 7. 网络级流程：节点遍历与 cut 计算

### 页面内容

**网络级步骤**（`Abc_NtkResubstitute`，`abcResub.c:72`）：

1. `Abc_AigCleanup`：清掉悬空节点。
2. 启动 cut manager 和 resub manager；按需启动 ODC manager。
3. 若保持级数（默认），启动 reverse levels，用于计算 `RequiredLevel`。
4. `Abc_NtkForEachNode` 遍历节点：
   - 跳过 persistant 节点；
   - 跳过 fanout > 1000 的节点；
   - `Abc_NodeFindCut(pManCut, pNode, 0)` 计算 cut；
   - 可选计算 ODC；
   - `Abc_ManResubEval` 搜索；
   - 收益达标则 `Dec_GraphUpdateNetwork` 应用。
5. 收尾：`Abc_NtkReassignIds`、重算 level、`Abc_NtkCheck`。

**cut 计算**（`Abc_NodeFindCut`，`abcReconv.c:256`）：

- 从 root 的两个 fanin 开始；
- 每次尝试把一个叶子替换成它的 fanin，选择“新增叶子最少、共享最多”的扩展；
- 直到叶数达到 K 或没有可扩展的叶子。

### 讲解要点

- 这不是普通的“深度优先截断”，而是**重汇聚驱动**：优先把会合流的逻辑包进 cut。
- 重汇聚越多，divisor 之间越可能有功能关系，resub 越容易找到替换。
- 跳过 fanout > 1000 是工程保护：大扇出节点替换会影响太多地方，收益/风险不划算。
- 反向 level 的计算让搜索可以问：“这个替换会不会让路径超过 required time？”

---

## Slide 8. MFFC 与 divisor 收集

### 页面内容

**MFFC 计算**（`Abc_NodeMffcInside`，`abcRefs.c:351`）：

1. 人为给 cut 叶子的 fanout 计数 +1；
2. 对 root 做 deref（引用计数递减）；
3. 引用计数降到 0 的节点就是 MFFC；
4. 再 ref 回来，恢复现场。

MFFC 包含 root 本身；`|MFFC|` 就是“替换 root 后最多能删掉的节点数”。

**divisor 来源**（`Abc_ManResubCollectDivs`，`abcResub.c:406`）：

1. cut 叶（按顺序编号，仿真时赋基本真值表）；
2. root 的 TFI 中、但**不在 MFFC** 的节点（被外部共享的逻辑，替换后仍存活）；
3. **TFO 闭包**：对已有 divisor 的 fanout，若两个 fanin 都已在 divisor 集合中，且不是 CO、不是 root、level 不超过 Required，则加入；
4. 最后把 MFFC 节点也追加到 `vDivs` 用于仿真，但搜索只使用前 `nDivs` 个，MFFC 节点不能当 divisor。

**容量**：

- 单节点 divisor 上限 `ABC_RS_DIV1_MAX = 150`（含 cut 叶）；
- 双节点 divisor 对上限 `ABC_RS_DIV2_MAX = 500`；
- 超限则跳过该 cut（fork 中标记为 `RESUB_ST_OVERFLOW`）。

### 讲解要点

- divisor 的顺序是拓扑序：叶在前，内部节点在后，扇出闭包最后；因此一遍仿真即可。
- “MFFC 外”很关键：MFFC 内的节点会随 root 一起删除，不能拿来搭新结构。
- TFO 闭包让 resub 能利用 root 扇出方向上的兄弟节点，这是它区别于“只看 TFI”的算子之处。
- 150/500 的预算决定了搜索规模，也是性能分析里的常数。

---

## Slide 9. 位并行仿真与相位归一化

### 页面内容

**为什么仿真**：cut 的支撑集最多 K 个叶，K ≤ 16，可以对全部 `2^K` 个输入模式做位并行仿真。

```c
nBits  = 1 << K;
nWords = (nBits <= 32) ? 1 : nBits / 32;
```

- 叶 k 的真值表：所有第 k 位为 1 的模式；
- 每个节点：把（可能反相的）fanin 字做按位 AND；
- 所有 divisor 一遍拓扑扫描即可得到完整真值表。

**相位归一化**：

```
if (sim[0] & 1) {           // 第一个模式为 1
    fPhase = 1;             // 记录该节点被反相
    sim = ~sim;             // 全部取反，使首模式恒为 0
} else fPhase = 0;
```

- 这样所有 divisor 的仿真向量首位都是 0；
- 文字（literal）的极性 = `fPhase XOR 边反相`；
- root 也做同样归一化，最后建图时若 root 的 `fPhase=1`，把整个图取反。

### 讲解要点

- 这是“用仿真代替 SAT/BDD”：在 cut 的输入空间里，比较是精确的。
- 位并行让 64/128/256 个模式同时算；K=8 时每个 divisor 只有 8 个 word。
- 相位技巧避免为每个 divisor 存两份（正/反）真值表，只多存一个 bit。
- 代价随 K 指数增长：K=8 → 8 words；K=12 → 128 words；K=16 → 2048 words（每 divisor 8 KB）。

---

## Slide 10. Care set 与 ODC

### 页面内容

所有比较都带 care set：

```c
if ( ((func0 op func1) ^ root) & careSet )
    // 在 care set 内不相等，继续找
```

- 默认 `careSet` 全 1：替换必须在 cut 的全部输入模式上等价。
- `-F <num>`：以 root 为中心，向上看 num 层扇出，计算 ODC（observability don't care）：

```c
pManOdc = Abc_NtkDontCareAlloc(nCutMax, nLevelsOdc, ...);
Abc_NtkDontCareCompute(pManOdc, pNode, vLeaves, pCareSet);
```

- ODC 窗口构造/量化失败时，`Abc_NtkDontCareCompute` 会把 care set 填成全 1，退化为完全等价检查。
- 开启 ODC 后，替换只需要在“外部可观测”的模式上匹配 root。

### 讲解要点

- ODC 的收益：同一组 divisor 可能本来“不完全等价”，但在可观测范围内等价，于是多出替换机会。
- 代价：每个 cut 多一次窗口构造 + 量化 + 真值表计算；`-w` 可以看 ODC 统计。
- 默认 `-F 0`：多数 flow 不开 ODC，先用完全等价拿到稳定收益。
- 正确性：窗口内的 ODC 是精确的；失败时退化为全 care，不会误删逻辑。

---

## Slide 11. 搜索阶梯：resub 的核心

### 页面内容

按“新增节点数”从少到多枚举替换形式（`d` 表示 divisor 或其反相文字）：

| 阶段 | 替换形式 | 新增节点 | gain | 触发条件 |
|---|---|---|---|---|
| `Quit` | 常量 0 / 1 | 0 | MFFC 大小 | root 在 care set 上恒为常量 |
| `Divs0` | 单个 divisor / 其反 | 0 | MFFC 大小 | 与某个 divisor 完全相等 |
| `Divs1` | `d0 ∨ d1` 或 `d0 ∧ d1` | 1 | MFFC - 1 | N ≥ 1 |
| `Divs12` | `d0 ∨ d1 ∨ d2` 或 `d0 ∧ d1 ∧ d2` | 2 | MFFC - 2 | N ≥ 2 |
| `Divs2` | `d0 ∨ (d1 ∧ d2)` 或 `d0 ∧ (d1 ∨ d2)` | 2 | MFFC - 2 | N ≥ 2 |
| `Divs3` | `(d0 op d1) ∨ (d2 op d3)`，`op ∈ {∧, ∨}` | 3 | MFFC - 3 | N ≥ 3 |

代码中的实际顺序：

```
Quit → Divs0 → [N>=1] DivsS → Divs1
     → [N>=2] Divs12 → DivsD → Divs2
     → [N>=3] Divs3
```

提前退出条件（避免做无用功）：

```c
if (N == 0 || |MFFC| == 1) return NULL;   // Divs0 之后
if (N == 1 || |MFFC| == 2) return NULL;   // Divs1 之后
if (N == 2 || |MFFC| == 3) return NULL;   // Divs2 之后
```

也就是说：`Divs1` 要求 `MFFC ≥ 2`，`Divs12/Divs2` 要求 `MFFC ≥ 3`，`Divs3` 要求 `MFFC ≥ 4`；
否则新增节点数已经不小于 MFFC，收益非正。

### 讲解要点

- 阶梯思想：先试“几乎免费”的常量/直连，再试 1 个新节点，最后才做 2–3 个新节点的组合搜索。
- 每一级命中就返回，不继续找更优解；所以结果是“第一个可行解”，不是全局最优。
- `Divs12` 和 `Divs2` 都是 2 个新节点，但形式不同：前者是 3 文字的或/与（`d0|d1|d2` / `d0&d1&d2`），后者是“单文字 + 两文字项”的与或/或与（`d0|(d1&d2)` / `d0&(d1|d2)`）。
- `Divs3` 只有 `-N 3` 才会执行；`-N 2` 在 `Divs2` 后直接返回（这一点在讲解 `-N` 时容易讲错）。
- 路线图：`Quit`/`Divs0` 是“白捡”；真正的搜索从 `Divs1` 开始，性能瓶颈在 `Divs12`/`DivsD`/`Divs2`。

---

## Slide 12. Unate / binate 分类：搜索空间的剪枝

### 页面内容

暴力枚举所有 divisor 组合是 `O(D^2)` / `O(D^3)`；`DivsS` 先用仿真做**包含关系**测试，把 divisor 分桶。

对 root 函数 `R` 和 divisor 函数 `d`（都在 care set 内比较）：

| 测试 | 含义 | 存入 | 用途 |
|---|---|---|---|
| `d & ~R == 0` | `d ⇒ R`，d 是 R 的蕴含项 | `vDivs1UP` | OR 项 |
| `~d & ~R == 0` | `~d ⇒ R` | `vDivs1UP`（反相文字） | OR 项 |
| `~d & R == 0` | `R ⇒ d`，d 是 R 的 implicate（子句） | `vDivs1UN` | AND 项 |
| `d & R == 0` | `R ⇒ ~d` | `vDivs1UN`（反相文字） | AND 项 |
| 以上都不满足 | binate | `vDivs1B` | 两文字项 |

对 `vDivs1B` 中的节点对，再做两文字包含测试（`DivsD`）：

- `(l0 & l1) ⇒ R` → 两文字蕴含项，存入 `vDivs2UP0/UP1`（4 种极性组合）；
- `R ⇒ (l0 | l1)` → 两文字蕴含项，存入 `vDivs2UN0/UN1`（4 种极性组合）；
- 每类最多 `ABC_RS_DIV2_MAX = 500` 对。

### 讲解要点

- 这是 resub 能把 `O(D^3)` 降到可接受的关键：只在“极性兼容”的桶里组合。
- `Divs1` 用两个单文字桶：UP 桶做 OR，UN 桶做 AND。
- `Divs12` 用三个单文字桶：UP 做三输入 OR，UN 做三输入 AND。
- `Divs2` 用一个单文字 + 一个两文字项：UP 做 `d0 | (d1 & d2)`，UN 做 `d0 & (d1 | d2)`。
- 所有包含测试都是位并行的一条按位与/或，成本远低于 SAT。

---

## Slide 13. 接受条件与网络更新

### 页面内容

`Abc_ManResubEval` 返回 `Dec_Graph_t *`，并给出估计收益：

```c
p->nLastGain = p->nMffc;       // Quit / Divs0
p->nLastGain = p->nMffc - 1;   // Divs1
p->nLastGain = p->nMffc - 2;   // Divs12 / Divs2
p->nLastGain = p->nMffc - 3;   // Divs3
```

网络级接受条件：

```c
if (pFForm == NULL) continue;
if (pManRes->nLastGain < nMinSaved) {  // 默认 nMinSaved = 1
    Dec_GraphFree(pFForm);
    continue;
}
Dec_GraphUpdateNetwork(pNode, pFForm, fUpdateLevel, pManRes->nLastGain);
```

**级数约束**（默认 `fUpdateLevel = 1`）：

```c
Required = Abc_ObjRequiredLevel(root);
```

- `DivsS` 过滤掉 `Level > Required - 1` 的 divisor；
- `DivsD` 过滤掉 `Level > Required - 2` 的 divisor；
- 这样新结构的输出 level 不超过 `Required`，不破坏时序目标。
- 传 `-l` 后 `Required = INF`，只看面积，可能加深逻辑。

**应用替换**：

1. `Dec_GraphToNetwork`：把 `Dec_Graph` strash 成 AIG 节点（结构哈希可能复用已有节点）；
2. `Abc_AigReplace`：替换 root，并删除变成死节点的 MFFC；
3. 实际节省的节点数 = 替换前后的 AIG 节点数之差，可能和 `nLastGain` 不完全一致。

### 讲解要点

- `gain` 是估计值：strash 复用、MFFC 交叉、level 约束都可能让实际收益偏离估计。
- 默认 `-M 1` 保证每一步严格减少节点；`-z` 允许“零收益但可能改善结构”的替换。
- 级数保持是默认行为：很多 flow 里面积优化不能以加深关键路径为代价。
- `Dec_GraphUpdateNetwork` 的返回值在经典代码里没有被检查；fork 的 ML 采样器会额外记录实际 apply 结果。

---

## Slide 14. 复杂度分析

### 页面内容

设：

- `K` = cut 最大叶数；
- `D` = divisor 数（≤ 150 + K）；
- `U` / `B` = unate / binate 桶大小；
- `P` = 两文字项对数（≤ 500）；
- `W = 2^K / 32` = 每个真值表的 word 数。

| 步骤 | 复杂度 | 说明 |
|---|---|---|
| cut + MFFC + divisor 收集 | `O(cone size)` | 线性遍历 |
| 仿真 | `O(D · W)` | 位并行 |
| `Divs1` | `O(U² · W)` | 两两组合 |
| `Divs12` | `O(U³ · W)` | 三三组合，最贵 |
| `DivsD` | `O(B² · W)` | 两文字项，带上限 500 |
| `Divs2` | `O(U · P · W)` | 单文字 × 两文字项 |
| `Divs3` | `O(P² · W)` | 两只项组合，仅 N=3 |

K 的影响：

```
K = 8  → W = 8
K = 12 → W = 128
K = 16 → W = 2048     // 每 divisor 8 KB，sim 缓冲约 1.2 MB
```

### 讲解要点

- 真正的指数项是 `2^K`（仿真和每次比较的 word 数），组合项是 `U²`/`U³`。
- 实际运行中大量 cut 在 `Quit`/`Divs0`/`Divs1` 就结束，深搜只发生在少数 cut 上。
- K 从 8 提到 16，单次比较成本约 256 倍；所以大 K 必须配合更小的搜索深度或剪枝。
- 这也是 ML 剪枝的动机：`Divs12/DivsD/Divs2` 是主要耗时，且不少 cut 最终 gain = 0。

---

## Slide 15. 实测数据与调参直觉

### 页面内容

在 `i10.aig`（strash 后 2675 个 AND，level 50）上的四组运行：

| 参数 | 命中总数 | 常量 | 直连 | 单 OR | 单 AND | 双 AND | OR-AND | AND-OR | OR-2ANDs | 实际 gain | 时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `-K 6 -N 1` | 284 | 6 | 41 | 28 | 209 | 0 | 0 | 0 | 0 | 349（13.05%） | 0.00 s |
| `-K 8 -N 1`（默认） | 301 | 8 | 44 | 28 | 221 | 0 | 0 | 0 | 0 | 390（14.58%） | 0.01 s |
| `-K 12 -N 2` | 478 | 10 | 54 | 34 | 301 | 37 | 14 | 28 | 0 | 598（22.36%） | 0.04 s |
| `-K 16 -N 3` | 503 | 10 | 56 | 33 | 300 | 39 | 14 | 28 | 23 | 624（23.33%） | 0.72 s |

解读：

1. 第一段 K=6 已经拿到 349 个节点（13.1%），时间几乎可以忽略；K=8 只多 41 个节点。
2. K=12 / N=2 相对 K=8 多拿 208 个节点（+7.8 个百分点），时间 4 倍。
3. K=16 / N=3 相对 K=12 只多拿 26 个节点（+0.97 个百分点），时间 18 倍；其中 Divs3 占 0.30 s。
4. 典型调参：先用 `-K 6/-K 8` 低价清理，再用 `-K 9/-K 12 -N 2` 做一轮深搜；`-N 3 -K 16` 只在面积优先的收尾阶段考虑。

生产 flow 中的典型阶梯（三段 resub 与 rewrite/refactor 交替）：

```text
resub -K 6
rewrite -z
resub -K 9 -N 2
refactor -z
resub -K 12 -N 2
```

### 讲解要点

- 数字来自单设计、单次运行，只用于说明趋势，不是 benchmark 结论。
- “命中总数”是成功替换的次数，不是节省的节点数；一次替换可能省多个节点（MFFC 大于新增数）。
- 深搜的边际收益递减：K16/N3 比 K12/N2 贵 18 倍，只多 4% 的收益。
- 这组数据直接支撑“K/N 阶梯 + 剪枝”的工程策略。

---

## Slide 16. 边界条件、局限与常见误解

### 页面内容

**前置条件**

- 必须是 strashed AIG；不能有 choice 节点。
- cut 必须是合法 cut（用叶子可以把 root 的 TFI 截断）。

**搜索的局限**

- 单遍、贪心、第一个命中即返回；节点顺序会影响结果。
- 不做全局最优，也不会为了后续替换而暂时接受负收益。
- 只使用现有 divisor + ≤ N 个新节点；不会凭空生成任意新逻辑。
- divisor 预算 150、pair 预算 500，超限直接跳过 cut。
- 大扇出节点被跳过（网络级 > 1000，divisor 扇出 > 100）。

**收益的局限**

- `nLastGain` 是估计值；strash 复用、MFFC 交叉、level 约束会让实际 gain 偏离。
- 默认 `-M 1` 拒绝零收益；`-z` 才允许结构重组型替换。
- 默认保持级数；要面积不要深度时才用 `-l`。

**常见误解**

- “`-N 2` 会跑 Divs3” → 不会；`nSteps == 2` 在 Divs2 后直接返回。
- “resub 会做 SAT/BDD 证明” → 不，cut 内是位并行仿真，等价性在 2^K 个模式上精确。
- “`-K` 越大越好” → 收益递减，成本指数增长；需要阶梯。
- “verbose 的 TOTAL 就是省下的节点数” → TOTAL 是命中次数，Gain 才是节点数差。

### 讲解要点

- 这一页适合放在“使用注意事项”，帮助同事避免调参误区。
- 特别强调 `-N 2` 不跑 Divs3，这是实际读代码才会发现的细节。
- 如果听众关心 QoR，强调“估计收益 vs 实际收益”的差异，以及脚本里要用最终 `print_stats` 验证。

---

## Slide 17. ABC 中的其他 resub 实现与 ML 扩展

### 页面内容

ABC 里不止一套 resub 实现：

| 实现 | 入口 | 特点 |
|---|---|---|
| 经典 resub | `resub` / `Abc_ManResub`（`abcResub.c`） | 本 PPT 主角；AIG + cut + 仿真 + divisor 阶梯 |
| Dar resub | `Dar_ManResub`（`src/opt/dar/darResub.c`） | 供 Gia 脚本使用，如 `compress2rs` 的 resub 阶梯 |
| Gia resub | `&resub`（`src/aig/gia/giaResub.c`） | GIA 表示上的版本，参数 `-N/-S/-D` |
| 单实例求解器 | `resub_unate` / `resub_core` | 读 PLA 格式的单个 resub 问题，研究/基准用 |

**本组的 ML 扩展**（fork）：

- 观察：K9/K12 的深搜（Divs12/DivsD/Divs2）占主要时间，且大量 cut 最终 gain = 0。
- `resub_ml -s`：跑与生产 `resub` 完全同轨迹的 mutating pass，在每个 cut 的 early/late gate 记录特征、分阶段耗时和 typed 标签（JSONL）。
- `resub_ml -a`：加载 LightGBM 模型，在 late gate 预测“是否值得深搜”，低于阈值就剪枝。
- 关键工程点：`abcResubInt.h` 导出 manager 结构和 typed 状态，采样器/部署与生产引擎共用同一份代码路径。

### 讲解要点

- 如果听众只关心经典算子，这页可以简单带过，重点放“其他实现”的表格。
- 如果讲本组工作，强调“不是改算法，而是在搜索阶梯上做运行时剪枝”，指标是 runtime 与 QoR 的平衡。
- 不要说“模型已经训练完成”；按当前进度表述为“采样与部署通路已打通，模型训练/评估推进中”。

---

## Slide 18. 总结

### 页面内容

**三句话总结**

1. resub 是“用网络中已有节点 + 少量新节点重新实现当前节点”的局部重构算子。
2. 它在 cut 内做位并行仿真，按 `Quit → Divs0 → Divs1 → Divs12/Divs2 → Divs3` 的阶梯搜索，收益 = `|MFFC| - 新增节点数`。
3. 默认保持级数、严格正收益；通过 `-K/-N/-M/-F/-l` 控制搜索范围与接受条件，实际 flow 用 K 从小到大的多轮阶梯。

**适用场景**

- AIG 上存在重汇聚/功能重复，想在不改变功能的前提下减面积。
- 作为 rewrite/refactor 之间的补充 pass。
- 需要在不引入 SAT/BDD 开销的前提下做局部等价替换。

**不适用/注意事项**

- 不能处理非 AIG 网络；大 K 很贵；单遍贪心不保证全局最优。
- 面积优先但可接受加深时，才考虑 `-l`。
- 深层搜索是 ML 剪枝的天然切入点。

### 讲解要点

- 收尾回到“一句话”：re-substitute，用别的节点重写当前节点。
- 给听众留一个决策清单：先 K8/N1，再看 K9/K12/N2，最后才考虑 N3/K16。
- Q&A 常见问题：为什么不用 SAT？为什么 gain 和实际节点数不一致？为什么 `-N 2` 没有 Divs3？

---

# 附录 A：代码地图

| 功能 | 文件 / 函数 | 行号（当前基线） |
|---|---|---|
| 命令入口 | `Abc_CommandResubstitute`，`src/base/abci/abc.c` | 8728 |
| 网络级主流程 | `Abc_NtkResubstitute`，`src/base/abci/abcResub.c` | 72 |
| resub manager 创建/销毁 | `Abc_ManResubStart/Stop`，`abcResub.c` | 254 / 308 |
| 统计打印 | `Abc_ManResubPrint`，`abcResub.c` | 336 |
| divisor 收集 | `Abc_ManResubCollectDivs`，`abcResub.c` | 406 |
| 仿真 | `Abc_ManResubSimulate`，`abcResub.c` | 579 |
| 常量/直连替换建图 | `Abc_ManResubQuit0/1/21/2/3`，`abcResub.c` | 636 / 660 / 691 / 732 / 777 |
| unate/binate 分类 | `Abc_ManResubDivsS`，`abcResub.c` | 848 |
| 两文字项 | `Abc_ManResubDivsD`，`abcResub.c` | 924 |
| 各级搜索 | `Abc_ManResubQuit/Divs0/Divs1/Divs12/Divs2/Divs3`，`abcResub.c` | 1046 / 1077 / 1107 / 1211 / 1419 / 1597 |
| 单个 cut 的评估 | `Abc_ManResubEval`，`abcResub.c` | 1877 |
| cut 计算 | `Abc_NodeFindCut`，`src/base/abci/abcReconv.c` | 256 |
| MFFC 计算 | `Abc_NodeMffcInside`，`src/base/abc/abcRefs.c` | 351 |
| ODC 计算 | `Abc_NtkDontCareAlloc/Compute`，`src/base/abci/abcOdc.c` | 163 / 1042 |
| 建图 + 替换 | `Dec_GraphToNetwork` / `Dec_GraphUpdateNetwork`，`src/bool/dec/decAbc.c` | — / 240 |
| Gia 版本 | `Gia_ManResub2`，`src/aig/gia/giaResub.c` | — |
| Dar 版本 | `Dar_ManResub`，`src/opt/dar/darResub.c` | — |
| ML 采样/部署 | `Abc_NtkResubSample` / `Abc_NtkResubApply`，`src/base/abci/abcResubMl.c` | 816 / 603 |

---

# 附录 B：一个 cut 的完整伪代码

```c
Dec_Graph_t * ResubEval(root, leaves, N, fUpdateLevel) {
    Required = fUpdateLevel ? RequiredLevel(root) : INF;

    // 1. 局部区域
    nMffc = MffcInside(root, leaves);
    if (!CollectDivs(root, leaves, Required))
        return NULL;                       // divisor 溢出
    Simulate(divs);                        // 2^K 模式，位并行
    NormalizePhase(divs, root);

    // 2. 免费替换
    if (RootIsConstant(root)) return ConstGraph(root.phase);
    if (RootEqualsDivisor(root)) return LiteralGraph(divisor);

    if (N == 0 || nMffc == 1)
        return NULL;

    // 3. 单节点模式
    DivsS(Required);                       // unate/binate 分桶
    if (Divs1(Required)) return graph;     // d0 | d1 / d0 & d1
    if (N == 1 || nMffc == 2)
        return NULL;

    // 4. 双节点模式
    if (Divs12(Required)) return graph;    // d0|d1|d2 / d0&d1&d2
    DivsD(Required);                       // 两文字蕴含/蕴含项对
    if (Divs2(Required)) return graph;     // d0|(d1&d2) / d0&(d1|d2)
    if (N == 2 || nMffc == 3)
        return NULL;

    // 5. 三节点模式（仅 -N 3）
    if (Divs3(Required)) return graph;     // (d0 op d1) | (d2 op d3)
    return NULL;
}
```

---

# 附录 C：verbose 输出字段对照

`resub -v` 的输出（`Abc_ManResubPrint`）：

| 输出字段 | 内部计数器 | 对应阶段 |
|---|---|---|
| Used constants | `nUsedNodeC` | `Quit`（常量） |
| Used replacements | `nUsedNode0` | `Divs0`（直连 divisor） |
| Used single ORs | `nUsedNode1Or` | `Divs1`，`d0 \| d1` |
| Used single ANDs | `nUsedNode1And` | `Divs1`，`d0 & d1` |
| Used double ORs | `nUsedNode2Or` | `Divs12`，`d0 \| d1 \| d2` |
| Used double ANDs | `nUsedNode2And` | `Divs12`，`d0 & d1 & d2` |
| Used OR-AND | `nUsedNode2OrAnd` | `Divs2`，`d0 \| (d1 & d2)` |
| Used AND-OR | `nUsedNode2AndOr` | `Divs2`，`d0 & (d1 \| d2)` |
| Used OR-2ANDs | `nUsedNode3OrAnd` | `Divs3`，`(d0 & d1) \| (d2 & d3)` 类 |
| Used AND-2ORs | `nUsedNode3AndOr` | `Divs3` 的对称分支（当前源码中注释掉） |
| TOTAL | 以上之和 | **命中次数**，不是节省节点数 |
| Total leaves | `nTotalLeaves` | 所有 cut 的叶数之和 |
| Total divisors | `nTotalDivs` | 所有 cut 的 divisor 数之和 |
| Gain | `nNodesBeg - nNodesEnd` | 实际 AIG 节点数差（含百分比） |
| Cuts / Resub / Div / Mffc / Sim / 0 / S / 1 / 12 / D / 2 / 3 / Truth / AIG / TOTAL | 分阶段计时 | 见 `Abc_ManRes_t` 的 `time*` 字段 |

---

# 附录 D：术语表

| 英文 | 中文 | 说明 |
|---|---|---|
| AIG | 与反图 | 节点为 2 输入 AND，边可反相 |
| cut | 割 / 截断 | 把 root 的 TFI 截断的叶集合 |
| MFFC | 最大无扇出锥 | 替换 root 后会变成死节点的局部子图 |
| divisor | 除子 / 可用节点 | 能用于表达 root 的节点 |
| literal | 文字 | 一个 divisor 或其反相 |
| unate | 单边的 | 与 root 有包含关系（蕴含/被蕴含） |
| binate | 双边的 | 与 root 无单边包含关系 |
| ODC | 可观测性无关项 | 外部不可观测的模式集合 |
| care set | 关注集 | 替换必须匹配的模式集合 |
| strash | 结构哈希 | 把逻辑网络转成共享的 AIG |
| level / required level | 逻辑级数 / 要求级数 | 时序约束下的深度上限 |

---

# 附录 E：PPT 排版与讲稿建议

**页数分配（约 35 分钟）**

| 部分 | 页码 | 时间 |
|---|---|---|
| 开场 + 一句话 + 对比 | 1–2 | 4 min |
| 定义 + 例子 + 命令 | 3–5 | 6 min |
| 总流程 + 网络级 + divisor | 6–8 | 7 min |
| 仿真 + ODC | 9–10 | 4 min |
| 搜索阶梯 + unate 分类（重点） | 11–12 | 8 min |
| 接受/更新 + 复杂度 + 实测 | 13–15 | 6 min |
| 局限 + 扩展 + 总结 | 16–18 | 4 min |

**建议配图**

1. Slide 4：AIG 局部图（root、MFFC 阴影、cut 虚线、divisor 高亮）。
2. Slide 6：两张流程图（网络级 / cut 级），用不同颜色区分“搜索”和“应用”。
3. Slide 11：阶梯图，横轴“新增节点数 0→3”，纵轴“搜索成本”，每级标注模式。
4. Slide 14：K 与 `W` 的柱状图（8/128/2048），强调指数增长。
5. Slide 15：gain vs runtime 的散点/柱状图（三组参数），标注“边际收益递减”。

**讲稿节奏建议**

- 开场不要先讲代码；先用“现有积木重新拼”的比喻建立直觉，再给公式。
- 搜索阶梯是全场重点：先讲“为什么从 0 个新节点开始”，再讲每一级的模式和收益，最后讲提前退出。
- 复杂度页不要逐项念公式，只强调两件事：`2^K` 和 `U^3`。
- 实测页先给结论（K16 比 K12 贵 18 倍只多 4% 收益），再给表格。
- Q&A 预留时间给“为什么不用 SAT”“gain 为什么和实际不一致”“N=2 为什么没有 Divs3”。

**可直接用于封面的副标题**

> 从 cut、MFFC、divisor 到搜索阶梯：ABC 如何用仿真在 AIG 上做局部重替换
