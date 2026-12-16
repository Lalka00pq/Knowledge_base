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
        "id": "R1",
        "text": "DataOnly(x) → ¬InDomain(x)",
        "when": lambda f: f["data_only"],
        "premises": [("data_only", True, "DataOnly(x)")],
        "then": {"in_domain": False},
    },
    {
        "id": "R2",
        "text": "¬InDomain(x) → ¬Target(x)",
        "when": lambda f: not f["in_domain"],
        "premises": [("in_domain", False, "InDomain(x)")],
        "then": {"target": False},
    },
    {
        "id": "R3",
        "text": "T_ind(x) ∧ InDomain(x) ∧ Pay(x) ∧ BizTask(x) ∧ Format(x) ∧ AcceptableGrade(x) → Target(x)",
        "when": lambda f: (
            f["track_ind"]
            and f["in_domain"]
            and f["pay"]
            and f["biz"]
            and f["format"]
            and f["grade_ok"]
        ),
        "premises": [
            ("track_ind", True, "T_ind(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("pay", True, "Pay(x)"),
            ("biz", True, "BizTask(x)"),
            ("format", True, "Format(x)"),
            ("grade_ok", True, "AcceptableGrade(x)"),
        ],
        "then": {"target": True},
    },
    {
        "id": "R4",
        "text": "T_acad(x) ∧ InDomain(x) ∧ ResearchTask(x) ∧ Format(x) ∧ AcceptableGrade(x) → Target(x)",
        "when": lambda f: (
            f["track_acad"]
            and f["in_domain"]
            and f["research"]
            and f["format"]
            and f["grade_ok"]
        ),
        "premises": [
            ("track_acad", True, "T_acad(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("research", True, "ResearchTask(x)"),
            ("format", True, "Format(x)"),
            ("grade_ok", True, "AcceptableGrade(x)"),
        ],
        "then": {"target": True},
    },
    {
        "id": "R5",
        "text": "T_ind(x) ∧ InDomain(x) ∧ Pay(x) ∧ BizTask(x) → I (T_ind)",
        "when": lambda f: f["track_ind"] and f["in_domain"] and f["pay_and_biz"],
        "premises": [
            ("track_ind", True, "T_ind(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("pay_and_biz", True, "Pay(x) ∧ BizTask(x)"),
        ],
        "then": {"witness_i_ind": True},
    },
    {
        "id": "R6",
        "text": "T_acad(x) ∧ InDomain(x) ∧ ResearchTask(x) → I (T_acad)",
        "when": lambda f: f["track_acad"] and f["in_domain"] and f["research"],
        "premises": [
            ("track_acad", True, "T_acad(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("research", True, "ResearchTask(x)"),
        ],
        "then": {"witness_i_acad": True},
    },
    {
        "id": "R7",
        "text": "T_ind(x) ∧ InDomain(x) ∧ ¬(Pay(x) ∧ BizTask(x)) → O (T_ind)",
        "when": lambda f: f["track_ind"] and f["in_domain"] and not f["pay_and_biz"],
        "premises": [
            ("track_ind", True, "T_ind(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("pay_and_biz", False, "Pay(x) ∧ BizTask(x)"),
        ],
        "then": {"witness_o_ind": True},
    },
    {
        "id": "R8",
        "text": "T_acad(x) ∧ InDomain(x) ∧ ¬ResearchTask(x) → O (T_acad)",
        "when": lambda f: f["track_acad"] and f["in_domain"] and not f["research"],
        "premises": [
            ("track_acad", True, "T_acad(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("research", False, "ResearchTask(x)"),
        ],
        "then": {"witness_o_acad": True},
    },
    {
        "id": "R9",
        "text": "T_acad(x) ∧ InDomain(x) ∧ ¬Pay(x) → O_pay (T_acad)",
        "when": lambda f: f["track_acad"] and f["in_domain"] and not f["pay"],
        "premises": [
            ("track_acad", True, "T_acad(x)"),
            ("in_domain", True, "InDomain(x)"),
            ("pay", False, "Pay(x)"),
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

    return {
        "track_ind": f"T_ind(x) — {truth(facts['track_ind'])}",
        "track_acad": f"T_acad(x) — {truth(facts['track_acad'])}",
        "data_only": f"DataOnly(x) — {truth(facts['data_only'])}",
        "in_domain": f"InDomain(x) — {truth(facts['in_domain'])}",
        "pay": (
            f"Pay(x): μ={memberships['pay']:.2f} ≥ {THRESHOLDS['pay']:.2f} "
            f"— {truth(facts['pay'])}"
        ),
        "biz": (
            f"BizTask(x): μ={memberships['biz']:.2f} ≥ {THRESHOLDS['biz']:.2f} "
            f"— {truth(facts['biz'])}"
        ),
        "research": (
            f"ResearchTask(x): μ={memberships['research']:.2f} ≥ "
            f"{THRESHOLDS['research']:.2f} — {truth(facts['research'])}"
        ),
        "growth": (
            f"Growth(x): μ={memberships['growth']:.2f} ≥ {THRESHOLDS['growth']:.2f} "
            f"— {truth(facts['growth'])}"
        ),
        "format": (
            f"Format(x): μ={memberships['format']:.2f} ≥ {THRESHOLDS['format']:.2f} "
            f"— {truth(facts['format'])}"
        ),
        "grade_ok": (
            f"AcceptableGrade(x) ({scenario.get('grade', '')}) — {truth(facts['grade_ok'])}"
        ),
        "pay_and_biz": f"Pay(x) ∧ BizTask(x) — {truth(facts['pay_and_biz'])}",
        "target": f"Target(x) — {truth(bool(facts['target']))}",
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

    target_rule = RULE_BY_ID["R3"] if facts["track_ind"] else RULE_BY_ID["R4"]
    target_rows = format_premises(target_rule, facts, labels)
    failed = [row["text"] for row in target_rows if not row["truth"]]

    witnesses = []
    if facts["witness_i_ind"]:
        witnesses.append(
            "I (T_ind) — истина: свидетель ∃x(T_ind ∧ InDomain ∧ Pay ∧ BizTask)"
        )
    if facts["witness_o_ind"]:
        witnesses.append(
            "O (T_ind) — истина: свидетель ∃x(T_ind ∧ InDomain ∧ ¬(Pay ∧ BizTask))"
        )
    if facts["witness_i_acad"]:
        witnesses.append(
            "I (T_acad) — истина: свидетель ∃x(T_acad ∧ InDomain ∧ ResearchTask)"
        )
    if facts["witness_o_acad"]:
        witnesses.append(
            "O (T_acad) — истина: свидетель ∃x(T_acad ∧ InDomain ∧ ¬ResearchTask)"
        )
    if facts["witness_o_pay"]:
        witnesses.append(
            "O_pay (T_acad) — истина: свидетель ∃x(T_acad ∧ InDomain ∧ ¬Pay)"
        )

    if not facts["in_domain"]:
        premises = [
            "✓ DataOnly(x) — истина",
            "✗ InDomain(x) — ложь",
            "✓ ¬Target(x) — истина",
        ]
        inference = (
            "R1: DataOnly(x) → ¬InDomain(x). "
            "R2: ¬InDomain(x) → ¬Target(x). Вариант вне предметной области."
        )
        judgement = (
            "Вне универсума: DataOnly(x) ⇒ ¬InDomain(x); "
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
                "⇒ Target(x) — истина. "
            )
            if facts["witness_i_ind"]:
                inference += f"{RULE_BY_ID['R5']['text']} — истина."
            if facts["witness_i_acad"]:
                inference += f" {RULE_BY_ID['R6']['text']} — истина."
            if facts["witness_o_pay"]:
                inference += f" {RULE_BY_ID['R9']['text']} — истина."
            rejected = []
        else:
            inference = (
                f"Правило {target_rule['id']} не применимо: "
                + "; ".join(failed)
                + " ⇒ Target(x) — ложь."
            )
            rejected = failed or ["ни одно правило не подтвердило Target(x)"]

        if witnesses:
            judgement = "; ".join(witnesses)
            judgement += "; Target(x) — истина." if target else "; Target(x) — ложь."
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
        "Промышленный трек T_ind",
        ind_items,
        lambda item: item["facts"]["pay"] and item["facts"]["biz"],
        SQUARE_FORMULAS["ind"],
    )
    acad_block = _square_block(
        "Академический трек T_acad",
        acad_items,
        lambda item: item["facts"]["research"],
        SQUARE_FORMULAS["acad"],
    )

    if acad_items:
        o_pay = {
            "formula": "∃x ∈ T_acad (InDomain(x) ∧ ¬Pay(x))",
            "truth": "Истина" if any(not item["facts"]["pay"] for item in acad_items) else "Ложь",
            "note": (
                "Дополнительное суждение из лекции: академический путь с интересными "
                "задачами не гарантирует высокую оплату на старте. Оно не входит "
                "в квадрат, потому что его предикат (¬Pay) отличается от ResearchTask."
            ),
        }
    else:
        o_pay = {
            "formula": "∃x ∈ T_acad (InDomain(x) ∧ ¬Pay(x))",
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
        "T_ind, T_acad — промышленный и академический треки",
        "InDomain(x) — путь входит в предметную область ИИ/ML",
        "DataOnly(x) — работа только с данными, без обучения моделей",
        "Pay(x), BizTask(x), ResearchTask(x), Growth(x), Format(x) — чёткие предикаты после α-среза",
        "AcceptableGrade(x) — допустимый грейд (не Junior)",
        "Target(x) — целевой карьерный путь",
    ],
    "thresholds": [
        "Pay: μ ≥ 0,70",
        "BizTask: μ ≥ 0,60",
        "ResearchTask: μ ≥ 0,60",
        "Growth: μ ≥ 0,60",
        "Format: μ ≥ 0,50",
        "AcceptableGrade: не Junior",
    ],
    "rules": [{"id": rule["id"], "text": rule["text"]} for rule in RULES],
    "note": (
        "Правила применяются механизмом прямого вывода. В цепочке результата "
        "показываются сработавшие правила и истинность посылок."
    ),
}


