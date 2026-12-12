from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(title="Карьерная СППР")


def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def triangular_membership(value: float, low: float, center: float, high: float) -> float:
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


def calculate(
    weights: dict[str, float],
    desired_salary: float,
    selected_ids: list[str],
    custom_scenarios: list[dict] | None = None,
) -> list[dict]:
    salary_membership = lambda salary: triangular_membership(
        desired_salary,
        0,
        salary,
        salary * 1.8,
    )

    results = []
    available_scenarios = list(SCENARIOS) + (custom_scenarios or [])
    for scenario in available_scenarios:
        if scenario["id"] not in selected_ids:
            continue

        criteria_values = {
            criterion: float(scenario[criterion])
            for criterion, _predicate, _label in CRITERIA
        }
        weighted_sum = sum(
            criteria_values[criterion] * weights[criterion]
            for criterion, _predicate, _label in CRITERIA
        )
        weight_sum = sum(weights.values())
        score = weighted_sum / weight_sum if weight_sum else 0.0

        pay_fit = salary_membership(scenario["pay"] * 200)
        final_score = clamp(score * 0.8 + pay_fit * 0.2)

        if scenario["track"] == "T_ind":
            premises = [
                "Посылка 1: вариант относится к промышленному треку.",
                "Посылка 2: имеются влияние на бизнес-задачи и подходящий уровень.",
            ]
            inference = "По частноутвердительному суждению I существует целевой вариант с оплатой и бизнес-задачами."
            judgement = "I"
        else:
            premises = [
                "Посылка 1: вариант относится к академическому треку.",
                "Посылка 2: исследовательская работа выражена; уровень оплаты может быть ниже.",
            ]
            inference = "По суждению O исследовательская ориентация не гарантирует высокую оплату на старте."
            judgement = "O"

        results.append(
            {
                **scenario,
                "membership": round(final_score, 3),
                "salary_membership": round(pay_fit, 3),
                "premises": premises,
                "inference": inference,
                "judgement": judgement,
            }
        )

    return sorted(results, key=lambda item: item["membership"], reverse=True)


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    default_weights = {criterion: 20 for criterion, _predicate, _label in CRITERIA}
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "criteria": CRITERIA,
            "scenarios": SCENARIOS,
            "weights": default_weights,
            "desired_salary": 120,
            "selected_ids": ["ml", "ai", "mlops", "postgrad"],
            "custom_scenarios": [],
            "results": None,
        },
    )


@app.post("/", response_class=HTMLResponse)
def evaluate(
    request: Request,
    desired_salary: float = Form(...),
    selected_ids: list[str] = Form(default=[]),
    pay_weight: float = Form(...),
    biz_weight: float = Form(...),
    research_weight: float = Form(...),
    growth_weight: float = Form(...),
    format_weight: float = Form(...),
    custom_names: list[str] = Form(default=[]),
    custom_tracks: list[str] = Form(default=[]),
    custom_grades: list[str] = Form(default=[]),
    custom_pays: list[float] = Form(default=[]),
    custom_biz: list[float] = Form(default=[]),
    custom_research: list[float] = Form(default=[]),
    custom_growth: list[float] = Form(default=[]),
    custom_formats: list[float] = Form(default=[]),
) -> HTMLResponse:
    weights = {
        "pay": max(0.0, pay_weight),
        "biz": max(0.0, biz_weight),
        "research": max(0.0, research_weight),
        "growth": max(0.0, growth_weight),
        "format": max(0.0, format_weight),
    }
    custom_scenarios = []
    for index, name in enumerate(custom_names):
        name = name.strip()
        if not name:
            continue
        track = custom_tracks[index] if index < len(custom_tracks) else "T_ind"
        custom_scenarios.append(
            {
                "id": f"custom-{index}",
                "name": name,
                "track": track,
                "track_name": "Промышленный трек" if track == "T_ind" else "Академический трек",
                "pay": (custom_pays[index] if index < len(custom_pays) else 50) / 100,
                "biz": (custom_biz[index] if index < len(custom_biz) else 50) / 100,
                "research": (custom_research[index] if index < len(custom_research) else 50) / 100,
                "growth": (custom_growth[index] if index < len(custom_growth) else 50) / 100,
                "format": (custom_formats[index] if index < len(custom_formats) else 50) / 100,
                "grade": custom_grades[index].strip() if index < len(custom_grades) and custom_grades[index].strip() else "Не указан",
            }
        )

    results = calculate(weights, desired_salary, selected_ids, custom_scenarios)
    available_scenarios = list(SCENARIOS) + custom_scenarios

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "criteria": CRITERIA,
            "scenarios": available_scenarios,
            "weights": {
                "pay": pay_weight,
                "biz": biz_weight,
                "research": research_weight,
                "growth": growth_weight,
                "format": format_weight,
            },
            "desired_salary": desired_salary,
            "selected_ids": selected_ids,
            "custom_scenarios": custom_scenarios,
            "results": results,
        },
    )
