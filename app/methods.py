"""方法表: 先收录最常见的 Plain Bob 家族三种方法。

一个 lead (领段) 由一串 place notation 构成; lead 长度 (changes 数)
等于记号个数。叫法 (call) 在 lead end 生效: 用 bob/single 的记号替换
plain lead 的最后一个记号, 其余记号不变。
"""

from __future__ import annotations

from dataclasses import dataclass

from .ringing import Places, parse_notation

# 叫法符号
PLAIN = "P"
BOB = "B"
SINGLE = "S"
CALLS = (PLAIN, BOB, SINGLE)


@dataclass(frozen=True)
class Method:
    key: str
    name: str
    stage: int  # 钟数
    lead_notation: tuple[Places, ...]  # 一个完整 plain lead 的记号序列
    bob_place: Places  # bob 时替换最后一个记号
    single_place: Places
    description: str
    plain_course_leads: int  # plain course 包含的 lead 数

    @property
    def lead_length(self) -> int:
        """一个 lead 的 change 数。"""
        return len(self.lead_notation)

    @property
    def plain_course_changes(self) -> int:
        return self.lead_length * self.plain_course_leads

    def call_place(self, call: str) -> Places:
        if call == PLAIN:
            return self.lead_notation[-1]
        if call == BOB:
            return self.bob_place
        if call == SINGLE:
            return self.single_place
        raise ValueError(f"未知叫法: {call!r}, 仅支持 {CALLS}")


def _notation(stage: int, tokens: list[str]) -> tuple[Places, ...]:
    return tuple(parse_notation(t, stage) for t in tokens)


# Plain Bob 家族的 plain course 长度均为 (stage - 1) 个 lead:
# Doubles 4 lead=40, Minor 5 lead=60, Triples 6 lead=84 changes。
METHODS: dict[str, Method] = {
    "plain-bob-doubles": Method(
        key="plain-bob-doubles",
        name="Plain Bob Doubles",
        stage=5,
        # treble plain hunt (奇数 stage 的 x 保留末位 cover), lead end 125
        lead_notation=_notation(
            5, ["x", "1", "x", "1", "x", "1", "x", "1", "x", "125"]
        ),
        bob_place=parse_notation("145"),
        single_place=parse_notation("12345"),
        plain_course_leads=4,
        description="5 铃基础方法, plain course 40 changes; bob=145, single=12345",
    ),
    "plain-bob-minor": Method(
        key="plain-bob-minor",
        name="Plain Bob Minor",
        stage=6,
        # x 16 交替, lead end 12, 共 12 个 change
        lead_notation=_notation(
            6, ["x", "16", "x", "16", "x", "16", "x", "16", "x", "16", "x", "12"]
        ),
        bob_place=parse_notation("14"),
        single_place=parse_notation("1234"),
        plain_course_leads=5,
        description="6 铃基础方法, plain course 60 changes; bob=14, single=1234",
    ),
    "plain-bob-triples": Method(
        key="plain-bob-triples",
        name="Plain Bob Triples",
        stage=7,
        # treble plain hunt (x 保留末位 cover), lead end 127, 共 14 个 change
        lead_notation=_notation(
            7,
            [
                "x", "1", "x", "1", "x", "1", "x",
                "1", "x", "1", "x", "1", "x", "127",
            ],
        ),
        bob_place=parse_notation("147"),
        single_place=parse_notation("12347"),
        plain_course_leads=6,
        description="7 铃基础方法, plain course 84 changes; bob=147, single=12347",
    ),
}

DEFAULT_METHOD = "plain-bob-minor"


def get_method(key: str) -> Method:
    try:
        return METHODS[key]
    except KeyError:
        raise KeyError(f"未知方法 {key!r}, 可选: {', '.join(METHODS)}") from None


def method_summary() -> list[dict]:
    """供 API 输出的方法清单。"""
    return [
        {
            "key": m.key,
            "name": m.name,
            "stage": m.stage,
            "lead_length": m.lead_length,
            "plain_course_leads": m.plain_course_leads,
            "plain_course_changes": m.plain_course_changes,
            "description": m.description,
        }
        for m in METHODS.values()
    ]
