"""База знаний и механизм принятия решений.

Модуль намеренно небольшой: понятия, факты, правила, нечёткие функции
принадлежности и прямой вывод. Никаких внешних библиотек и БД.
"""

from __future__ import annotations


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def triangular_membership(value: float, low: float, center: float, high: float) -> float:
    """Оставлено как общая функция принадлежности (обратная совместимость)."""
    if value <= low or value >= high:
        return 0.0
    if value == center:
        return 1.0
    if value < center:
        return (value - low) / (center - low)
    return (high - value) / (high - center)


CRITERIA = (
    ("pay", "Оплата", "Уровень оплаты"),
    ("biz", "Бизнес‑задачи", "Влияние на задачи бизнеса"),
    ("research", "Исследовательская работа", "Интерес к научным задачам"),
    ("growth", "Рост", "Карьерный рост"),
    ("format", "Формат", "Гибрид или удалённая работа"),
)

SCENARIOS = (
    {
        "id": "ml",
        "name": "Инженер машинного обучения",
        "track": "T_ind",
        "track_name": "Промышленный трек",
        "pay": 0.85,
        "biz": 0.90,
        "research": 0.45,
        "growth": 0.80,
        "format": 0.85,
        "grade": "Средний и выше",
    },
    {
        "id": "ai",
        "name": "Инженер искусственного интеллекта",
        "track": "T_ind",
        "track_name": "Промышленный трек",
        "pay": 0.80,
        "biz": 0.95,
        "research": 0.55,
        "growth": 0.85,
        "format": 0.80,
        "grade": "Средний и выше",
    },
    {
        "id": "mlops",
        "name": "Инженер операций машинного обучения",
        "track": "T_ind",
        "track_name": "Промышленный трек",
        "pay": 0.88,
        "biz": 0.80,
        "research": 0.25,
        "growth": 0.75,
        "format": 0.90,
        "grade": "Средний и выше",
    },
    {
        "id": "postgrad",
        "name": "Аспирантура",
        "track": "T_acad",
        "track_name": "Академический трек",
        "pay": 0.35,
        "biz": 0.20,
        "research": 0.95,
        "growth": 0.70,
        "format": 0.60,
        "grade": "Исследователь",
    },
)

# Пороги α-среза: превращают нечёткую оценку в чёткий предикат.
THRESHOLDS = {
    "pay": 0.70,
    "biz": 0.60,
    "research": 0.60,
    "growth": 0.60,
    "format": 0.50,
}

# Настроение функций принадлежности для «высокого» уровня критерия.
MEMBERSHIP_SPECS = {
    "biz": (30.0, 80.0),
    "research": (20.0, 70.0),
    "growth": (30.0, 80.0),
    "format": (40.0, 80.0),
}

CRITERIA_SHORT = {key: predicate for key, predicate, _label in CRITERIA}


def linear_membership(value: float, low: float, high: float) -> float:
    """Линейная функция принадлежности нечёткому множеству «высокий уровень»."""
    if high <= low:
        return 1.0 if value >= high else 0.0
    return clamp((value - low) / (high - low))


def offered_salary(scenario: dict) -> float:
    """Переводит нормированную оценку оплаты в условную зарплату."""
    return float(scenario["pay"]) * 200.0


def salary_membership(offered: float, desired: float) -> float:
    """Степень соответствия предложения желаемой оплате.

    Функция монотонна: чем выше предложение, тем не меньше μ; желаемая
    зарплата 0 означает «подходит любое предложение».
    """
    if desired <= 0:
        return 1.0
    if offered >= desired:
        return 1.0
    return clamp(offered / desired)


def criterion_memberships(scenario: dict, desired_salary: float) -> dict[str, float]:
    memberships = {
        "pay": salary_membership(offered_salary(scenario), desired_salary),
    }
    for key, (low, high) in MEMBERSHIP_SPECS.items():
        raw = float(scenario[key]) * 100.0
        memberships[key] = linear_membership(raw, low, high)
    return memberships


def grade_acceptable(grade: str) -> bool:
    text = (grade or "").strip().lower()
    if not text or text in {"не указан", "не указана"}:
        return True
    return not any(token in text for token in ("junior", "джун", "стажер", "стажёр"))


def build_facts(scenario: dict, memberships: dict[str, float]) -> dict:
    work_type = str(scenario.get("work_type", "full"))
    data_only = work_type == "data"
    pay_ok = memberships["pay"] >= THRESHOLDS["pay"]
    biz_ok = memberships["biz"] >= THRESHOLDS["biz"]
    research_ok = memberships["research"] >= THRESHOLDS["research"]
    growth_ok = memberships["growth"] >= THRESHOLDS["growth"]
    format_ok = memberships["format"] >= THRESHOLDS["format"]
    grade_ok = grade_acceptable(str(scenario.get("grade", "")))
    return {
        "track_ind": scenario.get("track") == "T_ind",
        "track_acad": scenario.get("track") == "T_acad",
        "data_only": data_only,
        "in_domain": not data_only,
        "pay": pay_ok,
        "biz": biz_ok,
        "research": research_ok,
        "growth": growth_ok,
        "format": format_ok,
        "grade_ok": grade_ok,
        "pay_and_biz": pay_ok and biz_ok,
        "target": None,
        "witness_i_ind": None,
        "witness_i_acad": None,
        "witness_o_ind": None,
        "witness_o_acad": None,
        "witness_o_pay": None,
    }


RULES = [
    {
        "id": "П1",
        "text": "Только данные(x) → ¬В предметной области(x)",
        "when": lambda f: f["data_only"],
        "premises": [("data_only", True, "Только данные(x)")],
        "then": {"in_domain": False},
    },
    {
        "id": "П2",
        "text": "¬В предметной области(x) → ¬Целевой путь(x)",
        "when": lambda f: not f["in_domain"],
        "premises": [("in_domain", False, "В предметной области(x)")],
        "then": {"target": False},
    },
    {
        "id": "П3",
        "text": "Промышленный трек(x) ∧ В предметной области(x) ∧ Оплата(x) ∧ Бизнес-задачи(x) ∧ Формат(x) ∧ Допустимый грейд(x) → Целевой путь(x)",
        "when": lambda f: (
            f["track_ind"]
            and f["in_domain"]
            and f["pay"]
            and f["biz"]
            and f["format"]
            and f["grade_ok"]
        ),
        "premises": [
            ("track_ind", True, "Промышленный трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("pay", True, "Оплата(x)"),
            ("biz", True, "Бизнес-задачи(x)"),
            ("format", True, "Формат(x)"),
            ("grade_ok", True, "Допустимый грейд(x)"),
        ],
        "then": {"target": True},
    },
    {
        "id": "П4",
        "text": "Академический трек(x) ∧ В предметной области(x) ∧ Исследовательская работа(x) ∧ Формат(x) ∧ Допустимый грейд(x) → Целевой путь(x)",
        "when": lambda f: (
            f["track_acad"]
            and f["in_domain"]
            and f["research"]
            and f["format"]
            and f["grade_ok"]
        ),
        "premises": [
            ("track_acad", True, "Академический трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("research", True, "Исследовательская работа(x)"),
            ("format", True, "Формат(x)"),
            ("grade_ok", True, "Допустимый грейд(x)"),
        ],
        "then": {"target": True},
    },
    {
        "id": "П5",
        "text": "Промышленный трек(x) ∧ В предметной области(x) ∧ Оплата(x) ∧ Бизнес-задачи(x) → I (промышленный трек)",
        "when": lambda f: f["track_ind"] and f["in_domain"] and f["pay_and_biz"],
        "premises": [
            ("track_ind", True, "Промышленный трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("pay_and_biz", True, "Оплата(x) ∧ Бизнес-задачи(x)"),
        ],
        "then": {"witness_i_ind": True},
    },
    {
        "id": "П6",
        "text": "Академический трек(x) ∧ В предметной области(x) ∧ Исследовательская работа(x) → I (академический трек)",
        "when": lambda f: f["track_acad"] and f["in_domain"] and f["research"],
        "premises": [
            ("track_acad", True, "Академический трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("research", True, "Исследовательская работа(x)"),
        ],
        "then": {"witness_i_acad": True},
    },
    {
        "id": "П7",
        "text": "Промышленный трек(x) ∧ В предметной области(x) ∧ ¬(Оплата(x) ∧ Бизнес-задачи(x)) → O (промышленный трек)",
        "when": lambda f: f["track_ind"] and f["in_domain"] and not f["pay_and_biz"],
        "premises": [
            ("track_ind", True, "Промышленный трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("pay_and_biz", False, "Оплата(x) ∧ Бизнес-задачи(x)"),
        ],
        "then": {"witness_o_ind": True},
    },
    {
        "id": "П8",
        "text": "Академический трек(x) ∧ В предметной области(x) ∧ ¬Исследовательская работа(x) → O (академический трек)",
        "when": lambda f: f["track_acad"] and f["in_domain"] and not f["research"],
        "premises": [
            ("track_acad", True, "Академический трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("research", False, "Исследовательская работа(x)"),
        ],
        "then": {"witness_o_acad": True},
    },
    {
        "id": "П9",
        "text": "Академический трек(x) ∧ В предметной области(x) ∧ ¬Оплата(x) → O (оплата, академический трек)",
        "when": lambda f: f["track_acad"] and f["in_domain"] and not f["pay"],
        "premises": [
            ("track_acad", True, "Академический трек(x)"),
            ("in_domain", True, "В предметной области(x)"),
            ("pay", False, "Оплата(x)"),
        ],
        "then": {"witness_o_pay": True},
    },
]

RULE_BY_ID = {rule["id"]: rule for rule in RULES}


def forward_chain(facts: dict) -> tuple[list[dict], list[str]]:
    """Прямой вывод: применяет правила, пока появляются новые факты."""
    fired: list[dict] = []
    conflicts: list[str] = []
    fired_ids: set[str] = set()
    changed = True
    while changed:
        changed = False
        for rule in RULES:
            if rule["id"] in fired_ids:
                continue
            if not rule["when"](facts):
                continue
            for key, value in rule["then"].items():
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


def fact_labels(scenario: dict, memberships: dict[str, float], facts: dict) -> dict[str, str]:
    def truth(value: bool) -> str:
        return "истина" if value else "ложь"

    grade = str(scenario.get("grade", "") or "")
    for latin in ("Junior", "junior", "JUNIOR"):
        grade = grade.replace(latin, "Джуниор")

    return {
        "track_ind": f"Промышленный трек(x) — {truth(facts['track_ind'])}",
        "track_acad": f"Академический трек(x) — {truth(facts['track_acad'])}",
        "data_only": f"Только данные(x) — {truth(facts['data_only'])}",
        "in_domain": f"В предметной области(x) — {truth(facts['in_domain'])}",
        "pay": (
            f"Оплата(x): μ={memberships['pay']:.2f} ≥ {THRESHOLDS['pay']:.2f} "
            f"— {truth(facts['pay'])}"
        ),
        "biz": (
            f"Бизнес-задачи(x): μ={memberships['biz']:.2f} ≥ {THRESHOLDS['biz']:.2f} "
            f"— {truth(facts['biz'])}"
        ),
        "research": (
            f"Исследовательская работа(x): μ={memberships['research']:.2f} ≥ "
            f"{THRESHOLDS['research']:.2f} — {truth(facts['research'])}"
        ),
        "growth": (
            f"Рост(x): μ={memberships['growth']:.2f} ≥ {THRESHOLDS['growth']:.2f} "
            f"— {truth(facts['growth'])}"
        ),
        "format": (
            f"Формат(x): μ={memberships['format']:.2f} ≥ {THRESHOLDS['format']:.2f} "
            f"— {truth(facts['format'])}"
        ),
        "grade_ok": (
            f"Допустимый грейд(x) ({grade}) — {truth(facts['grade_ok'])}"
        ),
        "pay_and_biz": f"Оплата(x) ∧ Бизнес-задачи(x) — {truth(facts['pay_and_biz'])}",
        "target": f"Целевой путь(x) — {truth(bool(facts['target']))}",
    }


def format_premises(rule: dict, facts: dict, labels: dict[str, str]) -> list[dict]:
    rows = []
    for key, expected, text in rule["premises"]:
        actual = facts.get(key)
        is_true = actual == expected
        rows.append(
            {
                "text": labels.get(key, f"{text} — {'истина' if actual else 'ложь'}"),
                "truth": is_true,
            }
        )
    return rows


def evaluate_scenario(scenario: dict, desired_salary: float) -> dict:
    memberships = criterion_memberships(scenario, desired_salary)
    facts = build_facts(scenario, memberships)
    labels = fact_labels(scenario, memberships, facts)
    fired, conflicts = forward_chain(facts)

    if facts.get("target") is None:
        facts["target"] = False
    target = bool(facts["target"])

    target_rule = RULE_BY_ID["П3"] if facts["track_ind"] else RULE_BY_ID["П4"]
    target_rows = format_premises(target_rule, facts, labels)
    failed = [row["text"] for row in target_rows if not row["truth"]]

    witnesses = []
    if facts["witness_i_ind"]:
        witnesses.append(
            "I (промышленный трек) — истина: свидетель ∃x ∈ T_пром "
            "(В предметной области(x) ∧ Оплата(x) ∧ Бизнес-задачи(x))"
        )
    if facts["witness_o_ind"]:
        witnesses.append(
            "O (промышленный трек) — истина: свидетель ∃x ∈ T_пром "
            "(В предметной области(x) ∧ ¬(Оплата(x) ∧ Бизнес-задачи(x)))"
        )
    if facts["witness_i_acad"]:
        witnesses.append(
            "I (академический трек) — истина: свидетель ∃x ∈ T_акад "
            "(В предметной области(x) ∧ Исследовательская работа(x))"
        )
    if facts["witness_o_acad"]:
        witnesses.append(
            "O (академический трек) — истина: свидетель ∃x ∈ T_акад "
            "(В предметной области(x) ∧ ¬Исследовательская работа(x))"
        )
    if facts["witness_o_pay"]:
        witnesses.append(
            "O (оплата, академический трек) — истина: свидетель ∃x ∈ T_акад "
            "(В предметной области(x) ∧ ¬Оплата(x))"
        )

    if not facts["in_domain"]:
        premises = [
            "✓ Только данные(x) — истина",
            "✗ В предметной области(x) — ложь",
            "✓ ¬Целевой путь(x) — истина",
        ]
        inference = (
            "П1: Только данные(x) → ¬В предметной области(x). "
            "П2: ¬В предметной области(x) → ¬Целевой путь(x). Вариант вне предметной области."
        )
        judgement = (
            "Вне универсума: Только данные(x) ⇒ ¬В предметной области(x); "
            "суждения A/E/I/O к варианту не применяются."
        )
        rejected = ["работа только с данными — вне предметной области"]
    else:
        premises = [
            ("✓ " if row["truth"] else "✗ ") + row["text"] for row in target_rows
        ]
        if target:
            inference = (
                f"Сработало правило {target_rule['id']}: все посылки истинны "
                "⇒ Целевой путь(x) — истина. "
            )
            if facts["witness_i_ind"]:
                inference += f"{RULE_BY_ID['П5']['text']} — истина."
            if facts["witness_i_acad"]:
                inference += f" {RULE_BY_ID['П6']['text']} — истина."
            if facts["witness_o_pay"]:
                inference += f" {RULE_BY_ID['П9']['text']} — истина."
            rejected = []
        else:
            inference = (
                f"Правило {target_rule['id']} не применимо: "
                + "; ".join(failed)
                + " ⇒ Целевой путь(x) — ложь."
            )
            rejected = failed or ["ни одно правило не подтвердило Целевой путь(x)"]

        if witnesses:
            judgement = "; ".join(witnesses)
            judgement += "; Целевой путь(x) — истина." if target else "; Целевой путь(x) — ложь."
        else:
            judgement = "Вариант не является свидетелем частных суждений I/O."

    if conflicts:
        inference += " Обнаружены конфликты правил: " + "; ".join(conflicts) + "."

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
        "rejected_reasons": rejected,
    }


SQUARE_FORMULAS = {
    "ind": {
        "A": "∀x ∈ T_пром (В предметной области(x) → (Оплата(x) ∧ Бизнес-задачи(x)))",
        "E": "∀x ∈ T_пром (В предметной области(x) → ¬(Оплата(x) ∧ Бизнес-задачи(x)))",
        "I": "∃x ∈ T_пром (В предметной области(x) ∧ Оплата(x) ∧ Бизнес-задачи(x))",
        "O": "∃x ∈ T_пром (В предметной области(x) ∧ ¬(Оплата(x) ∧ Бизнес-задачи(x)))",
    },
    "acad": {
        "A": "∀x ∈ T_акад (В предметной области(x) → Исследовательская работа(x))",
        "E": "∀x ∈ T_акад (В предметной области(x) → ¬Исследовательская работа(x))",
        "I": "∃x ∈ T_акад (В предметной области(x) ∧ Исследовательская работа(x))",
        "O": "∃x ∈ T_акад (В предметной области(x) ∧ ¬Исследовательская работа(x))",
    },
}


def _square_block(title: str, items: list[dict], predicate, formulas: dict[str, str]) -> dict:
    if not items:
        return {
            "title": title,
            "available": False,
            "note": "Нет рассмотренных альтернатив этого трека — квадрат не строится.",
            "rows": [],
            "values": {},
        }
    values = [bool(predicate(item)) for item in items]
    truth = {
        "A": all(values),
        "E": all(not value for value in values),
        "I": any(values),
        "O": any(not value for value in values),
    }
    rows = [
        {
            "letter": letter,
            "formula": formulas[letter],
            "truth": "Истина" if truth[letter] else "Ложь",
        }
        for letter in ("A", "E", "I", "O")
    ]
    return {
        "title": title,
        "available": True,
        "note": "",
        "rows": rows,
        "values": truth,
    }


def _check_consistency(blocks: list[dict]) -> str:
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


def evaluate_square(results: list[dict]) -> dict:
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
            "formula": "∃x ∈ T_акад (В предметной области(x) ∧ ¬Оплата(x))",
            "truth": "Истина" if any(not item["facts"]["pay"] for item in acad_items) else "Ложь",
            "note": (
                "Дополнительное суждение из лекции: академический путь с интересными "
                "задачами не гарантирует высокую оплату на старте. Оно не входит "
                "в квадрат, потому что его предикат (¬Оплата) отличается от «Исследовательская работа»."
            ),
        }
    else:
        o_pay = {
            "formula": "∃x ∈ T_акад (В предметной области(x) ∧ ¬Оплата(x))",
            "truth": "—",
            "note": "Нет академических альтернатив для проверки.",
        }

    return {
        "blocks": [ind_block, acad_block],
        "consistency": _check_consistency([ind_block, acad_block]),
        "o_pay": o_pay,
    }


def calculate(
    weights: dict[str, float],
    desired_salary: float,
    selected_ids: list[str],
    custom_scenarios: list[dict] | None = None,
) -> list[dict]:
    available = list(SCENARIOS) + list(custom_scenarios or [])
    considered = [scenario for scenario in available if scenario["id"] in selected_ids]
    weight_sum = sum(
        max(0.0, float(weights.get(key, 0.0))) for key, _predicate, _label in CRITERIA
    )

    results = []
    for scenario in considered:
        item = evaluate_scenario(scenario, desired_salary)
        memberships = item["memberships"]
        weighted_sum = sum(
            memberships[key] * max(0.0, float(weights.get(key, 0.0)))
            for key, _predicate, _label in CRITERIA
        )
        score = weighted_sum / weight_sum if weight_sum else 0.0
        item["membership"] = round(clamp(score), 3)
        item["salary_membership"] = round(memberships["pay"], 3)

        rows = []
        for key, predicate, _label in CRITERIA:
            weight = max(0.0, float(weights.get(key, 0.0)))
            contribution = (
                memberships[key] * weight / weight_sum if weight_sum else 0.0
            )
            rows.append(
                {
                    "key": key,
                    "label": predicate,
                    "mu": round(memberships[key], 3),
                    "weight": round(weight, 1),
                    "contribution": round(contribution, 3),
                }
            )
        item["membership_rows"] = rows
        results.append(item)

    results.sort(
        key=lambda item: (bool(item["target"]), item["membership"]),
        reverse=True,
    )
    return results


KB = {
    "predicates": [
        "U — рассматриваемые карьерные пути (выбранные встроенные и пользовательские)",
        "T_пром, T_акад — промышленный и академический треки",
        "В предметной области(x) — путь входит в предметную область искусственного интеллекта и машинного обучения",
        "Только данные(x) — работа только с данными, без обучения моделей",
        "Оплата(x), Бизнес-задачи(x), Исследовательская работа(x), Рост(x), Формат(x) — чёткие предикаты после α-среза",
        "Допустимый грейд(x) — допустимый грейд (не Джуниор)",
        "Целевой путь(x) — целевой карьерный путь",
    ],
    "thresholds": [
        "Оплата: μ ≥ 0,70",
        "Бизнес-задачи: μ ≥ 0,60",
        "Исследовательская работа: μ ≥ 0,60",
        "Рост: μ ≥ 0,60",
        "Формат: μ ≥ 0,50",
        "Допустимый грейд: не Джуниор",
    ],
    "rules": [{"id": rule["id"], "text": rule["text"]} for rule in RULES],
    "note": (
        "Правила применяются механизмом прямого вывода. В цепочке результата "
        "показываются сработавшие правила и истинность посылок."
    ),
}


