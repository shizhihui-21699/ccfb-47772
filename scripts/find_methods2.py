"""第二轮：周期分布、6 钟搜索、通用 Plain Hunt 生成器验证、叫法闭合实验。"""
import sys
from collections import Counter
from itertools import product

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.model import rounds, parse_change, apply_transition


def cycle_stats(n, word):
    maps = [parse_change(t, n) for t in word]
    r = rounds(n)
    rows = [r]
    for m in maps:
        r = apply_transition(r, m)
        if r in rows:
            return None
        rows.append(r)
    if r[0] != 1:
        return None
    seen = {rounds(n): 0}
    cur = rounds(n)
    step = 0
    while step < n * n * 20 + 200:
        cur = apply_transition(cur, maps[step % len(maps)])
        step += 1
        if cur in seen:
            return {"period": step, "first": seen[cur], "is_rounds": cur == rounds(n),
                    "distinct": len(seen), "end": r}
        seen[cur] = step
    return {"period": None}


# ---------- 1. Doubles 周期分布 ----------
n = 5
alpha = ["1", "3", "5"]
dist = Counter()
best_per_period = {}
memory = ["3", "1", "3", "1", "3", "5", "1", "5", "1", "5", "1", "3"]

def lcs(a, b):
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            dp[i + 1][j + 1] = max(dp[i][j + 1], dp[i + 1][j], dp[i][j] + (x == y))
    return dp[-1][-1]

for word in product(alpha, repeat=12):
    if word[-1] == word[0]:
        continue
    st = cycle_stats(n, list(word))
    if not st or not st["is_rounds"]:
        continue
    dist[st["period"]] += 1
    key = st["period"]
    score = lcs(word, memory)
    if key not in best_per_period or score > best_per_period[key][0]:
        best_per_period[key] = (score, word, st)

print("Doubles period distribution (words closing to rounds):", dict(sorted(dist.items())))
for period in sorted(best_per_period):
    score, word, st = best_per_period[period]
    print(f"  period={period:>4} count={dist[period]:>4} bestLCS={score} word={'.'.join(word)} end={st['end']}")

# ---------- 2. 通用 Plain Hunt 生成器 ----------
def plain_hunt_word(n):
    """按 '领奏钟出去再回来 + 两端转身' 的经典 Plain Hunt 结构生成记号词。"""
    swaps_seq = []  # 每步是若干 s_k (0-based 边 k 表示位置 k,k+1 交换)
    #  outbound: s_1..s_{n-1} (1-based 边号 k)
    for k in range(1, n):
        swaps_seq.append([k])
    # 远端转身
    if n % 2 == 1:
        # 位置 n 定位；1..n-1 两两配对: s_1,s_3,...,s_{n-2}
        turn = list(range(1, n - 1, 2))  # 1,3,...,n-2 (n=5 -> 1,3)
        swaps_seq.append(turn)
        # 回程: s_{n-1}, s_{n-2},...,s_1
        for k in range(n - 1, 0, -1):
            swaps_seq.append([k])
        # 领端定位: 位置1; 2..n 配对: s_2,s_4,...,s_{n-1}
        swaps_seq.append(list(range(2, n, 2)))
    else:
        # 偶数 n：远端 dodge，含 s_{n-1}，前缀 1..n-2 配对 s_1,s_3,...,s_{n-3}
        turn = list(range(1, n - 2, 2)) + [n - 1]  # n=6: range(1,4,2)=[1,3] +[5]
        swaps_seq.append(sorted(turn))
        # 回程: 铃1 从 n-1 回到 1: s_{n-2},...,s_1
        for k in range(n - 2, 0, -1):
            swaps_seq.append([k])
        # 领端 dodge: 含 s_1，后缀 2..n 中... 构造与远端对称: s_1 + 配对 s_3?
        lead = [1] + list(range(3, n - 1, 2))  # n=6: [1] + range(3,5,2)=[3] -> [1,3]
        swaps_seq.append(sorted(lead))
    # 转成 token
    word = []
    for swaps in swaps_seq:
        m = list(range(n))
        for k in swaps:  # k 是 1-based 边
            a, b = k - 1, k
            m[a], m[b] = b, a
        fixed = []
        for i in range(n):
            if m[i] == i:
                p = i + 1
                fixed.append("0" if p == 10 else ("E" if p == 11 else ("T" if p == 12 else str(p))))
        word.append("".join(fixed) if fixed else "-")
    return word

print("\nPlain Hunt generator validation:")
for n in range(3, 11):
    w = plain_hunt_word(n)
    try:
        st = cycle_stats(n, w)
        print(f"n={n:>2} len={len(w):>2} word={'.'.join(w)}")
        print(f"      stats={st}")
    except Exception as e:
        print(f"n={n} ERROR {e}")
