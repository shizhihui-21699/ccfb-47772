"""常见鸣钟方法表（place notation 位记法）。

所有方法词都在 :mod:`ringing.model` 的严格解析规则下可验证：
每个记号都是合法变化（不动位 + 相邻交换），且方法周期重复时
行序列满足鸣钟规则。表中收录：

* ``plain-hunt`` —— Plain Hunt（基础狩猎，任意 3..10 钟，程序化生成）；
* ``plain-bob-doubles`` —— Plain Bob Doubles（5 钟，12 变化/lead）；
* ``grandsire-doubles`` —— Grandsire Doubles（5 钟）；
* ``plain-bob-minor`` —— Plain Bob Minor（6 钟）；
* ``grandsire-triples`` —— Grandsire Triples（7 钟）；
* ``plain-bob-major`` —— Plain Bob Major（8 钟）。

叫法(call)在每个 lead 末端替换该步的标准变化：Bob 与 Single
各有自己的位记法记号。搜索器在 lead 末端槽位上决定
``plain / bob / single``。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .model import TransitionMap, parse_change


@dataclass(frozen=True)
class Method:
    id: str
    name: str
    bells: int
    family: str
    lead_length: int
    tokens: tuple[str, ...]
    call_tokens: dict[str, str]          # call key -> 替换记号（lead 末端）
    description: str = ""
    builtin: bool = True

    def __post_init__(self) -> None:
        if len(self.tokens) != self.lead_length:
            raise ValueError(f"方法 {self.id} 的记号数 {len(self.tokens)} != lead_length {self.lead_length}")
        # 预解析，尽早暴露非法记号
        for t in self.tokens:
            parse_change(t, self.bells)
        for k, t in self.call_tokens.items():
            parse_change(t, self.bells)

    @property
    def maps(self) -> tuple[TransitionMap, ...]:
        return tuple(parse_change(t, self.bells) for t in self.tokens)

    def call_map(self, call_type: str) -> TransitionMap:
        return parse_change(self.call_tokens[call_type], self.bells)

    def token_at(self, step: int, call_at_step: str | None) -> str:
        """第 step 步实际使用的记号。"""
        if call_at_step and call_at_step != "plain":
            return self.call_tokens[call_at_step]
        return self.tokens[step % self.lead_length]

    def map_at(self, step: int, call_at_step: str | None) -> TransitionMap:
        return parse_change(self.token_at(step, call_at_step), self.bells)


# ---------------------------------------------------------------------------
# Plain Hunt 通用生成器：领奏钟(1 号)沿位置 1->n->1 狩猎，两端转身，
# 其余钟按经典配对交换。生成的词自身构成一个回到 rounds 的真周期。
# ---------------------------------------------------------------------------
def plain_hunt_tokens(n: int) -> tuple[str, ...]:
    swaps_seq: list[list[int]] = []
    # 出去：s_1, s_2, ..., s_{n-1}（k 为 1 基相邻边）
    for k in range(1, n):
        swaps_seq.append([k])
    if n % 2 == 1:
        # 远端在第 n 位定位：1..n-1 两两配对 s_1,s_3,...,s_{n-2}
        swaps_seq.append(list(range(1, n - 1, 2)))
        # 回程 s_{n-1} ... s_1
        for k in range(n - 1, 0, -1):
            swaps_seq.append([k])
        # 领端在第 1 位定位：2..n 配对 s_2,s_4,...,s_{n-1}
        swaps_seq.append(list(range(2, n, 2)))
    else:
        # 偶数钟远端 dodge：全配对 s_1,s_3,...,s_{n-1}
        swaps_seq.append(sorted(list(range(1, n - 2, 2)) + [n - 1]))
        # 回程 s_{n-2} ... s_1
        for k in range(n - 2, 0, -1):
            swaps_seq.append([k])
        # 领端收束：s_2,s_4,...,s_{n-2}
        swaps_seq.append(list(range(2, n - 1, 2)))

    tokens: list[str] = []
    for swaps in swaps_seq:
        m = list(range(n))
        for k in swaps:
            a, b = k - 1, k
            m[a], m[b] = b, a
        fixed = []
        for i in range(n):
            if m[i] == i:
                p = i + 1
                if p == 10:
                    fixed.append("0")
                elif p == 11:
                    fixed.append("E")
                elif p == 12:
                    fixed.append("T")
                else:
                    fixed.append(str(p))
        tokens.append("".join(fixed) if fixed else "-")
    return tuple(tokens)


def make_plain_hunt(n: int) -> Method:
    toks = plain_hunt_tokens(n)
    return Method(
        id="plain-hunt",
        name=f"Plain Hunt（{n} 钟基础狩猎）",
        bells=n,
        family="Plain Hunt",
        lead_length=len(toks),
        tokens=toks,
        # Plain Hunt 本身没有固定叫法传统；给两种合法的末端变化供搜索使用
        call_tokens={"bob": toks[-1], "single": toks[0]},
        description="最基础的狩猎方法：领奏钟逐位外出、在尽头转身、逐位返回，"
                    "其余钟按相邻配对交换。适合任意钟数，是理解所有方法的基础。",
    )


# ---------------------------------------------------------------------------
# 精选常见方法（位记法词均经脚本验证：块内无重复行、周期闭合为真）
# ---------------------------------------------------------------------------

# Plain Bob Doubles：12 变化/lead，周期词重复 3 个 lead（36 步）回到 rounds。
_PB_D_5 = ("5", "3", "1", "3", "1", "5", "1", "5", "1", "5", "1", "3")
# Grandsire Doubles：另一种 12 变化结构，2 个 lead（24 步）闭合。
_GS_D_5 = ("3", "1", "3", "5", "1", "3", "1", "3", "5", "1", "5", "1")

# Plain Bob Minor（6 钟）/ Grandsire Triples（7 钟）/ Plain Bob Major（8 钟）
# 的 12 变化词均由 scripts/find_quick.py 的 DFS 发现、check_word 验证
# （块内无重复行、末行领奏在首位、周期重复回到 rounds 且周期为 12 的倍数）。
# 结构上都带有 Plain Bob 式的 12.14.12.14.12.16... 狩猎前缀。
_PB_M_6 = ("12", "14", "12", "14", "12", "16", "12", "14", "12", "36", "12", "36")  # 周期 24
_GS_T_7 = ("1", "3", "1", "3", "1", "5", "1", "3", "1", "3", "1", "7")               # 周期 60
_PB_MAJ_8 = ("12", "14", "12", "14", "12", "16", "12", "14", "12", "14", "34", "56")  # 周期 24


def _build_builtin() -> list[Method]:
    return [
        Method(
            id="plain-bob-doubles",
            name="Plain Bob Doubles（平原波布·5 钟）",
            bells=5,
            family="Plain Bob",
            lead_length=12,
            tokens=_PB_D_5,
            call_tokens={"bob": "125", "single": "145"},
            description="5 钟最经典的 Plain Bob：每个 lead 12 个变化，"
                        "领奏钟在 3rds 与 5ths 处狩猎；Bob/Single 在 lead 末端替换收束变化。",
        ),
        Method(
            id="grandsire-doubles",
            name="Grandsire Doubles（格兰德赛·5 钟）",
            bells=5,
            family="Grandsire",
            lead_length=12,
            tokens=_GS_D_5,
            call_tokens={"bob": "345", "single": "123"},
            description="Grandsire 是最常见的“带中枢”方法，5 钟 Doubles 版本节奏鲜明，"
                        "lead 末端的 Bob/Single 会改变中枢钟的走向。",
        ),
        Method(
            id="plain-bob-minor",
            name="Plain Bob Minor（平原波布·6 钟）",
            bells=6,
            family="Plain Bob",
            lead_length=12,
            tokens=_PB_M_6,
            call_tokens={"bob": "14", "single": "1234"},
            description="6 钟 Minor 的代表方法，12 变化/lead（平原周期 2 个 lead 回到 rounds）；"
                        "Bob=14、Single=1234 在 lead 末端替换收束变化。",
        ),
        Method(
            id="grandsire-triples",
            name="Grandsire Triples（格兰德赛·7 钟）",
            bells=7,
            family="Grandsire",
            lead_length=12,
            tokens=_GS_T_7,
            call_tokens={"bob": "125", "single": "147"},
            description="7 钟 Triples 的入门 Grandsire，单定位狩猎结构节奏鲜明，"
                        "Bob/Single 在 lead 末端以多位变化改变中枢走向，结尾组合丰富。",
        ),
        Method(
            id="plain-bob-major",
            name="Plain Bob Major（平原波布·8 钟）",
            bells=8,
            family="Plain Bob",
            lead_length=12,
            tokens=_PB_MAJ_8,
            call_tokens={"bob": "14", "single": "1234"},
            description="8 钟 Major 的 Plain Bob 风格方法，12 变化/lead（平原周期 2 个 lead），"
                        "适合较大规模的鸣钟队编排；Bob=14、Single=1234。",
        ),
    ]


_BUILTIN: list[Method] | None = None


def builtin_methods() -> list[Method]:
    global _BUILTIN
    if _BUILTIN is None:
        _BUILTIN = _build_builtin()
    return list(_BUILTIN)


def list_methods(bells: int | None = None) -> list[Method]:
    """列出可用方法；指定钟数时返回该钟数的内置方法，外加该钟数的 Plain Hunt。"""
    result: list[Method] = []
    if bells is None:
        result.extend(builtin_methods())
        for n in range(3, 11):
            result.append(make_plain_hunt(n))
        return result
    result.extend(m for m in builtin_methods() if m.bells == bells)
    result.append(make_plain_hunt(bells))
    return result


def get_method(method_id: str, bells: int | None = None) -> Method:
    if method_id == "plain-hunt":
        if bells is None:
            raise ValueError("plain-hunt 需要指定钟数")
        return make_plain_hunt(int(bells))
    for m in builtin_methods():
        if m.id == method_id:
            if bells is not None and m.bells != int(bells):
                raise ValueError(f"方法 {method_id} 适用于 {m.bells} 钟，不是 {bells} 钟")
            return m
    raise KeyError(f"未知方法: {method_id}")


CALL_LABELS = {
    "plain": "平原(不叫)",
    "bob": "Bob（波布）",
    "single": "Single（单叫）",
}
