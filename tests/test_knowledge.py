import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from knowledge_base.knowledge import (
    CRITERIA,
    FORMAT_MEMBERSHIPS,
    RULES,
    SCENARIOS,
    THRESHOLDS,
    KnowledgeDataError,
    calculate,
    criterion_memberships,
    evaluate_scenario,
    evaluate_square,
    forward_chain,
    grade_acceptable,
    immediate_inferences,
    load_knowledge,
    salary_membership,
)
from knowledge_base.main import app


client = TestClient(app)
WEIGHTS = {criterion[0]: 20.0 for criterion in CRITERIA}


def custom_scenario(**overrides):
    base = {
        "id": "custom-0",
        "name": "Пользовательский путь",
        "track": "T_ind",
        "track_name": "Промышленный трек",
        "work_type": "model_lifecycle",
        "salary": 170,
        "biz": 90,
        "research": 55,
        "growth": 85,
        "format": "hybrid",
        "grade": "Middle",
    }
    base.update(overrides)
    return base


def valid_form(**overrides):
    data = {
        "desired_salary": "120",
        "pay_weight": "20",
        "biz_weight": "20",
        "research_weight": "20",
        "growth_weight": "20",
        "format_weight": "20",
        "selected_ids": ["ml"],
    }
    data.update(overrides)
    return data


def custom_form(name="Новый путь", **overrides):
    data = valid_form(
        selected_ids=[],
        custom_names=[name],
        custom_tracks=["T_ind"],
        custom_work_types=["model_lifecycle"],
        custom_grades=["Middle"],
        custom_salaries=["150"],
        custom_biz=["75"],
        custom_research=["60"],
        custom_growth=["80"],
        custom_formats=["hybrid"],
    )
    data.update(overrides)
    return data


class MembershipTests(unittest.TestCase):
    def test_salary_membership_is_monotonic_and_salary_is_not_normalized(self):
        values = [salary_membership(170, desired) for desired in (0, 60, 120, 170, 250, 400)]
        self.assertEqual(values, [1.0, 1.0, 1.0, 1.0, 0.68, 0.425])
        self.assertTrue(all(a >= b for a, b in zip(values, values[1:])))
        self.assertEqual([item["salary"] for item in SCENARIOS[:4]], [170, 160, 176, 180])

    def test_format_uses_categorical_membership_values(self):
        self.assertEqual(FORMAT_MEMBERSHIPS, {"office": 0, "hybrid": 0.5, "remote": 1})
        for format_name, expected in FORMAT_MEMBERSHIPS.items():
            scenario = custom_scenario(format=format_name)
            self.assertEqual(criterion_memberships(scenario, 120)["format"], expected)

    def test_linear_memberships_and_alpha_thresholds(self):
        scenario = custom_scenario(biz=60, growth=60, research=50)
        memberships = criterion_memberships(scenario, 120)
        self.assertAlmostEqual(memberships["biz"], THRESHOLDS["biz"])
        self.assertAlmostEqual(memberships["growth"], THRESHOLDS["growth"])
        self.assertAlmostEqual(memberships["research"], THRESHOLDS["research"])
        self.assertTrue(evaluate_scenario(scenario, 120)["facts"]["growth"])
        scenario["growth"] = 59.9
        self.assertFalse(evaluate_scenario(scenario, 120)["facts"]["growth"])

    def test_all_memberships_are_in_unit_interval(self):
        for scenario in SCENARIOS:
            for value in criterion_memberships(scenario, 120).values():
                self.assertGreaterEqual(value, 0)
                self.assertLessEqual(value, 1)

    def test_base_ranking_snapshot_matches_the_new_model(self):
        results = calculate(
            WEIGHTS,
            120,
            [scenario["id"] for scenario in SCENARIOS],
        )
        self.assertEqual(
            [item["id"] for item in results],
            ["ai_research", "ai", "ml", "mlops", "ai_infrastructure", "postgrad"],
        )
        self.assertTrue(all(item["target"] for item in results))

    def test_grade_requires_explicit_non_junior_value(self):
        for grade in ("", "Не указан", "не указана", "Junior", "Intern"):
            self.assertFalse(grade_acceptable(grade), grade)
        for grade in ("Middle", "Middle+", "Senior", "Исследователь"):
            self.assertTrue(grade_acceptable(grade), grade)
        self.assertFalse(evaluate_scenario(custom_scenario(grade=""), 120)["facts"]["grade_ok"])


class RulesAndInferenceTests(unittest.TestCase):
    def test_rules_are_declarative_and_growth_is_a_target_premise(self):
        self.assertEqual(len(RULES), 9)
        self.assertTrue(all("conditions" in rule and "conclusions" in rule for rule in RULES))
        self.assertTrue(all("when" not in rule for rule in RULES))
        for rule_id in ("П3", "П4"):
            rule = next(rule for rule in RULES if rule["id"] == rule_id)
            self.assertIn("growth", [condition["fact"] for condition in rule["conditions"]])

    def test_growth_grade_and_format_are_required_for_target(self):
        base = evaluate_scenario(custom_scenario(), 120)
        self.assertTrue(base["target"])
        for change in (
            {"growth": 20},
            {"grade": ""},
            {"grade": "Не указан"},
            {"format": "office"},
        ):
            result = evaluate_scenario(custom_scenario(**change), 120)
            self.assertFalse(result["target"], change)
            self.assertIn("Правило П3 не применимо", result["inference"])

    def test_academic_target_also_requires_growth(self):
        self.assertTrue(evaluate_scenario(SCENARIOS[-1], 120)["target"])
        result = evaluate_scenario({**SCENARIOS[-1], "growth": 20}, 120)
        self.assertFalse(result["target"])
        self.assertIn("Рост(x)", result["rejected_reasons"][0])

    def test_direct_forward_chaining_and_conflicts(self):
        result = evaluate_scenario(custom_scenario(), 120)
        self.assertIn("П3", result["fired_rules"])
        self.assertTrue(result["facts"]["target"])
        facts = {"ready": True, "target": False}
        rules = [{
            "id": "conflict-test",
            "conditions": [{"fact": "ready", "equals": True, "text": "ready"}],
            "conclusions": {"target": True},
        }]
        fired, conflicts = forward_chain(facts, rules)
        self.assertEqual([rule["id"] for rule in fired], ["conflict-test"])
        self.assertTrue(conflicts)
        self.assertIn("target уже False", conflicts[0])

    def test_out_of_domain_data_only_option_is_not_target(self):
        result = evaluate_scenario(custom_scenario(work_type="data_only"), 120)
        self.assertFalse(result["facts"]["in_domain"])
        self.assertFalse(result["target"])
        self.assertIn("вне предметной области", result["rejected_reasons"][0])

    def test_immediate_inference_applicability_and_truth(self):
        rows = immediate_inferences({"A": True, "E": False, "I": True, "O": False})
        conversion = [row for row in rows if row["method"] == "Обращение"]
        obversion = [row for row in rows if row["method"] == "Превращение"]
        contraposition = [row for row in rows if row["method"] == "Противопоставление предикату"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(conversion[0]["status"], "Ограниченно: при непустом S")
        self.assertEqual(conversion[-1]["truth"], "—")
        self.assertEqual(obversion[0]["truth"], "Истина")
        self.assertEqual(contraposition[2]["status"], "Не выполняется для I")
        self.assertEqual(contraposition[3]["truth"], "Ложь")
        false_a_rows = immediate_inferences(
            {"A": False, "E": False, "I": True, "O": True}
        )
        self.assertEqual(false_a_rows[0]["truth"], "Истина")
        self.assertEqual(false_a_rows[0]["status"], "Не выводится: исходное A ложно")

    def test_square_truths_and_witnesses_are_based_on_all_inputs(self):
        outcomes = [evaluate_scenario(scenario, 120) for scenario in SCENARIOS]
        square = evaluate_square(outcomes)
        self.assertEqual(len(square["blocks"]), 2)
        industrial = square["blocks"][0]
        academic = square["blocks"][1]
        self.assertTrue(industrial["available"])
        self.assertTrue(academic["available"])
        self.assertEqual(
            {row["letter"]: row["truth"] for row in industrial["rows"]},
            {"A": "Истина", "E": "Ложь", "I": "Истина", "O": "Ложь"},
        )
        self.assertIn("ML Engineer", next(row for row in industrial["rows"] if row["letter"] == "I")["witnesses"])
        self.assertIn("Противоречий не обнаружено", square["consistency"])
        self.assertIn("Аспирантура", square["blocks"][1]["rows"][2]["witnesses"])

    def test_square_excludes_out_of_domain_options_and_extra_pay_judgement_is_separate(self):
        outcomes = [
            evaluate_scenario(SCENARIOS[0], 120),
            evaluate_scenario(custom_scenario(work_type="data_only"), 120),
        ]
        square = evaluate_square(outcomes)
        industrial = square["blocks"][0]
        self.assertEqual({row["letter"]: row["truth"] for row in industrial["rows"]}["A"], "Истина")
        self.assertNotIn("Пользовательский путь", industrial["rows"][0]["witnesses"])
        self.assertEqual(square["o_pay"]["formula"], "∃x ∈ T_acad (InDomain(x) ∧ ¬Pay(x))")


class KnowledgeFileTests(unittest.TestCase):
    def test_json_loader_validates_default_knowledge(self):
        self.assertEqual(len(load_knowledge()["scenarios"]), 6)

    def test_json_loader_reports_invalid_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "kb.json"
            path.write_text(json.dumps({"criteria": []}), encoding="utf-8")
            with self.assertRaisesRegex(KnowledgeDataError, "отсутствует обязательный раздел"):
                load_knowledge(path)

    def test_json_loader_reports_invalid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "kb.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(KnowledgeDataError, "Некорректный JSON"):
                load_knowledge(path)


class RouteTests(unittest.TestCase):
    def test_home_route_renders_offline_interface(self):
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("ML Engineer", response.text)
        self.assertNotRegex(response.text, r"https?://|//cdn\.")

    def test_post_renders_recommendation_and_full_square_when_only_one_option_selected(self):
        response = client.post("/", data=valid_form())
        self.assertEqual(response.status_code, 200)
        self.assertIn("Рекомендация: ML Engineer", response.text)
        logic_section = response.text.split('class="panel logic-panel"', 1)[1]
        self.assertIn("MLOps Engineer", logic_section)
        self.assertIn("AI Research Engineer", logic_section)

    def test_post_requires_an_alternative_and_positive_weight_sum(self):
        no_alternatives = valid_form(selected_ids=[])
        response = client.post("/", data=no_alternatives)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Выберите хотя бы одну альтернативу", response.text)
        zero_weights = valid_form(
            selected_ids=[],
            pay_weight="0",
            biz_weight="0",
            research_weight="0",
            growth_weight="0",
            format_weight="0",
        )
        response = client.post("/", data=zero_weights)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Сумма весов критериев должна быть больше нуля", response.text)

    def test_post_validates_salary_weights_and_custom_numeric_ranges(self):
        invalid_salary = client.post("/", data=valid_form(desired_salary="-1"))
        self.assertEqual(invalid_salary.status_code, 200)
        self.assertIn("не меньше 0", invalid_salary.text)
        invalid_weights = client.post("/", data=valid_form(pay_weight="-2"))
        self.assertEqual(invalid_weights.status_code, 200)
        self.assertIn("Значение должно быть не меньше 0", invalid_weights.text)
        invalid_score = client.post("/", data=custom_form(custom_biz=["101"]))
        self.assertEqual(invalid_score.status_code, 200)
        self.assertIn("не больше 100", invalid_score.text)
        non_finite = client.post("/", data=valid_form(desired_salary="NaN"))
        self.assertEqual(non_finite.status_code, 200)
        self.assertIn("конечное число", non_finite.text)

    def test_post_rejects_invalid_custom_categories(self):
        response = client.post(
            "/",
            data=custom_form(
                custom_tracks=["T_hybrid"],
                custom_work_types=["freelance"],
                custom_formats=["remote-office"],
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Выберите допустимый трек", response.text)
        self.assertIn("Выберите допустимый тип работы", response.text)
        self.assertIn("Выберите офис, гибрид или удалёнку", response.text)

    def test_post_preserves_input_and_reports_empty_or_duplicate_custom_names(self):
        empty_name = client.post("/", data=custom_form(name="  "))
        self.assertEqual(empty_name.status_code, 200)
        self.assertIn("Введите название направления", empty_name.text)
        duplicate = custom_form(
            custom_names=["Новое направление", " новое направление "],
            custom_tracks=["T_ind", "T_ind"],
            custom_work_types=["model_lifecycle", "model_lifecycle"],
            custom_grades=["Middle", "Middle"],
            custom_salaries=["150", "160"],
            custom_biz=["75", "80"],
            custom_research=["60", "65"],
            custom_growth=["80", "85"],
            custom_formats=["hybrid", "remote"],
        )
        response = client.post("/", data=duplicate)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Название должно быть уникальным", response.text)
        self.assertIn("новое направление", response.text)

    def test_unselected_custom_alternative_is_still_in_square(self):
        form = custom_form(name="Пользовательский исследовательский путь")
        form["selected_ids"] = ["ml"]
        response = client.post("/", data=form)
        self.assertEqual(response.status_code, 200)
        logic_section = response.text.split('class="panel logic-panel"', 1)[1]
        self.assertIn("Пользовательский исследовательский путь", logic_section)


if __name__ == "__main__":
    unittest.main()
