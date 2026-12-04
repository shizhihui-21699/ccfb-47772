"""变奏鸣钟编排工具的单元/集成测试。

运行：
    python3 -I -m unittest discover -s tests -v
或：
    python3 tests/test_ringing.py
"""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ringing.model import (  # noqa: E402
    apply_transition,
    enumerate_change_tokens,
    parse_change,
    rounds,
    token_from_map,
)
from ringing.methods import builtin_methods, get_method, list_methods  # noqa: E402
from ringing.compose import (  # noqa: E402
    CallEvent,
    build_composition,
    verify_composition,
)
from ringing.search import SearchConfig, search_combinations  # noqa: E402


def word_cycle_period(n: int, word: tuple[str, ...]) -> int | None:
    """复刻发现脚本的周期校验：平原词周期重复回到 rounds 的步数。"""
    maps = [parse_change(t, n) for t in word]
    r = rounds(n)
    seen = {r}
    for step in range(1, n * n * 12 + 50):
        r = apply_transition(r, maps[(step - 1) % len(maps)])
        if r == rounds(n):
            return step
        if r in seen:
            return None
        seen.add(r)
    return None


class TestModel(unittest.TestCase):
    def test_parse_known_changes(self):
        self.assertEqual(parse_change("3", 5), (1, 0, 2, 4, 3))   # (12)(45), place 3
        self.assertEqual(parse_change("1", 5), (0, 2, 1, 4, 3))   # (23)(45), place 1
        self.assertEqual(parse_change("5", 5), (1, 0, 3, 2, 4))   # (12)(34), place 5
        self.assertEqual(parse_change("14", 6), (0, 2, 1, 3, 5, 4))  # (23)(56)
        self.assertEqual(parse_change("1234", 6), (0, 1, 2, 3, 5, 4))  # (56)

    def test_invalid_odd_run_raises(self):
        with self.assertRaises(ValueError):
            parse_change("2", 5)   # 位置2定位后，[1] 与 [3,4,5] 都是奇段
        with self.assertRaises(ValueError):
            parse_change("135", 7)

    def test_apply_and_token_roundtrip(self):
        n = 6
        for tok in enumerate_change_tokens(n):
            m = parse_change(tok, n)
            self.assertEqual(token_from_map(m), tok if tok != "-" else "-")
            r = apply_transition(rounds(n), m)
            self.assertEqual(sorted(r), list(range(1, n + 1)))

    def test_enumerate_count_n5(self):
        # 路径 P5 的匹配数为 Fib(6)=8，去掉恒等匹配 => 7 个非恒等变化
        self.assertEqual(len(enumerate_change_tokens(5)), 7)


class TestMethodTable(unittest.TestCase):
    def test_builtins_construct_and_cycle_true(self):
        ids = set()
        for m in builtin_methods():
            ids.add(m.id)
            self.assertEqual(len(m.tokens), m.lead_length, m.id)
            period = word_cycle_period(m.bells, m.tokens)
            self.assertIsNotNone(period, f"{m.id} 平原词不能周期闭合")
            self.assertEqual(period % m.lead_length, 0, f"{m.id} 周期不是 lead 整数倍")
            # 每个叫法记号都必须是合法变化
            for ct in m.call_tokens.values():
                parse_change(ct, m.bells)
        self.assertIn("plain-bob-doubles", ids)
        self.assertIn("grandsire-doubles", ids)
        self.assertIn("plain-bob-minor", ids)
        self.assertIn("grandsire-triples", ids)
        self.assertIn("plain-bob-major", ids)

    def test_list_methods_filter_by_bells(self):
        m5 = list_methods(5)
        self.assertTrue(any(m.id == "plain-bob-doubles" for m in m5))
        self.assertTrue(any(m.id == "plain-hunt" and m.bells == 5 for m in m5))
        m6 = list_methods(6)
        self.assertTrue(any(m.id == "plain-bob-minor" for m in m6))
        self.assertFalse(any(m.id == "plain-bob-doubles" for m in m6))

    def test_get_method_rejects_wrong_bells(self):
        with self.assertRaises(ValueError):
            get_method("plain-bob-doubles", 6)
        self.assertEqual(get_method("plain-hunt", 7).bells, 7)


class TestProof(unittest.TestCase):
    def test_seeded_demo_is_true_and_closed(self):
        m = get_method("plain-bob-doubles", 5)
        calls = [CallEvent(11, "bob"), CallEvent(23, "bob")]
        rows, infos = build_composition(m, 35, calls)
        self.assertEqual(len(rows), 36)
        proof = verify_composition(rows, 5, step_tokens=[i.token for i in infos])
        self.assertTrue(proof["is_true"], proof["summary"])
        self.assertTrue(proof["closed"])
        self.assertEqual(proof["unique_changes"], 35)
        self.assertEqual(len(proof["certificate"]), 64)
        self.assertEqual(proof["certificate_short"], "701294bb8ef6c845")

    def test_plain_cycle_closes_true(self):
        m = get_method("plain-bob-doubles", 5)
        rows, infos = build_composition(m, 36, [])
        proof = verify_composition(rows, 5, step_tokens=[i.token for i in infos])
        self.assertTrue(proof["is_true"], proof["summary"])
        self.assertTrue(proof["closed"])

    def test_duplicate_rows_detected(self):
        m = get_method("plain-bob-doubles", 5)
        base, _ = build_composition(m, 4, [])
        # 人为构造连续相同变化 => 行重复
        r = rounds(5)
        bad = [r]
        for tok in ["3", "3", "1", "1"]:
            r = apply_transition(r, parse_change(tok, 5))
            bad.append(r)
        proof = verify_composition(bad, 5)
        self.assertFalse(proof["is_true"])
        self.assertTrue(proof["duplicate_groups"])

    def test_illegal_transition_detected(self):
        # 从 rounds 直接跳到 23145：相对映射不是相邻交换对合
        rows = [rounds(5), (2, 3, 1, 4, 5)]
        proof = verify_composition(rows, 5)
        self.assertFalse(proof["is_true"])
        trans = proof["transitions"][0]
        self.assertFalse(trans["legal"])

    def test_open_true_composition(self):
        m = get_method("plain-bob-doubles", 5)
        rows, infos = build_composition(m, 12, [])  # 一个 lead，末行是 lead head 非 rounds
        proof = verify_composition(rows, 5, step_tokens=[i.token for i in infos])
        self.assertTrue(proof["is_true"], proof["summary"])
        self.assertFalse(proof["closed"])


class TestSearch(unittest.TestCase):
    def _cfg(self, **kw):
        defaults = dict(bells=5, method_id="plain-bob-doubles", rows_min=12, rows_max=60,
                       max_nodes=300_000)
        defaults.update(kw)
        return SearchConfig(**defaults)

    def test_finds_solution_with_calls(self):
        res = search_combinations(self._cfg())
        self.assertGreaterEqual(res["solution_count"], 1)
        for c in res["solutions"]:
            self.assertTrue(c["proof"]["is_true"])
            self.assertTrue(c["closed"])
            self.assertEqual(c["rows"][-1], list(range(1, 6)))

    def test_constraints_are_respected(self):
        res = search_combinations(self._cfg(
            rows_min=24, rows_max=72,
            forbidden_positions=(11,),
            forbidden_adjacent_pairs=(("bob", "bob"),),
        ))
        self.assertGreaterEqual(res["solution_count"], 1)
        for c in res["solutions"]:
            positions = [cc["pos"] for cc in c["calls"]]
            self.assertNotIn(11, positions, "禁叫位置 11 被使用")
            types = [cc["type"] for cc in c["calls"]]
            for a, b in zip(types, types[1:]):
                self.assertFalse(a == "bob" and b == "bob", "出现 Bob→Bob 相邻叫法")
            # 每个解的证明必须通过
            self.assertTrue(c["proof"]["is_true"])

    def test_closest_candidates_when_no_solution(self):
        res = search_combinations(self._cfg(
            rows_min=12, rows_max=14, decision_types=("plain",)))
        self.assertEqual(res["solution_count"], 0)
        self.assertGreaterEqual(len(res["closest"]), 1)
        for c in res["closest"]:
            self.assertTrue(c["proof"]["is_true"])
            self.assertFalse(c["closed"])
            self.assertTrue(c["defects"])

    def test_search_other_bell_counts(self):
        for bells, mid, rmax in [(6, "plain-bob-minor", 60), (7, "grandsire-triples", 72),
                                 (8, "plain-bob-major", 60)]:
            res = search_combinations(SearchConfig(
                bells=bells, method_id=mid, rows_min=12, rows_max=rmax, max_nodes=500_000))
            self.assertGreaterEqual(res["solution_count"] + len(res["closest"]), 1,
                                    f"{mid} 无任何候选")
            if res["solutions"]:
                self.assertTrue(res["solutions"][0]["proof"]["is_true"])

    def test_deterministic(self):
        cfg = self._cfg()
        r1 = search_combinations(cfg)
        r2 = search_combinations(cfg)
        self.assertEqual([c["proof"]["certificate"] for c in r1["solutions"]],
                         [c["proof"]["certificate"] for c in r2["solutions"]])


class TestHTTPEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server  # noqa: F401  (ROOT 已在 sys.path)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return json.loads(r.read().decode())

    def _post(self, path, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"},
            method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())

    def test_health_and_methods(self):
        h = self._get("/api/health")
        self.assertTrue(h["ok"])
        d = self._get("/api/methods?bells=6")
        self.assertTrue(any(m["id"] == "plain-bob-minor" for m in d["methods"]))

    def test_verify_endpoint(self):
        d = self._post("/api/verify", {
            "bells": 5, "method": "plain-bob-doubles", "rows_count": 36,
            "calls": [{"pos": 11, "type": "bob"}, {"pos": 23, "type": "bob"}]})
        self.assertTrue(d["ok"])
        self.assertTrue(d["proof"]["is_true"])
        self.assertTrue(d["proof"]["closed"])

    def test_search_endpoint(self):
        d = self._post("/api/search", {
            "bells": 5, "method": "plain-bob-doubles",
            "rows_min": 12, "rows_max": 48, "fixed_calls": []})
        self.assertTrue(d["ok"])
        self.assertGreaterEqual(d["solution_count"], 1)

    def test_static_index(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=10) as r:
            html = r.read().decode()
        self.assertIn("变奏鸣钟编排工具", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
