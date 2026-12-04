"""临时探索脚本：验证方法位记法与叫法的数学性质。用完可保留为 dev 工具。"""
import sys
from itertools import product

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.model import (
    rounds, parse_notation, parse_change, apply_transition,
    row_distance_to_rounds, token_from_map,
)


def simulate(n, tokens, steps=None, call_overrides=None):
    """tokens: list[str] 每步的记号（已按调度展开）。返回 rows。"""
    r = rounds(n)
    rows = [r]
    for tok in tokens:
        m = parse_change(tok, n)
        r = apply_transition(r, m)
        rows.append(r)
    return rows


def cycle_info(n, lead_tokens, repeats=20):
    maps = parse_notation(lead_tokens, n)
    r = rounds(n)
    seen = {r: 0}
    rows = [r]
    step = 0
    while True:
        m = maps[step % len(maps)]
        r = apply_transition(r, m)
        step += 1
        rows.append(r)
        if r in seen:
            return step, seen[r], rows, seen
        if step > n * n * 100:
            return None, None, rows, seen
        seen[r] = step


def treble_path(n, lead_tokens):
    maps = parse_notation(lead_tokens, n)
    r = rounds(n)
    path = [r.index(1) + 1]
    for m in maps:
        r = apply_transition(r, m)
        path.append(r.index(1) + 1)
    return path, r


def show(name, n, lead):
    print(f"\n=== {name} n={n} lead={lead}")
    try:
        path, end = treble_path(n, lead)
        print("treble positions after each change:", path)
        print("row after one lead:", end)
    except Exception as e:
        print("PARSE ERROR:", e)
        return
    period, first_at, rows, seen = cycle_info(n, lead)
    print(f"repeating block: first repeated row at step {period} (first seen at {first_at}); "
          f"distinct rows within cycle={len(seen)}")
    # 打印前 14 行
    r = rounds(n)
    print("row0 ", r)
    for i, tok in enumerate(lead[:14]):
        r = apply_transition(r, parse_change(tok, n))
        print(f"row{i+1:>2} [{tok:>5}] {r}")


# 候选方法表
PLAIN_BOB_DOUBLES = ["3", "1", "3", "1", "3", "5", "1", "5", "1", "5", "1", "3"]
PLAIN_BOB_MINOR_A = ["12", "16", "12", "16", "12", "36", "14", "36", "14", "36", "14", "12"]
PLAIN_BOB_MINOR_B = ["16", "12", "16", "12", "36", "14", "36", "14", "36", "14", "12", "12"]
GRANDSIRE_DOUBLES = ["3", "1", "2", "1", "2", "3", "1", "2", "1", "2", "1", "3"]
GRANDSIRE_TRIPLES = ["3", "1", "2", "1", "2", "3", "1", "2", "1", "2", "1", "3", "1", "2", "1", "2", "1", "3"]

show("Plain Bob Doubles (remembered)", 5, PLAIN_BOB_DOUBLES)
show("Plain Bob Minor string A", 6, PLAIN_BOB_MINOR_A)
show("Plain Bob Minor string B", 6, PLAIN_BOB_MINOR_B)
show("Grandsire Doubles candidate", 5, GRANDSIRE_DOUBLES)
show("Grandsire Triples candidate", 7, GRANDSIRE_TRIPLES)

# 探索 Doubles 叫法：在每个 lead 末端(第12步, index 11)替换
print("\n\n########## CALL COMBO EXPLORATION: Plain Bob Doubles ##########")
n = 5
lead = PLAIN_BOB_DOUBLES
Llead = len(lead)
# 候选 call 记号（n=5 合法的单交换/多交换变化）
call_candidates = {
    "plain": lead[-1],
    "bob_125": "125",
    "bob_345": "345",
    "single_145": "145",
    "single_123": "123",
    "x_135?": None,
}
for name, tok in list(call_candidates.items()):
    if tok is None:
        continue
    try:
        m = parse_change(tok, n)
        print(f"call token {name}={tok}: map={m} valid")
    except Exception as e:
        print(f"call token {name}={tok}: INVALID ({e})")

# 枚举 k 个 lead，每个 lead 末端从 {plain('3'), bob('125'), single('145')} 选
def enumerate_leads(n, lead, call_tokens_per_lead, k, choices):
    """choices: list of token str per decision; call at last step of each lead."""
    base_maps = parse_notation(lead, n)
    results = []
    for combo in product(choices, repeat=k):
        r = rounds(n)
        rows = [r]
        seen = {r: 0}
        dup = None
        ok = True
        for li, call_tok in enumerate(combo):
            for si, tok in enumerate(lead):
                use = call_tok if si == len(lead) - 1 else tok
                r = apply_transition(r, parse_change(use, n))
                if r in seen:
                    dup = (r, seen[r], len(rows))
                    ok = False
                    break
                seen[r] = len(rows)
                rows.append(r)
            if not ok:
                break
        if ok and r == rounds(n):
            results.append((combo, len(rows) - 1, len(seen)))
    return results

choices5 = [lead[-1], "125", "145"]
for k in range(1, 7):
    sols = enumerate_leads(n, lead, None, k, choices5)
    print(f"k={k} leads ({k*Llead} steps max): closures+truth solutions={len(sols)}")
    for combo, steps, uniq in sols[:8]:
        print("   combo:", combo, "steps:", steps)
    if sols:
        break

# 放宽：允许任何行重复的情况下，找闭合（仅看闭合数与首次重复）
def enumerate_leads_any(n, lead, k, choices):
    base_maps = parse_notation(lead, n)
    closes = []
    for combo in product(choices, repeat=k):
        r = rounds(n)
        rows = [r]
        seen = {}
        first_dup = None
        for li, call_tok in enumerate(combo):
            for si, tok in enumerate(lead):
                use = call_tok if si == len(lead) - 1 else tok
                r = apply_transition(r, parse_change(use, n))
                rows.append(r)
                if r in seen and first_dup is None:
                    first_dup = (r, seen[r], len(rows) - 1)
                seen.setdefault(r, len(rows) - 1)
        if r == rounds(n):
            closes.append((combo, len(rows) - 1, first_dup))
    return closes

for k in range(1, 7):
    closes = enumerate_leads_any(n, lead, k, choices5)
    truthy = [c for c in closes if c[2] is None]
    print(f"[any-dup] k={k}: closures={len(closes)}, truthy={len(truthy)}")
    for c in closes[:5]:
        print("   ", c)
