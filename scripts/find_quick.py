"""快速发现 n=6/7/8 的已验证方法词：硬节点上限 + 找到足够候选即停 + 即时输出。"""
import sys
import time

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.model import rounds, parse_change, apply_transition


def check_word(n, word):
    maps = [parse_change(t, n) for t in word]
    r = rounds(n)
    seen = {r: 0}
    for i, m in enumerate(maps):
        r = apply_transition(r, m)
        if r in seen:
            if i == len(maps) - 1 and r == rounds(n):
                break
            return None
        seen[r] = i + 1
    if r[0] != 1:
        return None
    seen2 = {rounds(n): 0}
    cur = rounds(n)
    for step in range(1, n * n * 12 + 50):
        cur = apply_transition(cur, maps[(step - 1) % len(maps)])
        if cur in seen2:
            if cur == rounds(n) and step % len(maps) == 0 and step <= len(maps) * 12:
                return {"period": step, "end": r}
            return None
        seen2[cur] = step
    return None


def discover(n, alphabet, length, want=6, node_cap=400_000, deadline=120, must_end=None):
    t0 = time.time()
    amaps = [(t, parse_change(t, n)) for t in alphabet]
    found = []
    nodes = 0
    word = []
    stop = False

    def dfs(cur, seen, depth, prev):
        nonlocal nodes, stop
        nodes += 1
        if nodes >= node_cap or time.time() - t0 > deadline or len(found) >= want:
            stop = True
            return
        if depth == length:
            if cur[0] != 1:
                return
            if must_end is not None and word[-1] != must_end:
                return
            st = check_word(n, word)
            if st:
                found.append((list(word), st))
                print(f"  [n={n}] period={st['period']} word={'.'.join(word)} end={st['end']}",
                      flush=True)
            return
        for tok, m in amaps:
            if tok == prev:
                continue
            nxt = apply_transition(cur, m)
            if nxt in seen:
                continue
            seen.add(nxt)
            word.append(tok)
            dfs(nxt, seen, depth + 1, tok)
            word.pop()
            seen.discard(nxt)
            if stop:
                return

    dfs(rounds(n), {rounds(n)}, 0, None)
    print(f"== n={n} len={length} alpha={alphabet} must_end={must_end}: nodes={nodes} "
          f"found={len(found)} time={time.time()-t0:.1f}s stop={stop}", flush=True)
    return found


if __name__ == "__main__":
    # n=6：合法双位变化（首位奇、次位偶）
    discover(6, ["12", "14", "16", "34", "36", "56"], 12, want=24, node_cap=600_000)
    # n=7：单位变化（位置为奇数）+ 经验证合法的多位变化
    discover(7, ["1", "3", "5", "7", "125", "147", "347", "123", "127"], 12,
             want=24, node_cap=600_000)
    # n=8：合法双位变化
    discover(8, ["12", "14", "16", "18", "34", "36", "38", "56", "58", "78"], 12,
             want=24, node_cap=600_000)
