"""变奏鸣钟编排工具 —— 核心域模型。

钟序(row)用 1..n 的元组表示，例如 ``(1, 2, 3, 4, 5)`` 是起始顺序 rounds。
相邻两行之间的一次"变化"(change / transition) 用一个位置映射 ``m`` 表示：
新行第 i 个位置上的钟 = 旧行第 ``m[i]`` 个位置上的钟，即
``new[i] = old[m[i]]``。

合法变化是若干个互不相交的相邻位置交换 + 不动的"位"(place)，
对应 place notation（位记法）：写出所有保持不动的位置号，
其余位置按连续段两两配对交换。例如 5 钟的 ``3`` 表示第 3 位不动，
(1,2) 与 (4,5) 交换。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

BellRow = tuple[int, ...]
TransitionMap = tuple[int, ...]

# place notation 里 10/11/12 的常见写法
_LETTER_PLACE = {"0": 10, "E": 11, "e": 11, "T": 12, "t": 12, "A": 11, "a": 11}


def rounds(n: int) -> BellRow:
    """起始顺序（rounds）：(1, 2, ..., n)，1 号是高音领奏钟(treble)。"""
    return tuple(range(1, n + 1))


def parse_change(token: str, n: int) -> TransitionMap:
    """把一个 place notation 记号解析成位置映射。

    记号中的字符是"保持不动"的位置（1 基）；其余位置按极大连续段
    两两配对做相邻交换。若某个未定位连续段长度为奇数，说明该记号
    不是合法的鸣钟变化（钟不能一次移动超过一个位置），抛出 ValueError。
    """
    if token is None:
        raise ValueError("empty change token")
    raw = token.strip().replace(" ", "")
    if raw in ("-", "x", "X", "*"):
        places: set[int] = set()
    else:
        places = set()
        for ch in raw:
            if ch.isdigit():
                d = int(ch)
                if d == 0:
                    d = 10
                places.add(d - 1)
            elif ch in _LETTER_PLACE:
                places.add(_LETTER_PLACE[ch] - 1)
            elif ch in ".·":
                # 单个记号内不应出现分隔点；容忍
                continue
            else:
                raise ValueError(f"无法识别的 place notation 字符: {ch!r} in {token!r}")

    for p in places:
        if not (0 <= p < n):
            raise ValueError(f"记号 {token!r} 中的位置 {p + 1} 超出 {n} 钟范围")

    m = list(range(n))
    i = 0
    while i < n:
        if i in places:
            i += 1
            continue
        j = i
        while j < n and j not in places:
            j += 1
        run = list(range(i, j))
        if len(run) % 2 == 1:
            raise ValueError(
                f"非法变化 {token!r}（{n} 钟）：未定位段 {[p + 1 for p in run]} 长度为奇数，"
                f"无法全部做相邻交换"
            )
        for k in range(0, len(run), 2):
            a, b = run[k], run[k + 1]
            m[a], m[b] = b, a
        i = j
    return tuple(m)


def parse_notation(notation: Sequence[str] | str, n: int) -> list[TransitionMap]:
    """解析一串变化记号（列表或用空格/点分隔的字符串）。"""
    if isinstance(notation, str):
        tokens = [t for t in notation.replace(".", " ").split() if t]
    else:
        tokens = list(notation)
    return [parse_change(t, n) for t in tokens]


def apply_transition(row: BellRow, m: TransitionMap) -> BellRow:
    """对一行施加一次变化。"""
    return tuple(row[m[i]] for i in range(len(row)))


def transition_from_swap_pairs(n: int, pairs: Iterable[tuple[int, int]]) -> TransitionMap:
    """直接由若干 0 基相邻位置对构造变化映射（供程序化生成方法用）。"""
    m = list(range(n))
    for a, b in pairs:
        if abs(a - b) != 1:
            raise ValueError(f"只能交换相邻位置: {a + 1},{b + 1}")
        if m[a] != a or m[b] != b:
            raise ValueError(f"交换对重叠或冲突: {(a, b)}")
        m[a], m[b] = b, a
    return tuple(m)


def token_from_map(m: TransitionMap) -> str:
    """由位置映射反推 place notation 记号（所有不动位置）。"""
    n = len(m)
    fixed = [i for i in range(n) if m[i] == i]
    return "".join(place_char(i + 1) for i in fixed) if fixed else "-"


def place_char(position_1based: int) -> str:
    """位置号 -> place notation 字符（10=0, 11=E, 12=T）。"""
    p = position_1based
    if p == 10:
        return "0"
    if p == 11:
        return "E"
    if p == 12:
        return "T"
    return str(p)


def enumerate_change_tokens(n: int, include_identity: bool = False) -> list[str]:
    """枚举 n 钟所有合法变化记号（等价于枚举路径 P_n 上的所有相邻交换匹配）。"""
    tokens: list[str] = []

    def gen(k: int, pairs: list[tuple[int, int]]) -> None:
        if k >= n:
            m = list(range(n))
            for a, b in pairs:
                m[a], m[b] = b, a
            fixed = [i + 1 for i in range(n) if m[i] == i]
            tokens.append("".join(place_char(p) for p in fixed) if fixed else "-")
            return
        gen(k + 1, pairs)  # 位置 k 不动
        if k + 1 < n:      # 位置 k 与 k+1 交换
            gen(k + 2, pairs + [(k, k + 1)])

    gen(0, [])
    if not include_identity:
        ident = tuple(range(n))
        tokens = [t for t in tokens if parse_change(t, n) != ident]
    # 去重并按字符串排序，保证确定性
    return sorted(set(tokens))


def is_valid_change_map(m: TransitionMap) -> bool:
    """检查映射是否为合法变化：对合（自逆）且每个像差 ≤1（只做相邻交换/不动）。"""
    n = len(m)
    for i in range(n):
        j = m[i]
        if not (0 <= j < n) or m[j] != i:
            return False
        if abs(j - i) > 1:
            return False
    return True


def row_distance_to_rounds(row: BellRow) -> int:
    """行与 rounds 的汉明距离：不在本位的钟数（0 表示已回到起始顺序）。"""
    return sum(1 for i, bell in enumerate(row) if bell != i + 1)


def inversion_distance(row: BellRow) -> int:
    """逆序对数，可作为 permutation 接近 rounds 的更细粒度度量。"""
    inv = 0
    n = len(row)
    for i in range(n):
        for j in range(i + 1, n):
            if row[i] > row[j]:
                inv += 1
    return inv
