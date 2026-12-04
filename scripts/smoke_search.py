"""搜索器端到端冒烟/调参脚本：对每个方法跑默认与约束配置，打印结果摘要。"""
import sys
import time

sys.path.insert(0, "/Users/shizhihui/ccfb/runs/47772/workspace")

from ringing.methods import list_methods
from ringing.search import SearchConfig, search_combinations


def run(title, **kw):
    cfg = SearchConfig(**kw)
    t0 = time.time()
    res = search_combinations(cfg)
    dt = time.time() - t0
    print(f"\n### {title}  ({dt:.2f}s, nodes={res['nodes']}, truncated={res['truncated']})")
    print("note:", res["note"][:220])
    print(f"solutions={res['solution_count']} closest={len(res['closest'])}")
    for i, s in enumerate(res["solutions"][:3]):
        calls = [(c["pos"], c["type"]) for c in s["calls"]]
        print(f"  SOL#{i} rows={s['row_count']} cost={s['cost']} calls={calls} "
              f"proof_true={s['proof']['is_true']} cert={s['proof']['certificate_short']}")
        print(f"        last row={s['rows'][-1]}")
    for i, c in enumerate(res["closest"][:3]):
        calls = [(x["pos"], x["type"]) for x in c["calls"]]
        print(f"  CLOSE#{i} rows={c['row_count']} cost={c['cost']} calls={calls} "
              f"true={c['proof']['is_true']} defects={c['defects'][:2]}")
    return res


# 列出方法表
print("方法表：")
for m in list_methods():
    print(f"  {m.id:>20} n={m.bells} L={m.lead_length} tokens={len(m.tokens)} calls={m.call_tokens}")

# 1) Plain Bob Doubles 默认范围（覆盖 12..60 行）
run("PB Doubles 默认 12-60 行", bells=5, method_id="plain-bob-doubles",
    rows_min=12, rows_max=60, max_nodes=800_000)

# 2) Grandsire Doubles
run("GS Doubles 默认 12-48 行", bells=5, method_id="grandsire-doubles",
    rows_min=12, rows_max=48, max_nodes=800_000)

# 3) PB Minor（当前=hunt 词 L=11）
run("PB Minor 6 钟 12-60 行", bells=6, method_id="plain-bob-minor",
    rows_min=12, rows_max=60, max_nodes=800_000)

# 4) 带约束：禁叫位置 11（第一个 lead 末端）+ 禁止 bob 后接 bob
run("PB Doubles 约束：禁步11 + 禁(bob,bob)", bells=5, method_id="plain-bob-doubles",
    rows_min=24, rows_max=72,
    forbidden_positions=(11,),
    forbidden_adjacent_pairs=(("bob", "bob"),),
    ending_call="single",
    target_rows=48, max_nodes=1_200_000)

# 5) 结尾偏好行（ Queens 13524 作为倒数第 1 行偏好）
run("PB Doubles 结尾偏好 Queens", bells=5, method_id="plain-bob-doubles",
    rows_min=24, rows_max=72, ending_row=(1, 3, 5, 2, 4), ending_offset=1,
    max_nodes=1_200_000)

# 6) 不可能/极端约束 -> 最近候选
run("极端：范围 12-14 行 + 禁所有叫法类型组合?", bells=5,
    method_id="plain-bob-doubles", rows_min=12, rows_max=14,
    decision_types=("plain",), max_nodes=200_000)
