"""引擎单元测试, 纯标准库: python3 -m unittest discover -s tests -v"""

import unittest

from app.composition import compose, gen_lead
from app.methods import BOB, PLAIN, SINGLE, METHODS, get_method
from app.music import ending_presets, normalize_pattern, score_row
from app.proof import prove
from app.ringing import (
    apply_places,
    expand_notation,
    parse_notation,
    rounds,
    row_to_string,
    string_to_row,
)
from app.search import SearchParams, search
from app.server import handle_compose, handle_search


class TestRinging(unittest.TestCase):
    def test_apply_places_x_even_stage(self):
        # 6 铃全交换: 123456 -> 214365
        out = apply_places(rounds(6), parse_notation("x", 6))
        self.assertEqual(out, (1, 0, 3, 2, 5, 4))

    def test_apply_places_x_odd_stage_keeps_cover(self):
        # 5 铃 cross: 末位 cover (5) 不动, 12345 -> 21435
        out = apply_places(rounds(5), parse_notation("x", 5))
        self.assertEqual(out, (1, 0, 3, 2, 4))

    def test_apply_places_12_keeps_first_two(self):
        out = apply_places((1, 0, 3, 2, 5, 4), parse_notation("12"))
        self.assertEqual(out, (1, 0, 2, 3, 4, 5))

    def test_invalid_notation_raises(self):
        # 2 号记号在 6 铃上使位置 0 脱单, 非法
        with self.assertRaises(ValueError):
            apply_places(rounds(6), parse_notation("2"))

    def test_string_roundtrip(self):
        row = (1, 0, 3, 2, 5, 4)
        self.assertEqual(string_to_row("".join(str(b + 1) for b in row)), row)

    def test_expand_symmetric_notation(self):
        # 权威简写 5.1.5.1.5-125 展开为 10 个记号
        places = expand_notation("5.1.5.1.5-125")
        self.assertEqual(len(places), 10)
        # 末项是 125 (0 基即 0,1,4)
        self.assertEqual(places[-1], frozenset({0, 1, 4}))


class TestPlainCourse(unittest.TestCase):
    def test_plain_course_closes_and_true(self):
        for key, method in METHODS.items():
            with self.subTest(method=key):
                calls = [PLAIN] * method.plain_course_leads
                result = compose(method, calls)
                self.assertTrue(result["closes"], f"{key} plain course 未闭合")
                self.assertEqual(result["changes"], method.plain_course_changes)
                report = prove(result["rows"], method.stage)
                self.assertTrue(report["true"], f"{key} plain course 不为真")
                # 闭合时除首末 rounds 外全部唯一
                self.assertEqual(report["unique_rows"], result["changes"])

    def test_doubles_plain_course_is_40(self):
        m = get_method("plain-bob-doubles")
        result = compose(m, [PLAIN] * m.plain_course_leads)
        self.assertEqual(result["changes"], 40)

    def test_minor_plain_course_is_60(self):
        m = get_method("plain-bob-minor")
        result = compose(m, [PLAIN] * m.plain_course_leads)
        self.assertEqual(result["changes"], 60)

    def test_triples_plain_course_is_84(self):
        m = get_method("plain-bob-triples")
        result = compose(m, [PLAIN] * m.plain_course_leads)
        self.assertEqual(result["changes"], 84)

    def test_doubles_first_lead_matches_authoritative_plain_hunt(self):
        # 权威教学: Plain Bob Doubles 第一个 lead 的前 9 排与 Plain Hunt 一致
        m = get_method("plain-bob-doubles")
        rows, _ = gen_lead(rounds(5), m, PLAIN)
        got = [row_to_string(r) for r in rows[:9]]
        expected = [
            "21435", "24153", "42513", "45231", "54321",
            "53412", "35142", "31524", "13254",
        ]
        self.assertEqual(got, expected)

    def test_doubles_lead_end_is_13524(self):
        m = get_method("plain-bob-doubles")
        _, head = gen_lead(rounds(5), m, PLAIN)
        self.assertEqual(row_to_string(head), "13524")

    def test_minor_first_two_rows(self):
        m = get_method("plain-bob-minor")
        rows, head = gen_lead(rounds(6), m, PLAIN)
        self.assertEqual(rows[0], (1, 0, 3, 2, 5, 4))  # 214365 (cross)
        self.assertEqual(rows[1], (1, 3, 0, 5, 2, 4))  # 241635 (16 记号)
        self.assertEqual(head, rows[-1])
        self.assertEqual(len(rows), 12)


class TestProof(unittest.TestCase):
    def test_extra_lead_after_closing_is_false(self):
        # plain course 在第 5 lead 已回 rounds, 再加一个全 P lead 必然重复
        m = get_method("plain-bob-minor")
        result = compose(m, [PLAIN] * (m.plain_course_leads + 1))
        report = prove(result["rows"], m.stage)
        self.assertFalse(report["true"])
        self.assertTrue(report["duplicates"])
        self.assertEqual(report["duplicates"][0]["row"], "123456")

    def test_closing_rounds_not_counted(self):
        m = get_method("plain-bob-minor")
        result = compose(m, [PLAIN] * m.plain_course_leads)
        report = prove(result["rows"], m.stage)
        self.assertTrue(report["true"])
        self.assertTrue(report["expected_rounds_repeat"])


class TestSearch(unittest.TestCase):
    def test_search_plain_course_minor(self):
        m = get_method("plain-bob-minor")
        n = m.plain_course_leads
        out = search(SearchParams(method=m, min_leads=n, max_leads=n,
                                  call_types=[PLAIN]))
        self.assertTrue(out["found"])
        sol = out["solutions"][0]
        self.assertEqual(sol["calls"], [PLAIN] * n)
        self.assertTrue(sol["closes"])
        self.assertEqual(sol["changes"], 60)

    def test_search_finds_closing_touch_with_bobs(self):
        # 在 plain course 之外放宽 lead 数, 应能搜到含 bob 的闭合 touch
        m = get_method("plain-bob-minor")
        out = search(SearchParams(method=m, min_leads=6, max_leads=8))
        self.assertTrue(out["found"], "应能搜到闭合 touch")
        sol = out["solutions"][0]
        self.assertTrue(sol["closes"])
        # 回代验证: 搜索结果必须通过独立 proof
        check = compose(m, sol["calls"])
        self.assertTrue(prove(check["rows"], m.stage)["true"])
        self.assertTrue(check["closes"])

    def test_conductor_forbidden_position_near_miss(self):
        # 领奏钟 (tenor) 在 lead end 的每个可能位置都被禁用,
        # 则任何 bob/single 都违规; 再限定一个纯 plain 无法闭合的长度,
        # 精确解必然不存在, 应返回带违规说明的近邻候选
        m = get_method("plain-bob-minor")
        out = search(
            SearchParams(
                method=m,
                min_leads=m.plain_course_leads + 1,
                max_leads=m.plain_course_leads + 1,
                call_types=[PLAIN, BOB, SINGLE],
                forbidden_positions=[0, 1, 2, 3, 4, 5],
            )
        )
        self.assertFalse(out["found"])
        self.assertTrue(out["near_misses"])
        # 近邻候选按距 rounds 接近程度排序, 首位距离有限且记录了违规
        top = out["near_misses"][0]
        self.assertGreaterEqual(top["violation_count"], 1)
        self.assertTrue(top["violations"])

    def test_min_gap_constraint(self):
        m = get_method("plain-bob-minor")
        # min_gap=3 要求相邻叫法 lead 索引差 >= 4; 放宽长度范围即可闭合
        out = search(
            SearchParams(method=m, min_leads=8, max_leads=10, min_gap=3)
        )
        self.assertTrue(out["found"])
        for sol in out["solutions"]:
            non_plain = [i for i, c in enumerate(sol["calls"]) if c != PLAIN]
            for a, b in zip(non_plain, non_plain[1:]):
                self.assertGreaterEqual(b - a, 4)

    def test_min_gap_impossible_length_yields_near_miss(self):
        # 固定 8 lead 且 min_gap=3 无精确解时, 应给近邻候选而非报错
        m = get_method("plain-bob-minor")
        out = search(
            SearchParams(method=m, min_leads=8, max_leads=8, min_gap=3)
        )
        self.assertFalse(out["found"])
        self.assertTrue(out["near_misses"])
        self.assertTrue(
            any("间隔不足" in v for c in out["near_misses"]
                for v in c["violations"])
        )

    def test_no_same_adjacent(self):
        m = get_method("plain-bob-minor")
        out = search(
            SearchParams(
                method=m, min_leads=8, max_leads=8,
                allow_same_adjacent=False,
            )
        )
        self.assertTrue(out["found"])
        for sol in out["solutions"]:
            for a, b in zip(sol["calls"], sol["calls"][1:]):
                if a != PLAIN:
                    self.assertNotEqual(a, b)

    def test_every_search_solution_is_independently_true(self):
        for key, method in METHODS.items():
            with self.subTest(method=key):
                out = search(SearchParams(
                    method=method,
                    min_leads=method.plain_course_leads,
                    max_leads=method.plain_course_leads + 1,
                ))
                self.assertTrue(out["found"], f"{key} 未搜到解")
                for sol in out["solutions"][:5]:
                    check = compose(method, sol["calls"])
                    self.assertTrue(prove(check["rows"], method.stage)["true"])
                    self.assertTrue(check["closes"])


class TestMusic(unittest.TestCase):
    def test_presets_minor(self):
        presets = ending_presets(6)
        self.assertEqual(presets["tenor cover"], "XXXXX6")
        self.assertEqual(presets["back 2"], "XXXX56")
        self.assertEqual(presets["rounds"], "123456")

    def test_score_row_exact_suffix_prefix(self):
        row = string_to_row("123456")
        self.assertEqual(score_row(row, ["123456"])[0], 3)
        self.assertEqual(score_row(row, ["XXXX56"])[0], 2)
        self.assertEqual(score_row(row, ["12XXXX"])[0], 1)
        self.assertEqual(score_row(row, ["XXXX65"])[0], 0)

    def test_normalize_pattern(self):
        self.assertEqual(normalize_pattern("xx54x", 5), "XX54X")
        with self.assertRaises(ValueError):
            normalize_pattern("12", 5)
        with self.assertRaises(ValueError):
            normalize_pattern("11XXX", 5)
        with self.assertRaises(ValueError):
            normalize_pattern("xx56x", 5)  # 5 铃不存在 6 号


class TestServerHandlers(unittest.TestCase):
    def test_compose_handler_plain_course(self):
        m = get_method("plain-bob-minor")
        resp = handle_compose(
            {"method": "plain-bob-minor",
             "calls": [PLAIN] * m.plain_course_leads}
        )
        self.assertTrue(resp["proof"]["true"])
        self.assertTrue(resp["closes"])
        self.assertEqual(resp["rows"][0], "123456")
        self.assertEqual(resp["rows"][-1], "123456")
        self.assertEqual(len(resp["rows"]), 61)

    def test_compose_handler_rejects_bad_call(self):
        with self.assertRaises(ValueError):
            handle_compose({"method": "plain-bob-minor", "calls": ["Q"]})

    def test_search_handler_roundtrip(self):
        m = get_method("plain-bob-doubles")
        resp = handle_search(
            {"method": "plain-bob-doubles",
             "min_leads": m.plain_course_leads,
             "max_leads": m.plain_course_leads}
        )
        self.assertTrue(resp["found"])
        again = handle_compose(
            {"method": "plain-bob-doubles",
             "calls": resp["solutions"][0]["calls"]}
        )
        self.assertTrue(again["proof"]["true"])
        self.assertTrue(again["closes"])

    def test_search_handler_bad_pattern(self):
        with self.assertRaises(ValueError):
            handle_search(
                {"method": "plain-bob-minor", "ending_patterns": ["999999"]}
            )


if __name__ == "__main__":
    unittest.main()
