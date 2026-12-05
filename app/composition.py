"""逐 lead 生成整段编排的行序列。"""

from __future__ import annotations

from .methods import PLAIN, Method
from .ringing import Row, apply_places, is_permutation, rounds


def gen_lead(lead_head: Row, method: Method, call: str = PLAIN) -> tuple[list[Row], Row]:
    """从 lead head 出发生成一个 lead。

    返回 (rows, next_lead_head):
    - rows 为该 lead 产生的新排 (不含进入时的 lead head 本身),
      长度 = method.lead_length; 最后一排即 lead end,
      同时也是下一个 lead 的 lead head。
    - next_lead_head 等于 rows[-1], 方便链式调用。
    """
    n = method.stage
    if not is_permutation(lead_head, n):
        raise ValueError(f"lead head {lead_head} 不是 {n} 铃的合法排列")
    row = lead_head
    out: list[Row] = []
    final_place = method.call_place(call)
    for idx, places in enumerate(method.lead_notation):
        if idx == method.lead_length - 1:
            places = final_place
        row = apply_places(row, places)
        out.append(row)
    return out, row


def compose(method: Method, calls: list[str]) -> dict:
    """按叫法序列展开整段编排。

    返回 dict:
      rows: 全部行, 含起始 rounds 与每个 lead 的所有行
      lead_heads: 每个 lead 进入时的行 (第一个是 rounds)
      lead_ends: 每个 lead 的 lead end
      changes: change 总数
      closes: 最后一排是否回到 rounds
    """
    n = method.stage
    head = rounds(n)
    all_rows: list[Row] = [head]
    lead_heads: list[Row] = []
    lead_ends: list[Row] = []
    for call in calls:
        lead_heads.append(head)
        lead_rows, head = gen_lead(head, method, call)
        all_rows.extend(lead_rows)
        lead_ends.append(head)
    return {
        "rows": all_rows,
        "lead_heads": lead_heads,
        "lead_ends": lead_ends,
        "changes": len(all_rows) - 1,
        "closes": head == rounds(n),
    }
