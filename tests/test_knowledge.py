import unittest

from knowledge_base.knowledge import (
    CRITERIA,
    SCENARIOS,
    calculate,
    criterion_memberships,
    evaluate_scenario,
    evaluate_square,
    salary_membership,
)


WEIGHTS = {key: 20.0 for key, _predicate, _label in CRITERIA}


def custom_scenario(**overrides):
    base = {
        "id": "custom-0",
        "name": "Тест",
        "track": "T_ind",
        "track_name": "Промышленный трек",
        "work_type": "full",
        "pay": 1.0,
        "biz": 1.0,
        "research": 1.0,
        "growth": 1.0,
        "format": 1.0,
        "grade": "Middle",
    }
    base.update(overrides)
    return base


class FuzzyTests(unittest.TestCase):
    def test_salary_membership_is_monotonic(self):
        # Желаемая зарплата не должна давать пик ровно на уровне предложения.
        values = [salary_membership(170, desired) for desired in (0, 60, 120, 170, 250, 400)]
        self.assertEqual(values[0], 1.0)
        self.assertEqual(values[1], 1.0)
        self.assertEqual(values[2], 1.0)
        self.assertEqual(values[3], 1.0)
        self.assertAlmostEqual(values[4], 0.68)
        self.assertAlmostEqual(values[5], 0.425)
        self.assertTrue(all(a >= b for a, b in zip(values, values[1:])))

    def test_all_criteria_have_membership_in_unit_interval(self):
        memberships = criterion_memberships(SCENARIOS[0], 120)
        self.assertEqual(set(memberships), {key for key, _p, _l in CRITERIA})
        for value in memberships.values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_zero_weights_give_zero_score(self):
        results = calculate(
            {key: 0.0 for key, _predicate, _label in CRITERIA},
            120,
            ["ml"],
        )
        self.assertEqual(results[0]["membership"], 0.0)

    def test_base_ranking_snapshot(self):
        results = calculate(WEIGHTS, 120, [scenario["id"] for scenario in SCENARIOS])
        self.assertEqual(
            [item["id"] for item in results],
            ["ai", "ml", "mlops", "postgrad"],
        )


class RuleAndLogicTests(unittest.TestCase):
    def test_builtin_ml_is_target_and_inference_is_traceable(self):
        result = evaluate_scenario(SCENARIOS[0], 120)
        self.assertTrue(result["target"])
        self.assertIn("П3", result["inference"])
        self.assertIn("I (промышленный трек)", result["judgement"])

    def test_zero_industrial_custom_is_not_target_and_is_o_witness(self):
        results = calculate(
            WEIGHTS,
            120,
            ["ml", "custom-0"],
            [custom_scenario(pay=0.0, biz=0.0, research=0.0, growth=0.0, format=0.0, grade="Junior")],
        )
        custom = next(item for item in results if item["id"] == "custom-0")
        self.assertFalse(custom["target"])
        self.assertIn("O (промышленный трек)", custom["judgement"])
        self.assertNotIn("I (промышленный трек)", custom["judgement"])
        self.assertIn("П3 не применимо", custom["inference"])

    def test_format_and_junior_reject_custom(self):
        result = evaluate_scenario(
            custom_scenario(format=0.0, grade="Junior"),
            120,
        )
        self.assertFalse(result["target"])
        self.assertIn("Формат(x)", result["inference"])

    def test_data_only_is_out_of_domain(self):
        result = evaluate_scenario(custom_scenario(work_type="data"), 120)
        self.assertFalse(result["facts"]["in_domain"])
        self.assertFalse(result["target"])
        self.assertIn("вне предметной области", result["rejected_reasons"][0])

    def test_square_matches_lecture_for_industrial_outlier(self):
        results = calculate(
            WEIGHTS,
            120,
            ["ml", "custom-0"],
            [custom_scenario(pay=0.0, biz=0.0, research=0.0, growth=0.0, format=0.0, grade="Junior")],
        )
        square = evaluate_square(results)
        ind = square["blocks"][0]
        truths = {row["letter"]: row["truth"] for row in ind["rows"]}
        # Как в лекции №2: A — ложь, E — ложь, I — истина, O — истина.
        self.assertEqual(truths, {"A": "Ложь", "E": "Ложь", "I": "Истина", "O": "Истина"})
        self.assertIn("Противоречий не обнаружено", square["consistency"])

    def test_data_only_is_excluded_from_square(self):
        results = calculate(
            WEIGHTS,
            120,
            ["ml", "custom-0"],
            [custom_scenario(work_type="data")],
        )
        square = evaluate_square(results)
        ind = square["blocks"][0]
        self.assertTrue(ind["available"])
        truths = {row["letter"]: row["truth"] for row in ind["rows"]}
        # Вне области вариант не должен ломать A/O-противоречие.
        self.assertEqual(truths["A"], "Истина")
        self.assertEqual(truths["O"], "Ложь")


if __name__ == "__main__":
    unittest.main()
