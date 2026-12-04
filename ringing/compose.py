"""编排构建与真实性证明。

核心约定（鸣钟界通用）：
* 显示的第 0 行是起始 rounds；一次变化产生下一行。
* 一段能"回到起始顺序"的编排，其最后一行也是 rounds —— 这是闭环，
  不算重复行。因此"任意两行不重复"在数学上精确化为：
  **所有变化行 ``rows[1:]``（共 S 行）两两不同**，且末行等于 rounds。
* 每一步还必须是合法变化：只包含不动位与互不相交的相邻交换
  （每只钟一次最多移动一个位置）。

:func:`verify_composition` 返回结构化证明（含 SHA-256 证书），
前端据此展示"已证明为真 / 存在重复"的证据。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from .model import (
    BellRow,
    apply_transition,
    inversion_distance,
    is_valid_change_map,
    parse_change,
    rounds,
    row_distance_to_rounds,
    token_from_map,
)
from .methods import Method


@dataclass(frozen=True)
class CallEvent:
    """一次插入的叫法。``pos`` 是变化步序号（0 基）：

    第 ``pos`` 步（从第 ``pos`` 行到第 ``pos+1`` 行）使用该叫法的
    替换变化；``type`` 为 ``bob`` / ``single``。
    """

    pos: int
    type: str

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CallEvent":
        return cls(pos=int(d["pos"]), type=str(d["type"]))


@dataclass
class StepInfo:
    step: int
    token: str
    call: str | None          # None=标准方法步；"bob"/"single"=叫法替换；"plain"=显式平原
    row_before: BellRow
    row_after: BellRow
    legal: bool


def calls_to_map(calls: Iterable[CallEvent | dict[str, Any]]) -> dict[int, str]:
    out: dict[int, str] = {}
    for c in calls:
        if isinstance(c, CallEvent):
            out[c.pos] = c.type
        else:
            out[int(c["pos"])] = str(c["type"])
    return out


def build_composition(
    method: Method,
    steps: int,
    calls: Iterable[CallEvent | dict[str, Any]] = (),
) -> tuple[list[BellRow], list[StepInfo]]:
    """按方法调度与叫法展开 ``steps`` 步，返回 (行序列, 每步信息)。

    行序列长度为 ``steps + 1``（含起始 rounds）。
    """
    if steps < 0:
        raise ValueError("steps 不能为负")
    call_at = calls_to_map(calls)
    rows: list[BellRow] = [rounds(method.bells)]
    infos: list[StepInfo] = []
    r = rows[0]
    for i in range(steps):
        ct = call_at.get(i)
        token = method.token_at(i, ct)
        m = parse_change(token, method.bells)
        r_after = apply_transition(r, m)
        legal = is_valid_change_map(m)
        infos.append(StepInfo(
            step=i, token=token, call=ct,
            row_before=r, row_after=r_after, legal=legal,
        ))
        rows.append(r_after)
        r = r_after
    return rows, infos


def _relative_map(a: BellRow, b: BellRow) -> tuple[int, ...] | None:
    """从行 a 到行 b 的位置映射 m（b[i] = a[m[i]]）；标签不一致时返回 None。"""
    pos = {bell: i for i, bell in enumerate(a)}
    try:
        return tuple(pos[bell] for bell in b)
    except KeyError:
        return None


def verify_composition(
    rows: Sequence[BellRow | Sequence[int]],
    n: int,
    step_tokens: Sequence[str] | None = None,
) -> dict[str, Any]:
    """对一段行序列做完整真实性证明，返回可直接 JSON 序列化的证明字典。"""
    norm: list[BellRow] = [tuple(int(x) for x in row) for row in rows]  # type: ignore[arg-type]
    expected = set(range(1, n + 1))

    # ---- 检查 1：每一行都是 1..n 的排列 ----
    row_valid: list[bool] = []
    for row in norm:
        row_valid.append(len(row) == n and set(row) == expected)
    rows_well_formed = all(row_valid)

    # ---- 检查 2：变化行 rows[1:] 两两不重复（核心证明）----
    change_index: dict[BellRow, list[int]] = {}
    for step_idx, row in enumerate(norm[1:], start=1):
        change_index.setdefault(row, []).append(step_idx)
    duplicate_groups = [
        {"row": list(row), "step_indices": indices}
        for row, indices in change_index.items()
        if len(indices) > 1
    ]
    duplicate_groups.sort(key=lambda g: g["step_indices"][0])
    change_count = max(0, len(norm) - 1)
    unique_changes = len(change_index)
    no_duplicate_changes = not duplicate_groups

    # 同时给出"含首尾"的原始重复视图，便于 UI 解释闭环
    full_index: dict[BellRow, list[int]] = {}
    for display_idx, row in enumerate(norm):
        full_index.setdefault(row, []).append(display_idx)
    endpoint_rounds = norm and norm[0] == rounds(n) and norm[-1] == rounds(n)

    # ---- 检查 3：相邻步都是合法鸣钟变化 ----
    transition_reports: list[dict[str, Any]] = []
    all_legal = rows_well_formed
    for i in range(len(norm) - 1):
        m = _relative_map(norm[i], norm[i + 1])
        if m is None:
            legal = False
            token = None
        else:
            legal = is_valid_change_map(m)
            token = token_from_map(m)
        if not legal:
            all_legal = False
        reported_token = step_tokens[i] if step_tokens and i < len(step_tokens) else token
        transition_reports.append({
            "step": i,
            "token": reported_token,
            "derived_token": token,
            "legal": legal,
        })

    # ---- 检查 4：是否回到起始顺序 ----
    final_row = norm[-1] if norm else ()
    closed = bool(norm and norm[-1] == rounds(n))
    closure_hamming = row_distance_to_rounds(final_row) if rows_well_formed else n
    closure_inversions = inversion_distance(final_row) if rows_well_formed else -1

    # ---- 证书：行序列规范化哈希 ----
    canon = json.dumps([list(r) for r in norm], separators=(",", ":"), ensure_ascii=False)
    certificate = hashlib.sha256(canon.encode("utf-8")).hexdigest()

    is_true = (
        rows_well_formed
        and all_legal
        and no_duplicate_changes
    )

    checks = [        {
            "id": "well_formed",
            "name": f"每行都是 {n} 只钟的合法排列",
            "passed": rows_well_formed,
            "detail": f"{sum(row_valid)}/{len(norm)} 行合法",
        },
        {
            "id": "uniqueness",
            "name": "所有变化行两两不重复（编排为真的核心条件）",
            "passed": no_duplicate_changes,
            "detail": (
                f"{change_count} 个变化行中去重后 {unique_changes} 行；"
                + ("无重复" if no_duplicate_changes
                   else f"{len(duplicate_groups)} 组重复："
                        + "；".join(f"第{g['step_indices']}步 {g['row']}" for g in duplicate_groups[:5]))
            ),
        },
        {
            "id": "transitions",
            "name": "每一步都是合法变化（仅相邻交换/定位）",
            "passed": all_legal,
            "detail": f"{sum(1 for t in transition_reports if t['legal'])}/{len(transition_reports)} 步合法",
        },
        {
            "id": "closure",
            "name": "结尾回到起始顺序 rounds",
            "passed": closed,
            "detail": ("末行 = " + "".join(map(str, final_row))) if closed
                       else (f"末行 {list(final_row)}，距 rounds 有 {closure_hamming} 个钟不在本位"
                             f"（逆序对 {closure_inversions}）"),
        },
    ]

    return {
        "is_true": is_true,
        "closed": closed,
        "endpoint_rounds_convention": endpoint_rounds,
        "row_count": len(norm),
        "change_count": change_count,
        "unique_changes": unique_changes,
        "duplicate_groups": duplicate_groups,
        "closure": {
            "final_row": list(final_row),
            "hamming": closure_hamming,
            "inversions": closure_inversions,
        },
        "transitions": transition_reports,
        "checks": checks,
        "certificate": certificate,
        "certificate_short": certificate[:16],
        "summary": _summary_text(is_true, closed, change_count, unique_changes,
                                 duplicate_groups, closure_hamming,
                                 rows_well_formed, all_legal),
    }


def _summary_text(is_true: bool, closed: bool, change_count: int, unique: int,
                 dup_groups: list[dict[str, Any]], ham: int,
                 rows_well_formed: bool = True, all_legal: bool = True) -> str:
    if is_true and closed:
        return (f"证明通过：{change_count} 个变化行两两不同（{unique} 个唯一行），"
                f"全部相邻变化合法，且末行回到 rounds —— 这是一段真且闭合的编排。")
    if is_true and not closed:
        return (f"真实性通过：{change_count} 个变化行两两不同且变化合法；"
                f"但末行尚未回到 rounds（{ham} 个钟不在本位），可作为候选继续搜索。")
    problems = []
    if dup_groups:
        problems.append(f"发现 {len(dup_groups)} 组重复行（编排不真）")
    if not rows_well_formed:
        problems.append("存在不是 1..n 排列的行")
    if not all_legal:
        problems.append("存在非相邻交换的非法变化")
    if not problems:
        problems.append("未通过完整性检查")
    return "证明未通过：" + "；".join(problems) + "。"
