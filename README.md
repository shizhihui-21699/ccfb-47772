# 变奏鸣钟编排工具 (Change-Ringing Composition Tool)

教堂鸣钟协会用的变奏鸣钟（change ringing）编排工具：选定钟数和方法后插入叫法，
页面逐行显示各钟顺序、可试听，并由后端证明整段编排为真（任意两行不重复），
还能在指定 lead 数范围内自动搜索能回到起始顺序（rounds）的叫法组合。

纯 Python 标准库后端 + 原生 JS 前端，**零第三方依赖**。

## 快速开始

```bash
python3 -m app.server --port 8000
# 浏览器打开 http://127.0.0.1:8000
```

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## 功能

### 后端 (`app/`)
- `ringing.py` — 排列与 place notation 运算。支持 `x`/`-`（cross）、`1`/`12`/`1234`
  等保留位记号，以及 `5.1.5.1.5-125` 这类鸣钟界标准对称简写的展开
  （`expand_notation`）。奇数 stage 的 cross 自动保留末位 cover bell。
- `methods.py` — 方法表，收录三种最常见的 Plain Bob：
  | 方法 | 钟数 | plain course | bob | single |
  |---|---|---|---|---|
  | Plain Bob Doubles | 5 | 40 changes (4 lead) | 145 | 12345 |
  | Plain Bob Minor | 6 | 60 changes (5 lead) | 14 | 1234 |
  | Plain Bob Triples | 7 | 84 changes (6 lead) | 147 | 12347 |
- `composition.py` — 按叫法序列逐 lead 展开整段行序列。
- `proof.py` — **truth proof**：逐行检查，除首行与末行的 rounds 外任意两行不得重复；
  报告所有重复点（行号 + 排内容），而非只给布尔值。
- `music.py` — 结尾音组合（music）偏好：tenor cover、back 2/3、rounds 等预设
  与自定义通配模式（`X` 为通配），对候选末排打分排序。
- `search.py` — **叫法自动搜索**。以 lead 为步长 DFS 回溯，重复行即剪枝，
  回到 rounds 即闭合。硬约束不满足时第二轮放宽约束，返回按
  「距 rounds 差异 → 违规数 → 音乐得分 → 长度」排序的近邻候选。
- `server.py` — `http.server` 实现的 JSON API 与静态托管，带路径穿越防护。

### 硬约束（精确解必须全部满足）
- 领奏钟在被叫 lead end 不得位于禁用位置；
- 相邻非 plain 叫法的 lead 索引差必须 `> min_gap`；
- 可禁止同类叫法相邻（B-B / S-S）。

### 前端 (`static/`)
- 原生 JS，无框架；方法选择、P/B/S 叫法插入/撤销/清空、一键填 plain course；
- 逐行渲染每口铃的位置，标注 lead 边界、重复行、rounds；
- Web Audio 合成钟声（基频 + 非谐和泛音 + 指数衰减），可调速度试听整段；
- 搜索面板：lead 数范围、允许叫法、领奏钟、禁用位置、间隔、同类相邻、音乐偏好；
  精确解与近邻候选分色卡片展示，点击候选即载入编排区。

## HTTP API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/methods` | 方法清单 |
| GET | `/api/music?stage=6` | 某钟数的结尾音预设 |
| POST | `/api/compose` | `{method, calls:[P/B/S...]}` 展开 + truth proof |
| POST | `/api/search` | 自动搜索，参数见下 |

`/api/search` 请求体：

```json
{
  "method": "plain-bob-minor",
  "min_leads": 6,
  "max_leads": 8,
  "call_types": ["P", "B", "S"],
  "conductor_bell": 6,
  "forbidden_positions": [1, 2],
  "min_gap": 0,
  "allow_same_adjacent": true,
  "ending_patterns": ["XXXXX6", "XXXX56"]
}
```

返回 `found=true` 时给 `solutions`（精确闭合解）；`found=false` 时给
`near_misses`（含每条候选的违规说明 `violations` 与距 rounds 的差异
`rounds_distance`）。

## 记号约定
- 铃编号 1..n，1 = 高音领奏钟 treble，n = 低音大钟 tenor；内部以 0 基存储。
- 一排（row）是 1..n 的一个排列；起始排 rounds = `123...n`。
- place notation 中数字表示该位置的铃保持不动，其余相邻两两交换；
  `x` 表示 cross（全交换，奇数 stage 末位 cover 保留）。
