from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .knowledge import (
    CRITERIA,
    KB,
    SCENARIOS,
    calculate,
    clamp,
    evaluate_square,
    triangular_membership,
)


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(title="Карьерная СППР")


def parse_custom_value(value: str, default: float = 50.0) -> float:
    """Мягко разбирает числовое поле custom-альтернативы."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(100.0, number))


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
            "recommended": None,
            "has_target": False,
            "square": None,
            "kb": KB,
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
    custom_work_types: list[str] = Form(default=[]),
    custom_grades: list[str] = Form(default=[]),
    custom_pays: list[str] = Form(default=[]),
    custom_biz: list[str] = Form(default=[]),
    custom_research: list[str] = Form(default=[]),
    custom_growth: list[str] = Form(default=[]),
    custom_formats: list[str] = Form(default=[]),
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
        if track not in {"T_ind", "T_acad"}:
            track = "T_ind"
        work_type = (
            custom_work_types[index]
            if index < len(custom_work_types)
            else "full"
        )
        if work_type not in {"full", "data"}:
            work_type = "full"
        grade = (
            custom_grades[index].strip()
            if index < len(custom_grades) and custom_grades[index].strip()
            else "Не указан"
        )
        for latin in ("Junior", "junior", "JUNIOR"):
            grade = grade.replace(latin, "Джуниор")
        custom_scenarios.append(
            {
                "id": f"custom-{index}",
                "name": name,
                "track": track,
                "track_name": (
                    "Промышленный трек" if track == "T_ind" else "Академический трек"
                ),
                "work_type": work_type,
                "pay": parse_custom_value(
                    custom_pays[index] if index < len(custom_pays) else "50"
                )
                / 100,
                "biz": parse_custom_value(
                    custom_biz[index] if index < len(custom_biz) else "50"
                )
                / 100,
                "research": parse_custom_value(
                    custom_research[index] if index < len(custom_research) else "50"
                )
                / 100,
                "growth": parse_custom_value(
                    custom_growth[index] if index < len(custom_growth) else "50"
                )
                / 100,
                "format": parse_custom_value(
                    custom_formats[index] if index < len(custom_formats) else "50"
                )
                / 100,
                "grade": grade,
            }
        )

    # Пользовательские направления добавляются в расчёт сразу, без повторной
    # отправки формы: у них нет чекбокса в списке встроенных альтернатив.
    effective_selected_ids = list(
        dict.fromkeys([*selected_ids, *(scenario["id"] for scenario in custom_scenarios)])
    )
    results = calculate(weights, desired_salary, effective_selected_ids, custom_scenarios)
    recommended = next((item for item in results if item["target"]), None)
    square = evaluate_square(results) if results else None

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "criteria": CRITERIA,
            "scenarios": SCENARIOS,
            "weights": weights,
            "desired_salary": desired_salary,
            "selected_ids": selected_ids,
            "custom_scenarios": custom_scenarios,
            "results": results,
            "recommended": recommended,
            "has_target": recommended is not None,
            "square": square,
            "kb": KB,
        },
    )
