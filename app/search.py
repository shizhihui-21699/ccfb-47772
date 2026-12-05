"""叫法自动搜索引擎。

策略: 以 lead 为步长做深度优先回溯。状态 = (当前 lead head, 已出现的行集合,
叫法历史)。每个 lead 依次尝试允许的叫法 (P/B/S), 通过 place notation 生成
下一 lead head; 出现重复行即剪枝 (由 truth 的定义), 回到 rounds 即闭合收解。

硬约束 (精确解必须全部满足):
- 领奏钟在被叫 lead end 的禁用位置 (conductor_bell / forbidden_positions)
- 相邻叫法限制: 两个非 plain 叫法的 lead 索引差必须 > min_gap,
  以及是否允许同类相邻 (allow_same_adjacent)

软偏好 (用于排序, 不剪枝): 结尾音组合模式得分。

精确解不存在时, 放宽硬约束再搜一轮, 按 "距 rounds 的差异 → 违规数 →
音乐得分 → 长度" 排序, 返回最接近的候选。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .composition import gen_lead
from .methods import CALLS, PLAIN, Method
from .music import score_row
from .ringing import Row, position_of, rounds

# 搜索节点预算 (每个 DFS 节点 = 尝试一个 lead)
DEFAULT_NODE_BUDGET = 400_000


@dataclass
class SearchParams:
    method: Method
    min_leads: int
    max_leads: int
    call_types: list[str] = field(default_factory=lambda: [PLAIN, "B", "S"])
    conductor_bell: int | None = None  # 0 基; None = tenor
    forbidden_positions: list[int] = field(default_factory=list)  # 0 基位置
    min_gap: int = 0  # 两个非 plain 叫法 lead 索引差须 > min_gap
    allow_same_adjacent: bool = True
    ending_patterns: list[str] = field(default_factory=list)
    node_budget: int = DEFAULT_NODE_BUDGET

    def __post_init__(self) -> None:
        n = self.method.stage
        if self.conductor_bell is None:
            self.conductor_bell = n - 1
        if not (0 <= self.conductor_bell < n):
            raise ValueError(f"领奏钟编号超出 0..{n - 1}")
        bad = [p for p in self.forbidden_positions if not (0 <= p < n)]
        if bad:
            raise ValueError(f"禁用位置超出 0..{n - 1}: {bad}")
        if self.min_leads < 1 or self.max_leads < self.min_leads:
            raise ValueError("非法 lead 数范围")
        unknown = [c for c in self.call_types if c not in CALLS]
        if unknown:
            raise ValueError(f"未知叫法: {unknown}")
        if not self.call_types:
            raise ValueError("至少允许一种叫法")


def _row_distance(a: Row, b: Row) -> int:
    """两排间不同位置的个数, 用于衡量候选与 rounds 的接近程度。"""
    return sum(1 for x, y in zip(a, b) if x != y)


def _check_call(
    call: str,
    lead_end: Row,
    depth: int,
    last_call_depth: int,
    last_non_plain: str | None,
    params: SearchParams,
) -> list[str]:
    """检查在 depth 处发出非 plain 叫法是否违反硬约束, 返回违规说明列表。"""
    if call == PLAIN:
        return []
    out: list[str] = []
    pos = position_of(lead_end, params.conductor_bell)  # type: ignore[arg-type]
    if pos in params.forbidden_positions:
        out.append(
            f"lead {depth + 1} 的 {call}: 领奏钟位于禁用位置 {pos + 1}"
        )
    if last_call_depth >= 0 and depth - last_call_depth <= params.min_gap:
        out.append(
            f"lead {depth + 1} 的 {call}: 与上一叫法间隔不足 "
            f"{params.min_gap + 1} 个 lead"
        )
    if not params.allow_same_adjacent and last_non_plain == call:
        out.append(f"lead {depth + 1} 的 {call}: 不允许同类叫法相邻")
    return out


def search(params: SearchParams) -> dict:
    """执行搜索, 返回精确解或近邻候选 (见模块 docstring)。"""
    method = params.method
    n = method.stage
    home = rounds(n)

    transition_cache: dict[tuple[Row, str], tuple[list[Row], Row]] = {}
    budget = params.node_budget

    def transition(head: Row, call: str) -> tuple[list[Row], Row]:
        key = (head, call)
        if key not in transition_cache:
            transition_cache[key] = gen_lead(head, method, call)
        return transition_cache[key]

    def near_rank(cand: dict) -> tuple:
        return (
            cand["rounds_distance"],
            cand["violation_count"],
            -cand["ending_score"],
            abs(cand["lead_count"] - (params.min_leads + params.max_leads) // 2),
            cand["lead_count"],
        )

    def make_record(calls: list[str], head: Row, depth: int,
                    violations: list[str], enforce_hard: bool) -> dict:
        score, hit = score_row(head, params.ending_patterns)
        return {
            "calls": list(calls),
            "lead_count": depth,
            "changes": depth * method.lead_length,
            "closes": head == home,
            "rounds_distance": _row_distance(head, home),
            "violation_count": 0 if enforce_hard else len(violations),
            "violations": [] if enforce_hard else list(violations),
            "ending_row": "".join(str(b + 1) for b in head),
            "ending_score": score,
            "ending_hit": hit,
        }

    def run_pass(enforce_hard: bool) -> dict:
        """跑一遍 DFS。enforce_hard=True 时硬约束剪枝, 否则记录违规。"""
        exact: list[dict] = []
        seen_exact: set[tuple[str, ...]] = set()
        near: list[dict] = []
        seen_near: set[tuple[str, ...]] = set()
        nodes = 0
        exhausted = True

        def remember_near(calls: list[str], head: Row,
                          violations: list[str], depth: int) -> None:
            sig = tuple(calls)
            if sig in seen_near:
                return
            seen_near.add(sig)
            near.append(make_record(calls, head, depth, violations, enforce_hard))
            near.sort(key=near_rank)
            if len(near) > 12:
                dropped = near.pop()
                seen_near.discard(tuple(dropped["calls"]))

        def dfs(
            head: Row,
            used_rows: frozenset[Row],
            calls: list[str],
            depth: int,
            last_call_depth: int,
            last_non_plain: str | None,
            violations: list[str],
        ) -> None:
            nonlocal nodes, exhausted
            if nodes >= budget:
                exhausted = False
                return
            nodes += 1

            if depth >= params.max_leads:
                remember_near(calls, head, violations, depth)
                return

            for call in params.call_types:
                if nodes >= budget:
                    exhausted = False
                    return

                lead_rows, next_head = transition(head, call)
                last_idx = len(lead_rows) - 1

                # truth 剪枝: 重复行即非法; 仅末排 rounds 闭合允许重现
                repeated = any(
                    r in used_rows and not (r == home and i == last_idx)
                    for i, r in enumerate(lead_rows)
                )
                if repeated:
                    continue

                new_viol = _check_call(
                    call, next_head, depth, last_call_depth,
                    last_non_plain, params,
                )
                if enforce_hard and new_viol:
                    continue

                next_calls = calls + [call]
                next_viol = violations + new_viol
                next_depth = depth + 1

                if next_head == home:
                    if next_depth < params.min_leads:
                        continue
                    sig = tuple(next_calls)
                    if sig in seen_exact:
                        continue
                    seen_exact.add(sig)
                    exact.append(
                        make_record(next_calls, next_head, next_depth,
                                    next_viol, enforce_hard)
                    )
                    continue  # 回到 rounds 后再延伸必然重复

                next_last = last_call_depth
                next_non_plain = last_non_plain
                if call != PLAIN:
                    next_last = depth
                    next_non_plain = call

                dfs(
                    next_head,
                    used_rows | frozenset(lead_rows),
                    next_calls,
                    next_depth,
                    next_last,
                    next_non_plain,
                    next_viol,
                )

                if enforce_hard and len(exact) >= 20 and nodes >= budget // 4:
                    return

        dfs(home, frozenset({home}), [], 0, -1, None, [])
        return {
            "exact": exact,
            "near": near,
            "nodes": nodes,
            "exhausted": exhausted,
        }

    # 第一阶段: 硬约束生效, 求精确解
    first = run_pass(True)
    exact = first["exact"]

    # 第二阶段: 无精确解时放宽硬约束, 收集近邻候选
    if exact:
        near: list[dict] = []
        nodes = first["nodes"]
        exhausted = first["exhausted"]
    else:
        second = run_pass(False)
        near = second["near"]
        nodes = second["nodes"]
        exhausted = second["exhausted"]

    exact.sort(key=lambda c: (-c["ending_score"], c["lead_count"], c["calls"]))
    return {
        "method": method.key,
        "stage": n,
        "lead_length": method.lead_length,
        "found": bool(exact),
        "exhausted": exhausted,
        "nodes_explored": nodes,
        "solutions": exact,
        "near_misses": near,
    }
