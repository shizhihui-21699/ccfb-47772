"""叫法组合自动搜索（回溯 + 真值剪枝 + 约束满足 + 最近候选排序）。

搜索空间
--------
在给定行数范围 [rows_min, rows_max] 内枚举总步数 S = 行数 - 1。
每个 S 上，在"叫法槽位"（默认每个 lead 末端，即步位 L-1, 2L-1, ...）
决定该步使用 ``plain``（方法原记号）/ ``bob`` / ``single`` 替换变化；
领队在编辑器里手动插入的叫法作为固定赋值；禁叫位置强制 plain；
相邻叫法限制与最小间隔在放置时检查。

剪枝与证明
----------
* 真值剪枝：按鸣钟约定，变化行 ``rows[1:]`` 必须两两不同
  （末行回到 rounds 是闭环，不计重复）；一旦某变化行出现过就剪枝。
* 约束剪枝：禁叫位置、相邻叫法对、最小间隔在违反时剪枝。
* 到达 S 且末行 == rounds 即为一个"真且闭合"的解。
* 未闭合但全程真实、满足约束的终端作为"最接近候选"，按到 rounds 的
  距离、结尾偏好、长度偏好综合打分排序。

预算
----
节点数与墙钟时间双上限，保证 HTTP 请求不会无限运行；超限时
结果带 ``truncated=True``。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from .compose import CallEvent, verify_composition
from .methods import Method, get_method
from .model import (
    BellRow,
    apply_transition,
    inversion_distance,
    rounds,
    row_distance_to_rounds,
)

PLAIN = "plain"
BASE = "base"
CALL_TYPES = ("bob", "single")
DECISION_TYPES = (PLAIN, "bob", "single")


@dataclass
class SearchConfig:
    bells: int
    method_id: str
    rows_min: int = 12
    rows_max: int = 48
    fixed_calls: list[CallEvent] = field(default_factory=list)
    slot_mode: str = "lead-ends"          # lead-ends | all | custom
    slot_positions: list[int] | None = None
    decision_types: tuple[str, ...] = DECISION_TYPES
    forbidden_positions: tuple[int, ...] = ()
    forbidden_adjacent_pairs: tuple[tuple[str, str], ...] = ()
    min_call_gap: int = 1
    ending_row: BellRow | None = None
    ending_offset: int = 1
    ending_call: str | None = None
    target_rows: int | None = None
    max_solutions: int = 10
    max_candidates: int = 8
    max_nodes: int = 600_000
    time_budget_s: float = 9.0

    @classmethod
    def from_payload(cls, p: dict[str, Any]) -> "SearchConfig":
        bells = int(p.get("bells", 5))
        rmin = int(p.get("rows_min", 12))
        rmax = int(p.get("rows_max", 48))
        # 安全钳制：避免恶意/误填的超大范围
        rmin = max(3, min(rmin, 400))
        rmax = max(rmin, min(rmax, 400))
        fixed = [CallEvent.from_dict(c) for c in p.get("fixed_calls", [])]
        fixed = [c for c in fixed if 0 <= c.pos < 400 and c.type in ("bob", "single")]
        fp = tuple(sorted({int(x) for x in p.get("forbidden_positions", [])}))
        pairs = tuple(
            (str(a), str(b))
            for a, b in p.get("forbidden_adjacent_pairs", [])
            if str(a) in CALL_TYPES and str(b) in CALL_TYPES
        )
        ending_row = None
        er = p.get("ending_row")
        if isinstance(er, (list, tuple)) and len(er) == bells:
            try:
                ending_row = tuple(int(x) for x in er)
                if sorted(ending_row) != list(range(1, bells + 1)):
                    ending_row = None
            except (TypeError, ValueError):
                ending_row = None
        target = p.get("target_rows")
        target_rows = int(target) if target else None
        if target_rows is not None:
            target_rows = max(3, min(target_rows, 400))
        dtypes = tuple(d for d in p.get("decision_types", DECISION_TYPES)
                       if d in DECISION_TYPES) or DECISION_TYPES
        slot_mode = str(p.get("slot_mode", "lead-ends"))
        if slot_mode not in ("lead-ends", "all", "custom"):
            slot_mode = "lead-ends"
        slot_positions = None
        if slot_mode == "custom" and isinstance(p.get("slot_positions"), list):
            slot_positions = sorted({int(x) for x in p["slot_positions"]
                                     if 0 <= int(x) < 400})
        return cls(
            bells=bells,
            method_id=str(p.get("method", p.get("method_id", "plain-bob-doubles"))),
            rows_min=rmin,
            rows_max=rmax,
            fixed_calls=fixed,
            slot_mode=slot_mode,
            slot_positions=slot_positions,
            decision_types=dtypes,
            forbidden_positions=fp,
            forbidden_adjacent_pairs=pairs,
            min_call_gap=max(1, int(p.get("min_call_gap", 1))),
            ending_row=ending_row,
            ending_offset=max(1, int(p.get("ending_offset", 1))),
            ending_call=p.get("ending_call") if p.get("ending_call") in ("bob", "single", PLAIN) else None,
            target_rows=target_rows,
            max_solutions=max(1, min(int(p.get("max_solutions", 10)), 30)),
            max_candidates=max(1, min(int(p.get("max_candidates", 8)), 30)),
            max_nodes=max(20_000, min(int(p.get("max_nodes", 600_000)), 4_000_000)),
            time_budget_s=max(1.0, min(float(p.get("time_budget_s", 9.0)), 30.0)),
        )


# ---------------------------------------------------------------------------
# 评分
# ---------------------------------------------------------------------------
def _cost(rec: dict[str, Any], cfg: SearchConfig) -> float:
    rows: list[BellRow] = rec["rows"]
    S = rec["steps"]
    final = rows[-1]
    ham = row_distance_to_rounds(final)
    inv = inversion_distance(final)
    cost = ham * 100.0 + inv * 2.0

    if cfg.ending_row is not None:
        idx = max(0, S - cfg.ending_offset)
        target = cfg.ending_row
        got = rows[idx] if idx < len(rows) else final
        end_h = sum(1 for a, b in zip(got, target) if a != b)
        cost += end_h * 12.0

    if cfg.ending_call is not None:
        last_type = rec["calls"][-1]["type"] if rec["calls"] else PLAIN
        want = cfg.ending_call
        if want == PLAIN:
            if last_type in CALL_TYPES:
                cost += 25.0
        elif last_type != want:
            cost += 25.0

    if cfg.target_rows is not None:
        cost += abs(len(rows) - cfg.target_rows) * 1.5

    # 偏好使用更少的叫法（在同等条件下更简洁），权重很小
    cost += len(rec["calls"]) * 0.05
    return cost


def _defects(rec: dict[str, Any], cfg: SearchConfig) -> list[str]:
    out: list[str] = []
    final = rec["rows"][-1]
    ham = row_distance_to_rounds(final)
    if ham != 0:
        out.append(f"未回到起始顺序：末行 {list(final)}，{ham} 只钟不在本位")
    if cfg.ending_row is not None:
        S = rec["steps"]
        idx = max(0, S - cfg.ending_offset)
        got = rec["rows"][idx]
        eh = sum(1 for a, b in zip(got, cfg.ending_row) if a != b)
        if eh:
            out.append(f"结尾偏好行（倒数第 {cfg.ending_offset} 行）{list(got)} "
                       f"与期望 {list(cfg.ending_row)} 有 {eh} 个位置不同")
    if cfg.ending_call is not None:
        last_type = rec["calls"][-1]["type"] if rec["calls"] else PLAIN
        if last_type != cfg.ending_call:
            label = {"bob": "Bob", "single": "Single", PLAIN: "平原"}.get(last_type, last_type)
            out.append(f"最后一个叫法为 {label}，不符合结尾叫法偏好 "
                       f"{cfg.ending_call}")
    return out


# ---------------------------------------------------------------------------
# 主搜索
# ---------------------------------------------------------------------------
@dataclass
class _Budget:
    nodes: int = 0
    start: float = field(default_factory=time.monotonic)
    truncated: bool = False

    def tick(self, cfg: SearchConfig) -> bool:
        """返回是否应停止。"""
        self.nodes += 1
        if self.nodes >= cfg.max_nodes:
            self.truncated = True
            return True
        if self.nodes % 20_000 == 0 and time.monotonic() - self.start > cfg.time_budget_s:
            self.truncated = True
            return True
        return False


def _slot_positions_for_S(method: Method, S: int, cfg: SearchConfig) -> list[int]:
    L = method.lead_length
    if cfg.slot_mode == "lead-ends":
        return [p for p in range(L - 1, S, L)]
    if cfg.slot_mode == "all":
        return list(range(S))
    return [p for p in (cfg.slot_positions or []) if p < S]


def search_one_length(
    method: Method,
    S: int,
    cfg: SearchConfig,
    budget: _Budget,
    sol_pool: list[dict[str, Any]],
    near_pool: list[dict[str, Any]],
) -> None:
    n = method.bells
    slot_set = set(_slot_positions_for_S(method, S, cfg))
    fixed_map = {c.pos: c.type for c in cfg.fixed_calls if c.pos < S}

    # 配置冲突：固定叫法落在禁叫位置
    config_conflict = any(p in cfg.forbidden_positions for p in fixed_map)

    # 每一步的候选决策键
    options: list[tuple[str, ...]] = []
    for i in range(S):
        if i in fixed_map:
            options.append((fixed_map[i],))
        elif i in slot_set:
            if i in cfg.forbidden_positions:
                options.append((PLAIN,))
            else:
                options.append(tuple(d for d in cfg.decision_types))
        else:
            options.append((BASE,))

    def transition_map(i: int, decision: str) -> BellRow:
        if decision in (BASE, PLAIN):
            return method.maps[i % method.lead_length]
        return method.call_map(decision)

    def dfs(
        step: int,
        row: BellRow,
        seen_changes: set[BellRow],
        rows: list[BellRow],
        calls: list[dict[str, Any]],
        last_call_pos: int | None,
        last_call_type: str | None,
    ) -> None:
        if budget.tick(cfg):
            return
        if step == S:
            closed = row == rounds(n)
            rec = {
                "steps": S,
                "rows": tuple(rows),
                "calls": list(calls),
                "closed": closed,
                "length_rows": S + 1,
            }
            rec["cost"] = _cost(rec, cfg)
            if closed:
                sol_pool.append(rec)
                if len(sol_pool) > cfg.max_solutions * 6:
                    sol_pool.sort(key=lambda r: r["cost"])
                    del sol_pool[cfg.max_solutions * 3:]
            else:
                near_pool.append(rec)
                if len(near_pool) > 120:
                    near_pool.sort(key=lambda r: r["cost"])
                    del near_pool[80:]
            return

        for decision in options[step]:
            # 硬约束：叫法相关
            is_call = decision in CALL_TYPES
            if is_call:
                if step in cfg.forbidden_positions:
                    continue
                if last_call_pos is not None and step - last_call_pos < cfg.min_call_gap:
                    continue
                if last_call_type is not None and (last_call_type, decision) in cfg.forbidden_adjacent_pairs:
                    continue

            m = transition_map(step, decision)
            nxt = apply_transition(row, m)

            # 真值剪枝：变化行不可重复（末行闭环除外，由终端闭合判定处理；
            # 这里 seen 只收已完成的变化行，若在中途撞上说明重复）
            if nxt in seen_changes:
                continue

            seen_changes.add(nxt)
            rows.append(nxt)
            new_calls = calls
            new_last_pos = last_call_pos
            new_last_type = last_call_type
            if is_call:
                new_calls = calls + [{"pos": step, "type": decision}]
                new_last_pos = step
                new_last_type = decision
            dfs(step + 1, nxt, seen_changes, rows, new_calls,
                new_last_pos, new_last_type)
            rows.pop()
            seen_changes.discard(nxt)
            if budget.truncated:
                return

    if config_conflict:
        # 固定叫法与禁叫位置矛盾：仍跑一遍以收集候选，但严格解不存在于该 S
        # （DFS 内禁叫检查会剪掉固定叫法分支）。
        pass
    dfs(0, rounds(n), set(), [rounds(n)], [], None, None)


def _serialize_candidate(rec: dict[str, Any], cfg: SearchConfig, method: Method) -> dict[str, Any]:
    rows = [list(r) for r in rec["rows"]]
    tokens: list[str] = []
    call_map = {c["pos"]: c["type"] for c in rec["calls"]}
    for i in range(rec["steps"]):
        ct = call_map.get(i)
        tokens.append(method.token_at(i, ct))
    proof = verify_composition(rows, cfg.bells, step_tokens=tokens)
    return {
        "rows": rows,
        "calls": rec["calls"],
        "row_count": rec["length_rows"],
        "steps": rec["steps"],
        "closed": rec["closed"],
        "cost": round(rec["cost"], 3),
        "defects": _defects(rec, cfg),
        "proof": proof,
    }


def search_combinations(cfg: SearchConfig) -> dict[str, Any]:
    method = get_method(cfg.method_id, cfg.bells)
    s_lo = max(1, cfg.rows_min - 1)
    s_hi = min(cfg.rows_max - 1, cfg.bells * cfg.bells * 2 + 40)  # 真值编排行数有上界意义

    # 长度枚举顺序：若指定 target_rows，从最接近 target 的 S 开始向外
    lengths = list(range(s_lo, s_hi + 1))
    if cfg.target_rows:
        target_S = cfg.target_rows - 1
        lengths.sort(key=lambda s: (abs(s - target_S), s))

    budget = _Budget()
    sol_pool: list[dict[str, Any]] = []
    near_pool: list[dict[str, Any]] = []
    explored_lengths: list[int] = []

    for S in lengths:
        if budget.truncated:
            break
        # 固定叫法必须都在该长度范围内
        if any(c.pos >= S for c in cfg.fixed_calls):
            continue
        explored_lengths.append(S)
        search_one_length(method, S, cfg, budget, sol_pool, near_pool)

    # 排序并去重（同一行序列可能由不同决策键产生？不会，决策由调用决定；
    # 但 plain 与 base 在非槽位…槽位 plain 与 base 映射相同且 calls 不同：
    # 槽位选 plain 不进 calls，故等价；按行序列去重保险）
    def dedupe(recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen_rows: set[tuple[BellRow, ...]] = set()
        out = []
        for r in sorted(recs, key=lambda x: x["cost"]):
            key = r["rows"]
            if key in seen_rows:
                continue
            seen_rows.add(key)
            out.append(r)
        return out

    solutions_raw = dedupe(sol_pool)[: cfg.max_solutions]
    # 最近候选：优先未闭合但代价最低的真实合规终端；若没有任何终端
    # （极端约束），退化为按长度最小的全平原路径——通常 near_pool 非空。
    closest_raw = dedupe(near_pool)
    # 已闭合解也可作为"候选"展示，但 solutions 已单列；closest 只放未闭合
    closest_raw = [r for r in closest_raw if not r["closed"]][: cfg.max_candidates]

    solutions = [_serialize_candidate(r, cfg, method) for r in solutions_raw]
    closest = [_serialize_candidate(r, cfg, method) for r in closest_raw]

    found = len(solutions) > 0
    if found:
        note = (f"在 {len(explored_lengths)} 个候选长度、{budget.nodes} 个搜索节点内 "
                f"找到 {len(solutions)} 个满足全部约束的真且闭合编排。")
    elif closest:
        best = closest[0]
        note = (f"未找到同时满足全部约束并回到起始顺序的组合（已搜索 "
                f"{len(explored_lengths)} 个长度、{budget.nodes} 个节点"
                f"{'，达到预算上限' if budget.truncated else ''}）。"
                f"下面是最接近的候选：{best['proof']['summary']}")
    else:
        note = ("搜索未产生任何候选（可能是约束互相矛盾或范围过小）；"
                "请放宽禁叫/相邻限制或增大行数范围后重试。")

    return {
        "ok": True,
        "method": {
            "id": method.id,
            "name": method.name,
            "bells": method.bells,
            "lead_length": method.lead_length,
            "tokens": list(method.tokens),
            "call_tokens": dict(method.call_tokens),
            "description": method.description,
        },
        "bells": cfg.bells,
        "truncated": budget.truncated,
        "nodes": budget.nodes,
        "explored_lengths": explored_lengths,
        "solution_count": len(solutions),
        "solutions": solutions,
        "closest": closest,
        "note": note,
        "config": {
            "rows_min": cfg.rows_min,
            "rows_max": cfg.rows_max,
            "slot_mode": cfg.slot_mode,
            "forbidden_positions": list(cfg.forbidden_positions),
            "forbidden_adjacent_pairs": [list(p) for p in cfg.forbidden_adjacent_pairs],
            "min_call_gap": cfg.min_call_gap,
            "ending_call": cfg.ending_call,
            "ending_row": list(cfg.ending_row) if cfg.ending_row else None,
            "target_rows": cfg.target_rows,
        },
    }


def search_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    cfg = SearchConfig.from_payload(payload)
    return search_combinations(cfg)
