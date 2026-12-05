"""排列与 place notation 基础运算.

约定:
- 一排 (row) 用 int 元组表示, 铃编号 0..n-1, 0 = 高音领奏钟 (treble),
  n-1 = 低音大钟 (tenor)。rounds = (0, 1, ..., n-1)。
- place notation 用 frozenset[int] 表示: 在这些位置上的铃保持不动,
  其余位置的铃两两交换 (相邻对)。位置也从 0 开始编号,
  位置 i 表示一排中第 i 个位置。
"""

from __future__ import annotations

Row = tuple[int, ...]
Places = frozenset[int]


def rounds(n: int) -> Row:
    """起始排 rounds, 即 123...n。"""
    return tuple(range(n))


def apply_places(row: Row, places: Places) -> Row:
    """在一排上施加一次 place notation, 返回下一排。

    places 中的位置保持不动; 其余位置从左到右两两相邻交换。
    奇数 stage 下, 若扫描到最后只剩一个未配对位置 (例如 cross 记号
    在有 cover bell 时), 该位置的铃自然保持不动。
    """
    n = len(row)
    out = list(row)
    i = 0
    while i < n:
        if i in places:
            i += 1
            continue
        if i + 1 >= n:
            # 奇数 stage 扫描到末尾只剩一个铃 (如 Doubles 的 cross):
            # 末位无配对, 该铃保持不动
            break
        if i + 1 in places:
            # 下一个位置被保留, 当前铃无法与之交换, 记号非法
            raise ValueError(f"非法 place notation {sorted(places)}: 位置 {i} 无法配对")
        out[i], out[i + 1] = out[i + 1], out[i]
        i += 2
    return tuple(out)


def parse_notation(token: str, stage: int | None = None) -> Places:
    """把记号解析为位置集合 (输入为 1 基位置)。

    支持 '1' / '12' / '1234' 等保留位记号; 'x' 或 '-' 表示 cross
    (相邻铃两两对调)。奇数 stage 下 cross 末位的 cover bell 无配对,
    自然保留, 因此传入 stage 时 x 会显式包含末位。
    """
    token = token.strip().lower()
    if token in ("x", "-", ""):
        if stage is not None and stage % 2 == 1:
            return frozenset({stage - 1})
        return frozenset()
    return frozenset(int(ch) - 1 for ch in token)


def expand_notation(shorthand: str) -> tuple[Places, ...]:
    """展开鸣钟界标准的对称 place notation 简写。

    规则 (如 '5.1.5.1.5-125'):
    - '.' 分隔记号; '-' 之后为非对称的后半段
    - 无前半 '-' 时, 整串对称: A B C 展开为 A B C B A
    - 有 '-' 时 (F-G): 展开为 F + reverse(F[:-1]) + G
      例 5.1.5.1.5-125 -> 5 1 5 1 5 | 5 1 5 1 | 125, 共 10 个
    """
    shorthand = shorthand.strip()
    if "-" in shorthand:
        front, back = shorthand.split("-", 1)
        front_tokens = front.split(".")
        back_tokens = back.split(".")
        tokens = front_tokens + front_tokens[-2::-1] + back_tokens
    else:
        core = shorthand.split(".")
        tokens = core + core[-2::-1]
    return tuple(parse_notation(t) for t in tokens)


def permute(row: Row, perm: Row) -> Row:
    """按给定排列重排: out[i] = row[perm[i]]。"""
    return tuple(row[i] for i in perm)


def position_of(row: Row, bell: int) -> int:
    """某口铃在这一排中的位置 (0 基)。"""
    return row.index(bell)


def row_to_string(row: Row) -> str:
    """转成 1 基显示字符串, 超过 9 铃时用空格分隔 (本工具最多 7 铃, 直接连写)。"""
    return "".join(str(b + 1) for b in row)


def string_to_row(text: str) -> Row:
    """把 '123456' 解析回 0 基元组。"""
    text = text.strip()
    return tuple(int(ch) - 1 for ch in text)


def is_permutation(row: Row, n: int) -> bool:
    """校验是否为 0..n-1 的一个排列 (每口铃恰好出现一次)。"""
    return len(row) == n and sorted(row) == list(range(n))
