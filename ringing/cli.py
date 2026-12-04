"""命令行入口：在终端里验证编排或搜索叫法组合。

示例：
    python3 -m ringing.cli verify --bells 5 --method plain-bob-doubles \
        --rows 36 --calls 11:bob,23:bob
    python3 -m ringing.cli search --bells 5 --method plain-bob-doubles \
        --min-rows 12 --max-rows 60 --forbid 11 --adj bob-bob --adj single-single \
        --end-call single --end-row queens --target-rows 48
    python3 -m ringing.cli methods
"""

from __future__ import annotations

import argparse
import json
import sys

from .compose import CallEvent, build_composition, verify_composition
from .methods import list_methods, get_method
from .search import SearchConfig, search_combinations


def _parse_calls(text: str) -> list[CallEvent]:
    calls: list[CallEvent] = []
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        pos_s, _, ctype = item.partition(":")
        calls.append(CallEvent(pos=int(pos_s), type=ctype.strip()))
    return calls


def _parse_pairs(items: list[str]) -> tuple[tuple[str, str], ...]:
    pairs = []
    for item in items:
        a, _, b = item.partition("-")
        pairs.append((a.strip(), b.strip()))
    return tuple(pairs)


def _parse_end_row(text: str | None, bells: int):
    if not text:
        return None
    preset = text.strip().lower()
    if preset in ("reverse", "逆序"):
        return tuple(range(bells, 0, -1))
    if preset in ("queens",):
        odds = [x for x in range(1, bells + 1) if x % 2 == 1]
        evens = [x for x in range(1, bells + 1) if x % 2 == 0]
        return tuple(odds + evens)
    if preset in ("tittums",):
        out: list[int] = []
        lo, hi = 1, bells
        while lo <= hi:
            out.append(lo)
            lo += 1
            if lo <= hi:
                out.append(hi)
                hi -= 1
        return tuple(out)
    arr = [int(x) for x in text.replace("，", ",").replace(" ", ",").split(",") if x]
    return tuple(arr)


def cmd_methods(_args) -> int:
    for m in list_methods():
        print(f"{m.id:>20} | {m.name} | {m.bells} 钟 | lead={m.lead_length} | "
              f"记号={'.'.join(m.tokens)} | 叫法={m.call_tokens}")
    return 0


def cmd_verify(args) -> int:
    method = get_method(args.method, args.bells)
    calls = _parse_calls(args.calls) if args.calls else []
    rows, infos = build_composition(method, args.rows - 1, calls)
    proof = verify_composition(rows, args.bells, step_tokens=[i.token for i in infos])
    if args.json:
        print(json.dumps({"rows": [list(r) for r in rows], "proof": proof},
                         ensure_ascii=False, indent=2))
    else:
        for i, row in enumerate(rows):
            print(f"{i + 1:>3}  " + " ".join(f"{b:>2}" for b in row))
        print("\n" + proof["summary"])
        for c in proof["checks"]:
            print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']} — {c['detail']}")
        print("证书:", proof["certificate"])
    return 0 if proof["is_true"] else 2


def cmd_search(args) -> int:
    cfg = SearchConfig(
        bells=args.bells,
        method_id=args.method,
        rows_min=args.min_rows,
        rows_max=args.max_rows,
        fixed_calls=_parse_calls(args.keep_calls) if args.keep_calls else [],
        forbidden_positions=tuple(args.forbid or []),
        forbidden_adjacent_pairs=_parse_pairs(args.adj or []),
        min_call_gap=args.min_gap,
        ending_call=args.end_call or None,
        ending_row=_parse_end_row(args.end_row, args.bells),
        target_rows=args.target_rows,
        max_nodes=args.max_nodes,
    )
    res = search_combinations(cfg)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    print(res["note"])
    print(f"\n== 找到 {res['solution_count']} 个解 ==")
    for i, c in enumerate(res["solutions"]):
        calls = ", ".join(f"第{x['pos'] + 1}步:{x['type']}" for x in c["calls"]) or "全平原"
        print(f"  解#{i + 1}: {c['row_count']} 行, 代价 {c['cost']}, 叫法=[{calls}], "
              f"证书 {c['proof']['certificate_short']}")
    if res["closest"]:
        print(f"\n== 最接近候选（{len(res['closest'])} 个） ==")
        for i, c in enumerate(res["closest"]):
            calls = ", ".join(f"第{x['pos'] + 1}步:{x['type']}" for x in c["calls"]) or "全平原"
            print(f"  候选#{i + 1}: {c['row_count']} 行, 代价 {c['cost']}, 叫法=[{calls}]")
            for d in c["defects"]:
                print(f"      - {d}")
    return 0 if res["solutions"] else 3


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ringing.cli", description="变奏鸣钟编排工具 CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    pm = sub.add_parser("methods", help="列出方法表")
    pm.set_defaults(func=cmd_methods)

    pv = sub.add_parser("verify", help="展开并证明一段编排")
    pv.add_argument("--bells", type=int, default=5)
    pv.add_argument("--method", default="plain-bob-doubles")
    pv.add_argument("--rows", type=int, default=36, help="显示行数（含起始 rounds）")
    pv.add_argument("--calls", default="", help="形如 11:bob,23:single（pos 为 0 基步号）")
    pv.add_argument("--json", action="store_true")
    pv.set_defaults(func=cmd_verify)

    ps = sub.add_parser("search", help="搜索叫法组合")
    ps.add_argument("--bells", type=int, default=5)
    ps.add_argument("--method", default="plain-bob-doubles")
    ps.add_argument("--min-rows", type=int, default=12)
    ps.add_argument("--max-rows", type=int, default=60)
    ps.add_argument("--target-rows", type=int, default=None)
    ps.add_argument("--keep-calls", default="", help="固定叫法，形如 11:bob,23:bob")
    ps.add_argument("--forbid", type=int, action="append", default=[], help="禁叫步位（0 基，可多次）")
    ps.add_argument("--adj", action="append", default=[], help="禁止相邻叫法对，如 bob-bob（可多次）")
    ps.add_argument("--min-gap", type=int, default=1)
    ps.add_argument("--end-call", choices=["bob", "single", "plain"], default=None)
    ps.add_argument("--end-row", default=None, help="reverse|queens|tittums 或自定义排列 1,3,5,2,4")
    ps.add_argument("--max-nodes", type=int, default=600_000)
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_search)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
