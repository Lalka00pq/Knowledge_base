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
    ("pay", "Pay", "Уровень оплаты"),
    ("biz", "BizTask", "Бизнес-задачи"),
    ("research", "ResearchTask", "Исследовательские задачи"),
    ("growth", "Growth", "Карьерный рост"),
    ("format", "Format", "Гибрид / удалёнка"),
)

SCENARIOS = (
    {
        "id": "ml",
        "name": "ML Engineer",
        "track": "T_ind",
        "pay": 0.85,
        "biz": 0.90,
        "research": 0.45,
        "growth": 0.80,
        "format": 0.85,
        "grade": "Middle+",
    },
    {
        "id": "ai",
        "name": "AI Engineer",
        "track": "T_ind",
        "pay": 0.80,
        "biz": 0.95,
        "research": 0.55,
        "growth": 0.85,
        "format": 0.80,
        "grade": "Middle+",
    },
    {
        "id": "mlops",
        "name": "MLOps Engineer",
        "track": "T_ind",
        "pay": 0.88,
        "biz": 0.80,
        "research": 0.25,
        "growth": 0.75,
        "format": 0.90,
        "grade": "Middle+",
    },
    {
        "id": "postgrad",
        "name": "Аспирантура",
        "track": "T_acad",
        "pay": 0.35,
        "biz": 0.20,
        "research": 0.95,
        "growth": 0.70,
        "format": 0.60,
        "grade": "Исследователь",
    },
)


def calculate(weights: dict[str, float], desired_salary: float, selected_ids: list[str]) -> list[dict]:
    salary_membership = lambda salary: triangular_membership(
        desired_salary,
        0,
        salary,
        salary * 1.8,
    )

    results = []
    for scenario in SCENARIOS:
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
                "P1: Вариант относится к промышленному треку T_ind.",
                "P2: Имеются бизнес-задачи BizTask и подходящий грейд.",
            ]
            inference = "По частноутвердительному суждению I существует целевой вариант с Pay ∧ BizTask."
            judgement = "I"
        else:
            premises = [
                "P1: Вариант относится к академическому треку T_acad.",
                "P2: Наличие ResearchTask высокое; уровень Pay может быть ниже.",
            ]
            inference = "По суждению O исследовательская ориентация не гарантирует Pay на старте."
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
) -> HTMLResponse:
    weights = {
        "pay": max(0.0, pay_weight),
        "biz": max(0.0, biz_weight),
        "research": max(0.0, research_weight),
        "growth": max(0.0, growth_weight),
        "format": max(0.0, format_weight),
    }
    results = calculate(weights, desired_salary, selected_ids)

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "criteria": CRITERIA,
            "scenarios": SCENARIOS,
            "weights": {
                "pay": pay_weight,
                "biz": biz_weight,
                "research": research_weight,
                "growth": growth_weight,
                "format": format_weight,
            },
            "desired_salary": desired_salary,
            "selected_ids": selected_ids,
            "results": results,
        },
    )
