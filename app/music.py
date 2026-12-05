"""结尾音组合 (music) 偏好。

鸣钟传统里把结尾带特定模式的排视为 "music"。这里提供常见预设
(后段连续、tenor 居尾等) 以及自定义后缀/前缀/整排匹配,
并给候选的 lead end / 末排打分, 供搜索引擎排序与近邻候选使用。
"""

from __future__ import annotations

from .ringing import Row, row_to_string, string_to_row


def ending_presets(stage: int) -> dict[str, list[str]]:
    """生成该钟数下的常见结尾预设, 全部为 1 基字符串。"""
    n = stage
    # 后段 k 口铃按 rounds 顺序收尾, 如 6 铃的 XXXX56, XXX456
    back = {
        f"back {k}": "X" * (n - k) + "".join(str(b) for b in range(n - k + 1, n + 1))
        for k in range(2, min(4, n) + 1)
    }
    # tenor 始终在最后 (cover), 如 6 铃的 XXXXX6
    cover = {"tenor cover": "X" * (n - 1) + str(n)}
    # 整排 rounds 本身
    full = {"rounds": "".join(str(b) for b in range(1, n + 1))}
    return {**cover, **back, **full}


def _match_pattern(row: Row, pattern: str) -> bool:
    """模式中 'x' 为通配, 其余字符为 1 基铃号, 按位置精确匹配。"""
    if len(pattern) != len(row):
        return False
    for bell, ch in zip(row, pattern):
        if ch == "x" or ch == "X":
            continue
        if bell != int(ch) - 1:
            return False
    return True


def score_row(row: Row, patterns: list[str]) -> tuple[int, str | None]:
    """按偏好模式给一排打分。

    精确整排匹配 (无通配) 得 3 分; 后缀模式得 2 分; 其余模式得 1 分。
    返回 (最高分, 命中的模式); 无命中返回 (0, None)。
    取多个模式中的最高分, 这样用户勾选多个预设时偏好可叠加排序。
    """
    best = 0
    hit: str | None = None
    for pattern in patterns:
        if not pattern:
            continue
        if "x" not in pattern.lower():
            matched = row_to_string(row) == pattern
            weight = 3
        else:
            matched = _match_pattern(row, pattern)
            # 通配符全部位于开头 (形如 XXXX56) 即后缀模式
            wild = len(pattern) - len(pattern.lstrip("xX"))
            is_suffix = wild > 0 and "x" not in pattern[wild:].lower()
            weight = 2 if is_suffix else 1
        if matched and weight > best:
            best, hit = weight, pattern
    return best, hit


def normalize_pattern(text: str, stage: int) -> str:
    """校验并规范化用户输入的自定义模式, 非法时抛 ValueError。"""
    text = text.strip().upper()
    if len(text) != stage:
        raise ValueError(f"模式长度须为 {stage}, 收到 {len(text)!r}")
    allowed = set("X") | {str(i) for i in range(1, stage + 1)}
    if any(ch not in allowed for ch in text):
        raise ValueError(f"模式只能含 X(通配) 与 1..{stage}")
    # 用一次真实匹配校验排列合法性 (具体铃号不得重复)
    concrete = [ch for ch in text if ch != "X"]
    if len(concrete) != len(set(concrete)):
        raise ValueError("模式中的铃号重复")
    return text


def parse_row(text: str, stage: int) -> Row:
    """解析用户指定的目标整排, 非法时抛 ValueError。"""
    row = string_to_row(text)
    if sorted(row) != list(range(stage)):
        raise ValueError(f"不是 {stage} 铃的合法排列: {text!r}")
    return row
