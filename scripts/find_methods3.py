"""第三轮：修正闭环判断；验证 Plain Hunt 生成器；DFS 发现 6/7/8 钟方法词。"""
import sys
import time

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.model import rounds, parse_change, apply_transition, enumerate_change_tokens


def check_word(n, word, want_cycle_multiple=True):
    """返回 dict：块内是否真、末行领奏位置、周期闭合信息。"""
    maps = [parse_change(t, n) for t in word]
    r = rounds(n)
    seen_rows = {r: 0}
    for i, m in enumerate(maps):
        r = apply_transition(r, m)
        if r in seen_rows:
            # 词末恰好回到 rounds 视为闭合，不算块内重复
            if i == len(maps) - 1 and r == rounds(n):
                break
            return {"ok_block": False, "dup_step": i + 1}
        seen_rows[r] = i + 1
    block_end = r
    treble_lead = block_end[0] == 1
    # 周期循环
    seen = {rounds(n): 0}
    cur = rounds(n)
    step = 0
    period = None
    first_repeat_rounds = False
    cap = n * n * 30 + 300
    while step < cap:
        cur = apply_transition(cur, maps[step % len(maps)])
        step += 1
        if cur in seen:
            period = step
            first_repeat_rounds = (cur == rounds(n))
            break
        seen[cur] = step
    return {
        "ok_block": True,
        "treble_lead": treble_lead,
        "block_end": block_end,
        "period": period,
        "closes_rounds": first_repeat_rounds,
        "cycle_distinct": len(seen),
    }


def plain_hunt_word(n):
    swaps_seq = []
    for k in range(1, n):
        swaps_seq.append([k])
    if n % 2 == 1:
        swaps_seq.append(list(range(1, n - 1, 2)))          # 远端定位 n
        for k in range(n - 1, 0, -1):
            swaps_seq.append([k])
        swaps_seq.append(list(range(2, n, 2)))              # 领端定位 1
    else:
        swaps_seq.append(sorted(list(range(1, n - 2, 2)) + [n - 1]))  # 远端全配对 dodge
        for k in range(n - 2, 0, -1):
            swaps_seq.append([k])
        swaps_seq.append(list(range(2, n - 1, 2)))          # 领端: s2,s4,...
    word = []
    for swaps in swaps_seq:
        m = list(range(n))
        for k in swaps:
            a, b = k - 1, k
            m[a], m[b] = b, a
        fixed = []
        for i in range(n):
            if m[i] == i:
                p = i + 1
                fixed.append("0" if p == 10 else ("E" if p == 11 else ("T" if p == 12 else str(p))))
        word.append("".join(fixed) if fixed else "-")
    return word


print("== Plain Hunt generator (fixed check) ==")
for n in range(3, 11):
    w = plain_hunt_word(n)
    st = check_word(n, w)
    print(f"n={n:>2} len={len(w):>2} ok_block={st.get('ok_block')} treble_lead={st.get('treble_lead')} "
          f"period={st.get('period')} closes={st.get('closes_rounds')} distinct={st.get('cycle_distinct')}")
    if not st.get("ok_block") or not st.get("closes_rounds"):
        print("   word:", ".".join(w), "dup:", st.get("dup_step"))


def dfs_discover(n, alphabet, length, node_cap=3_000_000, time_cap=200, label=""):
    """DFS 找 length 步循环词：块内无重复、末行领奏在首位、周期回到 rounds 且周期是 length 倍数。"""
    t0 = time.time()
    amaps = [(t, parse_change(t, n)) for t in alphabet]
    results = []
    nodes = 0
    word = []
    # 状态：当前行 + 已见行集合（块内）
    def dfs(cur, seen, depth, prev_tok):
        nonlocal nodes
        nodes += 1
        if nodes % 200000 == 0 and time.time() - t0 > time_cap:
            return True  # 超时中止
        if depth == length:
            if cur[0] != 1:
                return False
            st = check_word(n, word)
            if (st.get("ok_block") and st.get("closes_rounds") and st.get("period")
                    and st["period"] % length == 0 and length <= st["period"] <= length * 12):
                results.append((list(word), st))
            return False
        for tok, m in amaps:
            if tok == prev_tok:
                continue
            nxt = apply_transition(cur, m)
            if nxt in seen:
                continue
            seen.add(nxt)
            word.append(tok)
            stop = dfs(nxt, seen, depth + 1, tok)
            word.pop()
            seen.discard(nxt)
            if stop:
                return True
        return False
    dfs(rounds(n), {rounds(n)}, 0, None)
    print(f"\n== DFS {label} n={n} alpha={alphabet} len={length}: nodes={nodes} "
          f"results={len(results)} time={time.time()-t0:.1f}s")
    # 去重（旋转等价无所谓），按周期排序展示
    seen_words = set()
    shown = 0
    for w, st in sorted(results, key=lambda x: x[1]["period"]):
        key = tuple(w)
        if key in seen_words:
            continue
        seen_words.add(key)
        print(f"   period={st['period']:>3} word={'.'.join(w)} end={st['block_end']}")
        shown += 1
        if shown >= 10:
            break
    return results


# 用模型的合法变化枚举构造字母表（自动排除非法记号）
alpha6 = enumerate_change_tokens(6)
alpha7 = enumerate_change_tokens(7)
alpha8 = enumerate_change_tokens(8)
print("valid alphabets: n6", alpha6)
print("valid alphabets: n7", alpha7)
print("valid alphabets: n8", alpha8)

dfs_discover(6, alpha6, 12, node_cap=2_000_000, label="Minor-style")
dfs_discover(7, alpha7, 12, node_cap=2_000_000, label="Triples-style")
dfs_discover(8, alpha8, 16, node_cap=2_000_000, label="Major-style")

# 校验 methods.py 中已手填的精选词
print("\n== validate curated words in ringing/methods.py ==")
sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")
from ringing.methods import builtin_methods
for mth in builtin_methods():
    st = check_word(mth.bells, list(mth.tokens))
    print(f"{mth.id:>20} n={mth.bells} L={mth.lead_length} "
          f"ok_block={st.get('ok_block')} treble_lead={st.get('treble_lead')} "
          f"period={st.get('period')} closes={st.get('closes_rounds')} distinct={st.get('cycle_distinct')} "
          f"dup={st.get('dup_step')}")
    for ck, ct in mth.call_tokens.items():
        try:
            parse_change(ct, mth.bells)
            print(f"    call {ck} token={ct} valid")
        except Exception as e:
            print(f"    call {ck} token={ct} INVALID: {e}")
