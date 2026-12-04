"""定稿校验：所有内置方法词的周期性质 + 每个方法的默认搜索 + 手动编排证明。"""
import sys
import time

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.methods import builtin_methods
from ringing.compose import build_composition, verify_composition, CallEvent
from ringing.search import SearchConfig, search_combinations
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
            return f"BLOCK_DUP at {i+1}"
        seen[r] = i + 1
    if r[0] != 1:
        return "TREBLE_NOT_LEAD"
    cur = rounds(n)
    for step in range(1, n * n * 12 + 50):
        cur = apply_transition(cur, maps[(step - 1) % len(maps)])
        if cur == rounds(n):
            if step % len(maps) == 0 and step <= len(maps) * 12:
                return f"OK period={step}"
            return f"CLOSE at {step} (not block multiple)"
    return "NO_CLOSE"


print("== 方法词性质 ==")
for m in builtin_methods():
    print(f"{m.id:>20} n={m.bells} L={m.lead_length}: {check_word(m.bells, list(m.tokens))}")

print("\n== 各方法默认搜索（行数范围按钟数给） ==")
ranges = {5: (12, 60), 6: (12, 72), 7: (12, 72), 8: (12, 72)}
for m in builtin_methods():
    rmin, rmax = ranges[m.bells]
    t0 = time.time()
    res = search_combinations(SearchConfig(
        bells=m.bells, method_id=m.id, rows_min=rmin, rows_max=rmax,
        max_nodes=1_000_000))
    dt = time.time() - t0
    best = res["solutions"][0] if res["solutions"] else (res["closest"][0] if res["closest"] else None)
    calls = [(c["pos"], c["type"]) for c in best["calls"]] if best else []
    kind = "SOL" if res["solutions"] else "CLOSE"
    print(f"{m.id:>20}: {dt:.2f}s nodes={res['nodes']} sol={res['solution_count']} "
          f"closest={len(res['closest'])} best={kind} rows={best['row_count'] if best else '-'} calls={calls[:6]}")

print("\n== 手动编排证明示例（PB Doubles 插入两个叫法） ==")
m = builtin_methods()[0]
rows, infos = build_composition(m, 36, [CallEvent(11, "bob"), CallEvent(23, "bob")])
tokens = [i.token for i in infos]
proof = verify_composition(rows, 5, step_tokens=tokens)
print("summary:", proof["summary"])
print("checks:")
for c in proof["checks"]:
    print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']} -- {c['detail'][:100]}")
print("cert:", proof["certificate"])

print("\n== 重复行检测示例（人为制造重复：连续两步相同记号） ==")
rows2, infos2 = build_composition(m, 4, [])
# 手工把第 2、3 步改成同一变化以制造重复
from ringing.model import parse_change as pc
r = rows2[0]
bad_rows = [r]
for i, tok in enumerate(["3", "3", "1", "1"]):
    r = apply_transition(r, pc(tok, 5))
    bad_rows.append(r)
p2 = verify_composition(bad_rows, 5)
print(p2["summary"])
for g in p2["duplicate_groups"][:3]:
    print("  dup:", g)
