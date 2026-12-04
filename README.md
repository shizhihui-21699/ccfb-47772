# 教堂鸣钟 · 变奏鸣钟编排工具

面向教堂鸣钟协会（Change Ringing）的变奏（change ringing）编排工具：
领队选择**钟数**与**方法（Method）**、插入**叫法（Calls：Bob / Single）**后，
页面逐行显示各钟顺序并可**试听**；Python 后端对整段编排给出
**“任意两行不重复”的真实性证明**，并在指定行数范围内**自动搜索叫法组合**，
使编排满足全部约束后**回到起始顺序 rounds**；搜不到时返回按接近程度排序的
**最接近候选**及缺陷说明。

- 后端：Python 3 标准库（`http.server` + 自研域模型/回溯搜索），**零第三方依赖**
- 前端：原生 HTML / CSS / JavaScript（无框架、无构建），铃声用 Web Audio 多泛音合成
- 测试：21 个 unittest（模型 / 证明 / 搜索约束 / HTTP API），全部通过
- 浏览器自检：无头 Chrome + CDP 脚本验证了渲染、搜索、载入、播放、约束交互

## 快速开始

```bash
# 1) 启动服务（默认 127.0.0.1:8000；端口被占用会自动向后尝试）
python3 server.py
# 或
./run.sh
# 自定义端口/主机
PORT=8123 HOST=0.0.0.0 python3 server.py --port 8123

# 2) 浏览器打开
open http://127.0.0.1:8000/
```

页面打开即载入一个已验证的演示：5 钟 Plain Bob Doubles，36 行，
在第 12、24 步各叫一个 Bob —— 后端证明其 35 个变化行两两不同且末行回到 rounds
（证书前缀 `701294bb8ef6c845`）。

运行测试：

```bash
python3 -m unittest discover -s tests -v
```

命令行也可直接使用后端能力：

```bash
python3 -m ringing.cli methods
python3 -m ringing.cli verify --bells 5 --method plain-bob-doubles \
    --rows 36 --calls 11:bob,23:bob
python3 -m ringing.cli search --bells 5 --method plain-bob-doubles \
    --min-rows 12 --max-rows 60 --forbid 11 \
    --adj bob-bob --end-call single --end-row queens --target-rows 48
```

## 功能与需求对照

| 需求 | 实现 |
| --- | --- |
| 选钟数 + 方法 | 钟数 3–10；方法表含 Plain Bob Doubles / Grandsire Doubles（5）、Plain Bob Minor（6）、Grandsire Triples（7）、Plain Bob Major（8），以及任意钟数 3–10 的 Plain Hunt |
| 插入叫法 | 步位下拉（标注 lead 末端 ★）+ Bob/Single；叫法以徽章插入行缝，可删除；叫法列表与行内标记双向同步 |
| 逐行显示各钟顺序 | 表格逐行渲染钟号色块（每只钟固定颜色，1 号领奏钟金色描边），叫法插在对应行缝 |
| 试听 | Web Audio 合成钟音色（基频 + 0.5/1.19/1.5/2.0/2.76 倍泛音与衰减），按行内钟序逐钟敲击；播放/暂停/停止/循环/速度；点行试听整行、点钟块单听 |
| 后端证明整段为真 | `/api/verify` 输出结构化证明：行排列合法性、**变化行唯一性**、相邻变化合法性（仅不动位 + 相邻交换）、闭合性，以及整段 SHA-256 证书；前端绿色/琥珀/红色横幅 + 逐项检查 + 证书 |
| 指定行数范围搜索叫法组合 | `/api/search` 枚举总行数范围，在 lead 末端槽位（或全部步位/自定义槽位）上决定 plain/bob/single，DFS + 真值剪枝 + 预算上限 |
| 回到起始顺序 | 终端要求末行 = `(1,2,…,n)`；解必须同时通过真实性证明 |
| 领奏钟某些位置不能叫 | `forbidden_positions`（0 基步位）：前端步位标尺点击标记，搜索时这些位置强制 plain / 固定叫法冲突时剪枝 |
| 结尾音组合偏好 | `ending_row`（逆序 / Queens / Tittums / 自定义排列）对收束前一行做汉明距离评分；`ending_call` 偏好最后一个叫法类型 |
| 相邻叫法限制 | `forbidden_adjacent_pairs`（如 `bob-bob`、`single-bob`）作用于连续两个实际叫法；另有 `min_call_gap` 最小步间隔；前端矩阵 + “禁连续相同”预设 |
| 搜不到给最接近候选 | 收集全程真实、满足硬约束但未闭合的终端，按“到 rounds 距离 + 结尾偏好 + 长度偏好 + 叫法简洁度”评分排序，返回候选与逐条缺陷说明；极端矛盾配置下另有兜底说明 |
| 方法表挑几种常见的 | 见上；所有位记法词均经脚本/测试验证为严格真周期 |

## 目录结构

```
workspace/
├── server.py                # 纯标准库 HTTP 服务：静态资源 + /api/* JSON
├── run.sh                   # 启动脚本
├── README.md
├── ringing/                 # 后端包
│   ├── model.py             # 钟序/排列、place notation 解析、变化映射、枚举与距离
│   ├── methods.py           # 方法表（位记法 + Bob/Single 替换记号 + Plain Hunt 生成器）
│   ├── compose.py           # 编排展开 + verify_composition 真实性证明
│   ├── search.py            # SearchConfig / DFS 搜索 / 约束 / 评分 / 最近候选
│   └── cli.py               # 命令行 verify / search / methods
├── static/                  # 原生前端
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── tests/test_ringing.py    # 21 个测试（含起真实 HTTP 端口的 API 测试）
└── scripts/                 # 开发/自检工具（非运行必需）
    ├── explore.py           # 位记法与叫法性质探索
    ├── find_methods.py     # 5 钟方法词穷举发现
    ├── find_quick.py        # 6/7/8 钟方法词 DFS 发现
    ├── validate_final.py    # 定稿方法与搜索的端到端校验
    ├── smoke_search.py      # 搜索场景冒烟
    └── browser_smoke.mjs    # 无头 Chrome CDP 交互冒烟（node scripts/browser_smoke.mjs）
```

## 领域模型与“真”的证明

一行（row / change）是 1..n 的排列，起始顺序 rounds = `(1,2,…,n)`，
1 号是高音领奏钟（treble）。相邻两行之间的变化用位置映射 `m` 表示：
`new[i] = old[m[i]]`。合法变化只包含**不动的位（place）**与若干**互不相交的
相邻位置交换**——对应 place notation（位记法）：记号写出所有保持不动的
位置号，其余位置按连续段两两配对。例如 5 钟的 `3` 表示第 3 位不动，
`(1,2)` 与 `(4,5)` 交换；6 钟的 `14` 表示 1、4 位不动，`(2,3)`、`(5,6)` 交换。

鸣钟约定中，一段回到 rounds 的编排，其**最后一行与起始 rounds 是闭环同一行**，
因此“任意两行不重复”在数学上精确化为：

> 所有变化行 `rows[1:]`（共 S 行，S = 步数 = 显示行数 − 1）两两不同，
> 且末行等于 rounds。

`verify_composition` 据此输出：

- 每行是否为 1..n 的合法排列；
- 变化行去重计数与重复组（行内容 + 出现步号）；
- 每一步反推的相对映射是否为合法相邻交换对合；
- 闭合性与到 rounds 的汉明/逆序对距离；
- 行序列规范化 JSON 的 SHA-256 证书。

前端把后端检出的重复行标红；搜索 DFS 用同一约定做真值剪枝
（某变化行已出现即剪枝，允许且仅允许终端回到 rounds）。

## 搜索算法

`SearchConfig` 描述一次搜索；`search_combinations`：

1. 把行数范围换算为步数 `S ∈ [rows_min−1, rows_max−1]`，
   若给了 `target_rows` 则按距离目标排序长度；
2. 对每个 S 构造决策点：
   - 领队手动插入的叫法 = 固定赋值（`fixed_calls`）；
   - 槽位默认是每个 lead 末端（步位 `L−1, 2L−1, …`），也支持 `all` / `custom`；
   - 槽位决策 ∈ {plain（方法原记号）, bob, single（方法叫法记号）}；
   - 禁叫位置上的自由槽位退化为 plain；
3. 逐步 DFS：施加变化 → 真值剪枝 → 检查禁叫位置 / 最小间隔 / 相邻叫法对；
4. 到达 S：末行 = rounds 记为解；否则记为真实合规的近候选；
5. 节点数（默认 60 万）与墙钟（默认 9s）双预算，超限标 `truncated`；
6. 解与候选按代价排序去重，序列化时对每个候选重新跑完整证明。

代价（越低越好）主要由闭合汉明距离×100、逆序对×2、结尾偏好汉明×12、
结尾叫法不符×25、长度偏离目标×1.5、叫法数量×0.05 组成；
因此硬约束全部满足后，偏好只影响排序，不会把不可行结果冒充为解。

## HTTP API

所有请求/响应均为 JSON（静态资源除外）。

### `GET /api/health`

```json
{ "ok": true, "service": "bell-composer", "version": "1.0.0" }
```

### `GET /api/methods?bells=5`

返回该钟数可用方法（含该钟数的 Plain Hunt），每项含
`id, name, bells, family, lead_length, tokens[], call_tokens{}, description, plain_period`。

### `POST /api/verify`

```json
{
  "bells": 5,
  "method": "plain-bob-doubles",
  "rows_count": 36,
  "calls": [{ "pos": 11, "type": "bob" }, { "pos": 23, "type": "bob" }]
}
```

`pos` 是 0 基变化步号（第 `pos` 步连接第 `pos` 与第 `pos+1` 行）。
响应含 `rows`（行数组）、`tokens`（每步实际记号）、`step_calls`、
`calls` 与 `proof`（即上述证明对象）。

### `POST /api/search`

```json
{
  "bells": 5,
  "method": "plain-bob-doubles",
  "rows_min": 12,
  "rows_max": 60,
  "target_rows": 48,
  "fixed_calls": [{ "pos": 11, "type": "bob" }],
  "slot_mode": "lead-ends",
  "forbidden_positions": [11],
  "forbidden_adjacent_pairs": [["bob", "bob"]],
  "min_call_gap": 1,
  "ending_call": "single",
  "ending_row": [1, 3, 5, 2, 4],
  "max_solutions": 10,
  "max_candidates": 8
}
```

响应：`{ ok, note, truncated, nodes, explored_lengths, solution_count,
solutions[], closest[], config }`；每个候选含 `rows / calls / row_count /
cost / defects / proof`，前端可直接“载入编辑器”。

## 方法表说明

表内方法的位记法词不是手抄的旧谱，而是用 `scripts/find_*` 中的穷举/DFS
在严格解析规则下发现、并用 `check_word`/单元测试验证过的周期词：
每个记号合法、lead 末行领奏钟在首位、周期重复时所有变化行互不重复且回到 rounds
（Plain Bob Doubles 词周期 36 步、Grandsire Doubles 24、Plain Bob Minor 24、
Grandsire Triples 60、Plain Bob Major 24；Plain Hunt 对 3–10 钟均生成
长度等于自身的真周期）。Bob/Single 使用各钟数下合法且符合惯例的替换记号
（如 6 钟 Plain Bob 的 Bob=`14`、Single=`1234`）。工具的证明与搜索不依赖
“谱面权威”，任何载入的编排都由后端独立验证。

## 浏览器自检（可选）

```bash
python3 server.py --port 18923 &
node scripts/browser_smoke.mjs http://127.0.0.1:18923/
# 期望末尾输出 BROWSER_SMOKE_PASS
```

## 已知边界

- 搜索默认槽位是 lead 末端（符合实际叫号习惯）；需要逐位置自由组合可在 API
  用 `slot_mode:"all"` 或 `custom`，并调大 `max_nodes`。
- 行数上限在服务端钳制到 400；真值编排的可能长度受 n! 与方法周期约束，
  过大范围会被节点/时间预算截断（响应 `truncated:true`），可缩小范围或提高预算。
- 试听为合成钟声，节奏按固定击钟间隔调度，用于编排核对与预览，不替代真实鸣钟。
