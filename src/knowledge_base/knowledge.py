"""База знаний и механизм принятия решений."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


DATA_PATH = Path(__file__).resolve().parent / "data" / "kb.json"
EXPECTED_CRITERIA = {"pay", "biz", "research", "growth", "format"}
EXPECTED_THRESHOLDS = EXPECTED_CRITERIA
EXPECTED_TRACKS = {"T_ind", "T_acad"}
EXPECTED_FORMATS = {"office", "hybrid", "remote"}
EXPECTED_WORK_TYPES = {"model_lifecycle", "data_only"}
EXPECTED_SCENARIO_IDS = {
    "ml", "ai", "mlops", "ai_infrastructure", "ai_research", "postgrad"
}


class KnowledgeDataError(ValueError):
    """Raised when the declarative knowledge base is invalid."""


def _validate_data(data: Any, source: Path) -> dict[str, Any]:
    def fail(message: str) -> None:
        raise KnowledgeDataError(f"Ошибка базы знаний {source}: {message}")

    if not isinstance(data, dict):
        fail("корень JSON должен быть объектом")
    for key in ("criteria", "thresholds", "membership", "tracks", "work_types",
                "scenarios", "rules", "defaults", "concepts", "predicates",
                "hard_criteria"):
        if key not in data:
            fail(f"отсутствует обязательный раздел «{key}»")
    criteria = data["criteria"]
    if not isinstance(criteria, list) or len(criteria) != len(EXPECTED_CRITERIA) or {
        row.get("key") for row in criteria if isinstance(row, dict)
    } != EXPECTED_CRITERIA:
        fail("criteria должен содержать ровно pay, biz, research, growth, format")
    thresholds = data["thresholds"]
    if not isinstance(thresholds, dict) or set(thresholds) != EXPECTED_THRESHOLDS:
        fail("thresholds должен содержать пороги для всех критериев")
    for key, threshold in thresholds.items():
        if not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1:
            fail(f"порог {key} должен быть числом от 0 до 1")
    try:
        if data["membership"]["pay"]["kind"] != "salary_ratio":
            fail("membership.pay.kind должен быть salary_ratio")
        linear = data["membership"]["linear"]
        for key in ("biz", "research", "growth"):
            spec = linear[key]
            if not (0 <= spec["low"] < spec["high"] <= 100):
                fail(f"неверные границы линейной функции {key}")
        formats = data["membership"]["formats"]
        if set(formats) != EXPECTED_FORMATS:
            fail("formats должен содержать office, hybrid и remote")
        if any(
            not isinstance(item["label"], str)
            or not isinstance(item["membership"], (int, float))
            or not math.isfinite(item["membership"])
            or not 0 <= item["membership"] <= 1
            for item in formats.values()
        ):
            fail("значения μ для форматов должны быть от 0 до 1")
    except (KeyError, TypeError) as error:
        fail(f"неверная схема membership: {error}")
    if not isinstance(data["scenarios"], list) or {
        scenario.get("id") for scenario in data["scenarios"] if isinstance(scenario, dict)
    } != EXPECTED_SCENARIO_IDS:
        fail("scenarios должен содержать шесть встроенных альтернатив из задания")
    scenario_ids: set[str] = set()
    required_scenario = {
        "id", "name", "track", "work_type", "salary", "biz",
        "research", "growth", "format", "grade",
    }
    for scenario in data["scenarios"]:
        if not isinstance(scenario, dict) or not required_scenario <= set(scenario):
            fail("каждая альтернатива должна содержать все поля сценария")
        if (
            not isinstance(scenario["id"], str)
            or not scenario["id"]
            or not isinstance(scenario["name"], str)
            or not scenario["name"].strip()
        ):
            fail("id и название альтернативы должны быть непустыми строками")
        if scenario["id"] in scenario_ids:
            fail(f"повторяется id альтернативы {scenario['id']!r}")
        scenario_ids.add(scenario["id"])
        if not isinstance(scenario["track"], str) or scenario["track"] not in EXPECTED_TRACKS:
            fail(f"недопустимый трек в альтернативе {scenario['id']}")
        if not isinstance(scenario["work_type"], str) or scenario["work_type"] not in EXPECTED_WORK_TYPES:
            fail(f"недопустимый тип работы в альтернативе {scenario['id']}")
        if not isinstance(scenario["format"], str) or scenario["format"] not in EXPECTED_FORMATS:
            fail(f"недопустимый формат в альтернативе {scenario['id']}")
        if not isinstance(scenario["grade"], str):
            fail(f"grade должен быть строкой в альтернативе {scenario['id']}")
        for field in ("salary", "biz", "research", "growth"):
            value = scenario[field]
            minimum = 0 if field == "salary" else 0
            maximum = None if field == "salary" else 100
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum or (
                maximum is not None and value > maximum
            ):
                fail(f"неверное значение {field} у альтернативы {scenario['id']}")
    if not isinstance(data["rules"], list) or len(data["rules"]) != 9:
        fail("rules должен содержать девять правил П1–П9")
    rule_ids: set[str] = set()
    for rule in data["rules"]:
        if not isinstance(rule, dict) or not {"id", "text", "conditions", "conclusions"} <= set(rule):
            fail("каждое правило должно содержать id, text, conditions и conclusions")
        if not isinstance(rule["id"], str) or not isinstance(rule["text"], str):
            fail("id и text каждого правила должны быть строками")
        if rule["id"] in rule_ids:
            fail(f"повторяется id правила {rule['id']!r}")
        if not rule["conditions"] or not rule["conclusions"]:
            fail(f"у правила {rule['id']} должны быть условия и заключения")
        if any(
            not isinstance(condition, dict)
            or not {"fact", "equals", "text"} <= set(condition)
            or not isinstance(condition["fact"], str)
            or not isinstance(condition["equals"], bool)
            or not isinstance(condition["text"], str)
            for condition in rule["conditions"]
        ):
            fail(f"неверное условие правила {rule['id']}")
        if not isinstance(rule["conclusions"], dict) or any(
            not isinstance(key, str) or not isinstance(value, bool)
            for key, value in rule["conclusions"].items()
        ):
            fail(f"неверные заключения правила {rule['id']}")
        rule_ids.add(rule["id"])
    if rule_ids != {f"П{number}" for number in range(1, 10)}:
        fail("идентификаторы правил должны быть П1–П9")
    defaults = data["defaults"]
    if not isinstance(defaults, dict):
        fail("defaults должен быть объектом")
    if not isinstance(defaults.get("weights"), dict) or set(defaults["weights"]) != EXPECTED_CRITERIA:
        fail("значения defaults.weights должны быть указаны для всех критериев")
    if (
        not isinstance(defaults.get("desired_salary"), (int, float))
        or not math.isfinite(defaults["desired_salary"])
        or defaults["desired_salary"] < 0
        or any(
            not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
            for value in defaults["weights"].values()
        )
    ):
        fail("значения по умолчанию для зарплаты и весов должны быть конечными и неотрицательными")
    if not isinstance(defaults.get("selected_ids"), list) or not set(
        defaults["selected_ids"]
    ) <= scenario_ids:
        fail("defaults.selected_ids должен ссылаться на встроенные альтернативы")
    return data


def load_knowledge(path: Path | str | None = None) -> dict[str, Any]:
    source = Path(path) if path is not None else DATA_PATH
    try:
        with source.open(encoding="utf-8") as file:
            data = json.load(file)
    except OSError as error:
        raise KnowledgeDataError(f"Не удалось прочитать базу знаний {source}: {error}") from error
    except json.JSONDecodeError as error:
        raise KnowledgeDataError(
            f"Некорректный JSON базы знаний {source}, строка {error.lineno}: {error.msg}"
        ) from error
    return _validate_data(data, source)


KB_DATA = load_knowledge()
CRITERIA = tuple(
    (row["key"], row["predicate"], row["label"]) for row in KB_DATA["criteria"]
)
SCENARIOS = tuple(
    {
        **scenario,
        "track_name": KB_DATA["tracks"][scenario["track"]],
    }
    for scenario in KB_DATA["scenarios"]
)
THRESHOLDS = KB_DATA["thresholds"]
MEMBERSHIP_SPECS = KB_DATA["membership"]["linear"]
FORMAT_MEMBERSHIPS = {
    key: value["membership"] for key, value in KB_DATA["membership"]["formats"].items()
}
RULES = KB_DATA["rules"]
RULE_BY_ID = {rule["id"]: rule for rule in RULES}
CRITERIA_SHORT = {criterion[0]: criterion[1] for criterion in CRITERIA}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def linear_membership(value: float, low: float, high: float) -> float:
    if high <= low:
        return 1.0 if value >= high else 0.0
    return clamp((value - low) / (high - low))


def offered_salary(scenario: dict[str, Any]) -> float:
    return float(scenario["salary"])


def salary_membership(offered: float, desired: float) -> float:
    if desired <= 0:
        return 1.0
    return clamp(offered / desired)


def criterion_memberships(
    scenario: dict[str, Any], desired_salary: float
) -> dict[str, float]:
    memberships = {
        "pay": salary_membership(offered_salary(scenario), desired_salary),
        "format": FORMAT_MEMBERSHIPS[scenario["format"]],
    }
    for key, spec in MEMBERSHIP_SPECS.items():
        memberships[key] = linear_membership(
            float(scenario[key]), float(spec["low"]), float(spec["high"])
        )
    return memberships


def grade_acceptable(grade: str) -> bool:
    text = (grade or "").strip().lower()
    if not text or text in {"не указан", "не указана"}:
        return False
    return not any(
        token in text
        for token in ("junior", "джун", "стажер", "стажёр", "intern", "не указан")
    )


def build_facts(
    scenario: dict[str, Any], memberships: dict[str, float]
) -> dict[str, Any]:
    is_data_only = scenario.get("work_type") == "data_only"
    pay_ok = memberships["pay"] >= THRESHOLDS["pay"]
    biz_ok = memberships["biz"] >= THRESHOLDS["biz"]
    research_ok = memberships["research"] >= THRESHOLDS["research"]
    growth_ok = memberships["growth"] >= THRESHOLDS["growth"]
    format_ok = memberships["format"] >= THRESHOLDS["format"]
    return {
        "track_ind": scenario.get("track") == "T_ind",
        "track_acad": scenario.get("track") == "T_acad",
        "data_only": is_data_only,
        "in_domain": not is_data_only,
        "pay": pay_ok,
        "biz": biz_ok,
        "research": research_ok,
        "growth": growth_ok,
        "format": format_ok,
        "grade_ok": grade_acceptable(str(scenario.get("grade", ""))),
        "pay_and_biz": pay_ok and biz_ok,
        "target": None,
        "witness_i_ind": None,
        "witness_i_acad": None,
        "witness_o_ind": None,
        "witness_o_acad": None,
        "witness_o_pay": None,
    }


def forward_chain(
    facts: dict[str, Any], rules: list[dict[str, Any]] | None = None
) -> tuple[list[dict[str, Any]], list[str]]:
    fired: list[dict[str, Any]] = []
    conflicts: list[str] = []
    fired_ids: set[str] = set()
    rule_set = RULES if rules is None else rules
    changed = True
    while changed:
        changed = False
        for rule in rule_set:
            if rule["id"] in fired_ids:
                continue
            if not all(
                facts.get(condition["fact"]) == condition["equals"]
                for condition in rule["conditions"]
            ):
                continue
            for key, value in rule["conclusions"].items():
                current = facts.get(key)
                if current is not None and current != value:
                    conflicts.append(
                        f"{rule['id']}: {key} уже {current}, правило требует {value}"
                    )
                elif current != value:
                    facts[key] = value
                    changed = True
            fired.append(rule)
            fired_ids.add(rule["id"])
    return fired, conflicts


def _truth(value: bool) -> str:
    return "истина" if value else "ложь"


def fact_labels(
    scenario: dict[str, Any],
    memberships: dict[str, float],
    facts: dict[str, Any],
) -> dict[str, str]:
    return {
        "track_ind": f"Промышленный трек(x) — {_truth(facts['track_ind'])}",
        "track_acad": f"Академический трек(x) — {_truth(facts['track_acad'])}",
        "data_only": f"Только данные(x) — {_truth(facts['data_only'])}",
        "in_domain": f"В предметной области(x) — {_truth(facts['in_domain'])}",
        "pay": f"Оплата(x): μ={memberships['pay']:.2f} ≥ {THRESHOLDS['pay']:.2f} — {_truth(facts['pay'])}",
        "biz": f"Бизнес-задачи(x): μ={memberships['biz']:.2f} ≥ {THRESHOLDS['biz']:.2f} — {_truth(facts['biz'])}",
        "research": f"Исследовательская работа(x): μ={memberships['research']:.2f} ≥ {THRESHOLDS['research']:.2f} — {_truth(facts['research'])}",
        "growth": f"Рост(x): μ={memberships['growth']:.2f} ≥ {THRESHOLDS['growth']:.2f} — {_truth(facts['growth'])}",
        "format": f"Формат(x): μ={memberships['format']:.2f} ≥ {THRESHOLDS['format']:.2f} — {_truth(facts['format'])}",
        "grade_ok": f"Допустимый грейд(x) ({scenario.get('grade') or 'не указан'}) — {_truth(facts['grade_ok'])}",
        "pay_and_biz": f"Оплата(x) ∧ Бизнес-задачи(x) — {_truth(facts['pay_and_biz'])}",
        "target": f"Целевой путь(x) — {_truth(bool(facts['target']))}",
    }


def format_premises(
    rule: dict[str, Any], facts: dict[str, Any], labels: dict[str, str]
) -> list[dict[str, Any]]:
    rows = []
    for condition in rule["conditions"]:
        key = condition["fact"]
        rows.append(
            {
                "text": labels.get(
                    key,
                    f"{condition['text']} — {_truth(facts.get(key) == condition['equals'])}",
                ),
                "truth": facts.get(key) == condition["equals"],
            }
        )
    return rows


def evaluate_scenario(scenario: dict[str, Any], desired_salary: float) -> dict[str, Any]:
    memberships = criterion_memberships(scenario, desired_salary)
    facts = build_facts(scenario, memberships)
    labels = fact_labels(scenario, memberships, facts)
    fired, conflicts = forward_chain(facts)
    target = bool(facts["target"])
    target_rule = RULE_BY_ID["П3"] if facts["track_ind"] else RULE_BY_ID["П4"]
    target_rows = format_premises(target_rule, facts, labels)
    failed = [row["text"] for row in target_rows if not row["truth"]]

    witnesses: list[str] = []
    for key, description in (
        ("witness_i_ind", "I (промышленный трек)"),
        ("witness_o_ind", "O (промышленный трек)"),
        ("witness_i_acad", "I (академический трек)"),
        ("witness_o_acad", "O (академический трек)"),
        ("witness_o_pay", "O (оплата, академический трек)"),
    ):
        if facts[key]:
            witnesses.append(description)

    if not facts["in_domain"]:
        premises = [
            "✓ Только данные(x) — истина",
            "✗ В предметной области(x) — ложь",
            "✓ ¬Целевой путь(x) — истина",
        ]
        inference = "П1 и П2: вариант только с работой над данными находится вне предметной области и не является целевым."
        judgement = "Вне универсума рассматриваемых путей; суждения A/E/I/O к этому варианту не применяются."
        rejected = ["Работа только с данными — вне предметной области."]
    else:
        premises = [
            ("✓ " if row["truth"] else "✗ ") + row["text"] for row in target_rows
        ]
        if target:
            inference = f"Сработало правило {target_rule['id']}: все посылки истинны ⇒ Целевой путь(x)."
            rejected = []
        else:
            inference = (
                f"Правило {target_rule['id']} не применимо: "
                + "; ".join(failed)
                + " ⇒ целевой путь не подтверждён."
            )
            rejected = failed or ["Ни одно правило не подтвердило целевой путь."]
        judgement = (
            "; ".join(witnesses)
            if witnesses
            else "Вариант не является свидетелем частных суждений I/O."
        )
        judgement += "; Целевой путь — " + _truth(target) + "."
    if conflicts:
        inference += " Конфликты правил: " + "; ".join(conflicts) + "."

    return {
        **scenario,
        "memberships": memberships,
        "facts": facts,
        "fired_rules": [rule["id"] for rule in fired],
        "conflicts": conflicts,
        "target": target,
        "premises": premises,
        "inference": inference,
        "judgement": judgement,
        "witnesses": witnesses,
        "rejected_reasons": rejected,
    }


SQUARE_FORMULAS = {
    "ind": {
        "A": "∀x ∈ T_ind (InDomain(x) → (Pay(x) ∧ BizTask(x)))",
        "E": "∀x ∈ T_ind (InDomain(x) → ¬(Pay(x) ∧ BizTask(x)))",
        "I": "∃x ∈ T_ind (InDomain(x) ∧ Pay(x) ∧ BizTask(x))",
        "O": "∃x ∈ T_ind (InDomain(x) ∧ ¬(Pay(x) ∧ BizTask(x)))",
    },
    "acad": {
        "A": "∀x ∈ T_acad (InDomain(x) → ResearchTask(x))",
        "E": "∀x ∈ T_acad (InDomain(x) → ¬ResearchTask(x))",
        "I": "∃x ∈ T_acad (InDomain(x) ∧ ResearchTask(x))",
        "O": "∃x ∈ T_acad (InDomain(x) ∧ ¬ResearchTask(x))",
    },
}

IMMEDIATE_INFERENCES = {
    "conversion": {
        "A": ("I", "Некоторые P являются S", "Ограниченно: при непустом S"),
        "E": ("E", "Ни один P не является S", "Применимо"),
        "I": ("I", "Некоторые P являются S", "Применимо"),
        "O": (None, "—", "Не выполняется для O"),
    },
    "obversion": {
        "A": ("E", "Ни один S не является не-P", "Применимо"),
        "E": ("A", "Все S являются не-P", "Применимо"),
        "I": ("O", "Некоторые S не являются не-P", "Применимо"),
        "O": ("I", "Некоторые S являются не-P", "Применимо"),
    },
    "contraposition": {
        "A": ("E", "Ни один не-P не является S", "Применимо"),
        "E": ("A", "Все P являются не-S", "Применимо"),
        "I": (None, "—", "Не выполняется для I"),
        "O": ("I", "Некоторые не-P являются S", "Применимо"),
    },
}
INFERENCE_LABELS = {
    "conversion": "Обращение",
    "obversion": "Превращение",
    "contraposition": "Противопоставление предикату",
}


def immediate_inferences(block_values: dict[str, bool]) -> list[dict[str, str]]:
    rows = []
    nonempty = block_values is not None
    for method, mapping in IMMEDIATE_INFERENCES.items():
        for source in ("A", "E", "I", "O"):
            destination, derived, applicability = mapping[source]
            source_truth = block_values[source]
            if destination is None:
                truth = "—"
                status = applicability
            elif method == "conversion" and source == "A" and not nonempty:
                truth = "—"
                status = "Не применимо: класс субъекта пуст"
            elif method == "conversion" and source == "A":
                truth = "Истина" if block_values[destination] else "Ложь"
                if source_truth:
                    status = applicability
                else:
                    status = "Не выводится: исходное A ложно"
            else:
                truth = "Истина" if source_truth else "Ложь"
                status = applicability
            rows.append(
                {
                    "source": source,
                    "method": INFERENCE_LABELS[method],
                    "derived": f"{destination}: {derived}" if destination else derived,
                    "truth": truth,
                    "status": status,
                }
            )
    return rows


def _square_block(
    title: str,
    items: list[dict[str, Any]],
    predicate,
    formulas: dict[str, str],
) -> dict[str, Any]:
    if not items:
        return {
            "title": title,
            "available": False,
            "note": "Нет альтернатив этого трека в предметной области — квадрат не строится.",
            "rows": [],
            "values": {},
            "inferences": [],
        }
    values = [bool(predicate(item)) for item in items]
    truth = {
        "A": all(values),
        "E": all(not value for value in values),
        "I": any(values),
        "O": any(not value for value in values),
    }
    witness_values = {
        "I": [item["name"] for item in items if predicate(item)],
        "O": [item["name"] for item in items if not predicate(item)],
    }
    rows = [
        {
            "letter": letter,
            "formula": formulas[letter],
            "truth": "Истина" if truth[letter] else "Ложь",
            "witnesses": witness_values.get(letter, []),
        }
        for letter in ("A", "E", "I", "O")
    ]
    return {
        "title": title,
        "available": True,
        "note": "",
        "rows": rows,
        "values": truth,
        "inferences": immediate_inferences(truth),
    }


def _check_consistency(blocks: list[dict[str, Any]]) -> str:
    if not any(block["available"] for block in blocks):
        return "Нет альтернатив в предметной области — проверять непротиворечивость не на чем."
    problems = []
    for block in blocks:
        if not block["available"]:
            continue
        values = block["values"]
        name = block["title"]
        if values["A"] == values["O"]:
            problems.append(f"{name}: A и O должны быть противоречащими")
        if values["E"] == values["I"]:
            problems.append(f"{name}: E и I должны быть противоречащими")
        if values["A"] and values["E"]:
            problems.append(f"{name}: A и E не могут быть одновременно истинными")
        if not values["I"] and not values["O"]:
            problems.append(f"{name}: I и O не могут быть одновременно ложными")
        if values["A"] and not values["I"]:
            problems.append(f"{name}: из A должна следовать I")
        if values["E"] and not values["O"]:
            problems.append(f"{name}: из E должно следовать O")
    if problems:
        return "Обнаружены противоречия: " + "; ".join(problems) + "."
    return (
        "Противоречий не обнаружено: A/O и E/I — противоречащие, "
        "A/E — противные, I/O — подпротивные; субординация A→I, E→O выполняется."
    )


def evaluate_square(results: list[dict[str, Any]]) -> dict[str, Any]:
    in_domain = [item for item in results if item["facts"]["in_domain"]]
    ind_items = [item for item in in_domain if item["facts"]["track_ind"]]
    acad_items = [item for item in in_domain if item["facts"]["track_acad"]]
    ind_block = _square_block(
        "Промышленный трек",
        ind_items,
        lambda item: item["facts"]["pay"] and item["facts"]["biz"],
        SQUARE_FORMULAS["ind"],
    )
    acad_block = _square_block(
        "Академический трек",
        acad_items,
        lambda item: item["facts"]["research"],
        SQUARE_FORMULAS["acad"],
    )
    if acad_items:
        o_pay = {
            "formula": "∃x ∈ T_acad (InDomain(x) ∧ ¬Pay(x))",
            "truth": "Истина" if any(not item["facts"]["pay"] for item in acad_items) else "Ложь",
            "note": "Дополнительное суждение лекции; оно не входит в квадрат академического блока.",
        }
    else:
        o_pay = {
            "formula": "∃x ∈ T_acad (InDomain(x) ∧ ¬Pay(x))",
            "truth": "—",
            "note": "Нет академических альтернатив для проверки.",
        }
    blocks = [ind_block, acad_block]
    return {
        "blocks": blocks,
        "consistency": _check_consistency(blocks),
        "o_pay": o_pay,
    }


def _membership_details(
    scenario: dict[str, Any],
    memberships: dict[str, float],
    weights: dict[str, float],
    weight_sum: float,
    desired_salary: float,
) -> list[dict[str, Any]]:
    rows = []
    for key, predicate, label in CRITERIA:
        mu = memberships[key]
        threshold = THRESHOLDS[key]
        weight = weights[key]
        if key == "pay":
            params = (
                f"Зарплата {scenario['salary']:g}; желаемая {desired_salary:g}; "
                "μ = min(1, предложение / желаемая)"
            )
        elif key == "format":
            params = f"{KB_DATA['membership']['formats'][scenario['format']]['label']} → μ = {mu:.2f}"
        else:
            spec = MEMBERSHIP_SPECS[key]
            params = (
                f"{spec['formula']} (low = {spec['low']:g}, high = {spec['high']:g}); "
                f"оценка {scenario[key]:g}/100"
            )
        rows.append(
            {
                "key": key,
                "label": predicate,
                "description": label,
                "mu": round(mu, 3),
                "threshold": threshold,
                "margin": round(mu - threshold, 3),
                "weight": round(weight, 2),
                "contribution": round(mu * weight / weight_sum, 3) if weight_sum else 0.0,
                "params": params,
            }
        )
    return rows


def calculate(
    weights: dict[str, float],
    desired_salary: float,
    selected_ids: list[str],
    custom_scenarios: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    available = [*SCENARIOS, *(custom_scenarios or [])]
    considered = [scenario for scenario in available if scenario["id"] in selected_ids]
    normalized_weights = {
        criterion[0]: max(0.0, float(weights.get(criterion[0], 0.0)))
        for criterion in CRITERIA
    }
    weight_sum = sum(normalized_weights.values())
    results = []
    for scenario in considered:
        item = evaluate_scenario(scenario, desired_salary)
        memberships = item["memberships"]
        score = (
            sum(
                memberships[criterion[0]] * normalized_weights[criterion[0]]
                for criterion in CRITERIA
            )
            / weight_sum
            if weight_sum
            else 0.0
        )
        item["membership"] = round(clamp(score), 3)
        item["salary_membership"] = round(memberships["pay"], 3)
        item["membership_rows"] = _membership_details(
            scenario, memberships, normalized_weights, weight_sum, desired_salary
        )
        results.append(item)
    results.sort(
        key=lambda item: (bool(item["target"]), item["membership"]),
        reverse=True,
    )
    return results


def knowledge_summary() -> dict[str, Any]:
    return {
        "concepts": KB_DATA["concepts"],
        "predicates": KB_DATA["predicates"],
        "thresholds": [
            f"{CRITERIA_SHORT[key]}: α = {value:.2f}"
            for key, value in THRESHOLDS.items()
        ],
        "formats": [
            f"{value['label']}: μ = {value['membership']:.2f}"
            for value in KB_DATA["membership"]["formats"].values()
        ],
        "functions": [
            KB_DATA["membership"]["pay"]["formula"],
            *(
                f"{CRITERIA_SHORT[key]}: {spec['formula']}"
                for key, spec in KB_DATA["membership"]["linear"].items()
            ),
        ],
        "rules": [{"id": rule["id"], "text": rule["text"]} for rule in RULES],
        "note": (
            "База знаний загружается из kb.json и обрабатывается декларативным "
            "интерпретатором прямого вывода."
        ),
    }


KB = knowledge_summary()
