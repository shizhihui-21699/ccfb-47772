"""发现/校验方法位记法：穷举满足 '真 lead' 性质的循环词。"""
import sys
from itertools import product

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.model import rounds, parse_change, apply_transition

def usable_tokens(n):
    """所有非恒等的合法变化记号（每个对应路径图上的一个相邻交换匹配）。"""
    toks = []
    # 枚举匹配：用递归生成不相交相邻交换集合
    def gen(k, pairs):
        if k >= n:
            toks.append(pairs)
            return
        # k 是 0-based 位置；要么 k 不动，要么 (k,k+1) 交换
        gen(k + 1, pairs)
        if k + 1 < n:
            gen(k + 2, pairs + [(k, k + 1)])
    gen(0, [])
    out = []
    for pairs in toks:
        m = list(range(n))
        for a, b in pairs:
            m[a], m[b] = b, a
        fixed = "".join(str(i + 1) if i + 1 < 10 else ("0" if i + 1 == 10 else "E")
                        for i in range(n) if m[i] == i)
        tok = fixed if fixed else "-"
        out.append((tok, tuple(m), pairs))
    return out


def eval_word(n, word_tokens, verbose=False):
    maps = [parse_change(t, n) for t in word_tokens]
    r = rounds(n)
    rows = [r]
    for m in maps:
        r = apply_transition(r, m)
        if r in rows:  # 块内重复
            return None
        rows.append(r)
    # 块末领奏钟应在第 1 位
    if r[0] != 1:
        return None
    # 周期重复：从 rounds 沿循环词走，直到重复
    seen = {rounds(n): 0}
    cur = rounds(n)
    step = 0
    period = None
    repeat_row = None
    while step < n * n * 5 + 100:
        m = maps[step % len(maps)]
        cur = apply_transition(cur, m)
        step += 1
        if cur in seen:
            period = step
            repeat_row = cur
            break
        seen[cur] = step
    return {
        "end_row": r,
        "block_rows": len(rows),
        "period": period,
        "repeat_at": seen.get(repeat_row),
        "repeat_row": repeat_row,
        "distinct": len(seen),
    }


def discover_doubles():
    n = 5
    alpha = ["1", "3", "5"]  # Doubles Plain Bob 风格：每个变化恰好一个位
    memory = ["3", "1", "3", "1", "3", "5", "1", "5", "1", "5", "1", "3"]
    hits = []
    total = 0
    for word in product(alpha, repeat=12):
        total += 1
        if word[-1] == word[0]:
            continue  # 接缝处连续相同变化必取消
        info = eval_word(n, list(word))
        if info is None:
            continue
        # 理想：周期回到 rounds，周期是 12 的倍数且 <= 120
        if info["repeat_row"] == rounds(n) and info["period"] % 12 == 0 and info["period"] <= 120:
            # 与记忆串的相似度（编辑距离/最长公共子序列）
            hits.append((word, info))
    print(f"Doubles: scanned {total} words, {len(hits)} true cyclic leads closing to rounds "
          f"with period multiple of 12 (<=120)")
    # 按与记忆串的 LCS 排序
    def lcs(a, b):
        dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
        for i, x in enumerate(a):
            for j, y in enumerate(b):
                dp[i + 1][j + 1] = max(dp[i][j + 1], dp[i + 1][j],
                                       dp[i][j] + (1 if x == y else 0))
        return dp[-1][-1]
    hits.sort(key=lambda wi: -lcs(wi[0], memory))
    for word, info in hits[:12]:
        print("  ", ".".join(word), "period=", info["period"], "end=", info["end_row"],
              "lcs_vs_memory=", lcs(word, memory))
    return hits


if __name__ == "__main__":
    toks = usable_tokens(5)
    print("n=5 usable changes:")
    for tok, m, pairs in toks:
        print(f"  token={tok:>5} map={m} swaps={[(a+1,b+1) for a,b in pairs]}")
    discover_doubles()
