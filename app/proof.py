"""真伪证明 (truth proof)。

一段编排为真 (true) 当且仅当除起始 rounds 与结尾 rounds 的预期重复外,
任意两行不重复。本模块逐行检查并报告所有重复点, 而不只是给出布尔值。
"""

from __future__ import annotations

from .ringing import Row, row_to_string, rounds


def prove(rows: list[Row], stage: int) -> dict:
    """对完整行序列做 truth proof。

    返回:
      true: 是否为真
      changes: change 数 (行数 - 1)
      unique_rows: 不同行的数量
      duplicates: 每条重复记录 {row, first_at, again_at} (行号 0 基)
      closes: 末行是否为 rounds
      expected_rounds_repeat: 末行 rounds 与首行重复属预期, 不计为假
    """
    if not rows:
        raise ValueError("空编排无法证明")
    seen: dict[Row, int] = {}
    duplicates: list[dict] = []
    for idx, row in enumerate(rows):
        if row in seen:
            # 结尾回到 rounds 是唯一允许的重复
            if idx == len(rows) - 1 and row == rounds(stage) and seen[row] == 0:
                continue
            duplicates.append(
                {
                    "row": row_to_string(row),
                    "first_at": seen[row],
                    "again_at": idx,
                }
            )
        else:
            seen[row] = idx
    return {
        "true": not duplicates,
        "changes": len(rows) - 1,
        "unique_rows": len(seen),
        "duplicates": duplicates,
        "closes": rows[-1] == rounds(stage),
        "expected_rounds_repeat": rows[-1] == rounds(stage),
    }
