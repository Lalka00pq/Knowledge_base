from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .knowledge import (
    KB,
    KB_DATA,
    SCENARIOS,
    calculate,
    evaluate_scenario,
    evaluate_square,
)


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app = FastAPI(title="Карьерная СППР")

WEIGHT_FIELDS = {
    "pay": "pay_weight",
    "biz": "biz_weight",
    "research": "research_weight",
    "growth": "growth_weight",
    "format": "format_weight",
}
CUSTOM_FIELDS = (
    "custom_names",
    "custom_tracks",
    "custom_work_types",
    "custom_grades",
    "custom_salaries",
    "custom_biz",
    "custom_research",
    "custom_growth",
    "custom_formats",
)


def _page_context(
    *,
    weights: dict[str, Any] | None = None,
    desired_salary: Any = None,
    selected_ids: list[str] | None = None,
    custom_directions: list[dict[str, Any]] | None = None,
    errors: dict[str, str] | None = None,
    error_summary: list[str] | None = None,
    results: list[dict[str, Any]] | None = None,
    square: dict[str, Any] | None = None,
) -> dict[str, Any]:
    defaults = KB_DATA["defaults"]
    return {
        "criteria": KB_DATA["criteria"],
        "scenarios": SCENARIOS,
        "tracks": KB_DATA["tracks"],
        "work_types": KB_DATA["work_types"],
        "formats": KB_DATA["membership"]["formats"],
        "membership_specs": KB_DATA["membership"],
        "hard_criteria": KB_DATA["hard_criteria"],
        "weights": weights if weights is not None else defaults["weights"],
        "desired_salary": (
            desired_salary if desired_salary is not None else defaults["desired_salary"]
        ),
        "selected_ids": (
            selected_ids if selected_ids is not None else defaults["selected_ids"]
        ),
        "custom_directions": custom_directions or [],
        "errors": errors or {},
        "error_summary": error_summary or [],
        "results": results,
        "recommended": next((item for item in results or [] if item["target"]), None),
        "has_target": any(item["target"] for item in results or []),
        "square": square,
        "kb": KB,
        "thresholds": KB_DATA["thresholds"],
    }


def _render(request: Request, **context: Any) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        _page_context(**context),
    )


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return _render(request)


def _get_single(form: Any, key: str, default: str = "") -> str:
    value = form.get(key, default)
    return value if isinstance(value, str) else default


def _parse_number(
    raw: str,
    field: str,
    errors: dict[str, str],
    *,
    minimum: float,
    maximum: float | None = None,
) -> float | None:
    try:
        number = float(raw)
    except (TypeError, ValueError):
        errors[field] = "Введите число."
        return None
    if not math.isfinite(number):
        errors[field] = "Введите конечное число."
        return None
    if number < minimum:
        errors[field] = f"Значение должно быть не меньше {minimum:g}."
        return None
    if maximum is not None and number > maximum:
        errors[field] = f"Значение должно быть не больше {maximum:g}."
        return None
    return number


@app.post("/", response_class=HTMLResponse)
async def evaluate(request: Request) -> HTMLResponse:
    form = await request.form()
    errors: dict[str, str] = {}
    error_summary: list[str] = []
    desired_salary_raw = _get_single(form, "desired_salary")
    desired_salary = _parse_number(
        desired_salary_raw, "desired_salary", errors, minimum=0
    )
    weight_values: dict[str, Any] = {}
    for key, field in WEIGHT_FIELDS.items():
        raw = _get_single(form, field)
        value = _parse_number(raw, field, errors, minimum=0)
        weight_values[key] = raw if value is None else value
    parsed_weights = {
        key: float(value) for key, value in weight_values.items()
        if isinstance(value, (int, float))
    }
    if len(parsed_weights) == len(WEIGHT_FIELDS) and sum(parsed_weights.values()) <= 0:
        errors["weights"] = "Сумма весов критериев должна быть больше нуля."

    builtin_ids = {scenario["id"] for scenario in SCENARIOS}
    selected_ids = [
        value for value in form.getlist("selected_ids")
        if isinstance(value, str)
    ]
    unknown_ids = [value for value in selected_ids if value not in builtin_ids]
    if unknown_ids:
        errors["selected_ids"] = "Выбрана неизвестная встроенная альтернатива."
        selected_ids = [value for value in selected_ids if value in builtin_ids]

    custom_values = {
        field: [
            value if isinstance(value, str) else ""
            for value in form.getlist(field)
        ]
        for field in CUSTOM_FIELDS
    }
    names = custom_values["custom_names"]
    custom_directions: list[dict[str, Any]] = []
    custom_scenarios: list[dict[str, Any]] = []
    expected_lengths = {field: len(names) for field in CUSTOM_FIELDS}
    for field in CUSTOM_FIELDS[1:]:
        if len(custom_values[field]) != expected_lengths[field]:
            errors[field] = "Проверьте заполнение всех полей пользовательского направления."

    known_names = {scenario["name"].strip().casefold() for scenario in SCENARIOS}
    seen_names: set[str] = set()
    for index, raw_name in enumerate(names):
        row_errors: dict[str, str] = {}
        name = raw_name.strip()
        name_field = f"custom_names_{index}"
        if not name:
            row_errors["name"] = "Введите название направления."
        elif name.casefold() in known_names or name.casefold() in seen_names:
            row_errors["name"] = "Название должно быть уникальным."
        if name:
            seen_names.add(name.casefold())

        def custom_value(field: str) -> str:
            values = custom_values[field]
            return values[index] if index < len(values) and isinstance(values[index], str) else ""

        track = custom_value("custom_tracks")
        if track not in KB_DATA["tracks"]:
            row_errors["track"] = "Выберите допустимый трек."
        work_type = custom_value("custom_work_types")
        if work_type not in KB_DATA["work_types"]:
            row_errors["work_type"] = "Выберите допустимый тип работы."
        grade = custom_value("custom_grades").strip()
        salary = _parse_number(
            custom_value("custom_salaries"),
            "salary",
            row_errors,
            minimum=0,
        )
        scores: dict[str, float | None] = {}
        for key in ("biz", "research", "growth"):
            field = f"custom_{key}"
            score = _parse_number(
                custom_value(field),
                key,
                row_errors,
                minimum=0,
                maximum=100,
            )
            scores[key] = score
        format_key = custom_value("custom_formats")
        if format_key not in KB_DATA["membership"]["formats"]:
            row_errors["format"] = "Выберите офис, гибрид или удалёнку."

        custom_directions.append(
            {
                "name": raw_name,
                "track": track,
                "work_type": work_type,
                "grade": grade,
                "salary": custom_value("custom_salaries"),
                "biz": custom_value("custom_biz"),
                "research": custom_value("custom_research"),
                "growth": custom_value("custom_growth"),
                "format": format_key,
                "errors": row_errors,
            }
        )
        for key, message in row_errors.items():
            error_fields = {
                "name": name_field,
                "track": f"custom_tracks_{index}",
                "work_type": f"custom_work_types_{index}",
                "salary": f"custom_salaries_{index}",
                "biz": f"custom_biz_{index}",
                "research": f"custom_research_{index}",
                "growth": f"custom_growth_{index}",
                "format": f"custom_formats_{index}",
            }
            errors[error_fields[key]] = message
        if not row_errors:
            custom_scenarios.append(
                {
                    "id": f"custom-{index}",
                    "name": name,
                    "track": track,
                    "track_name": KB_DATA["tracks"][track],
                    "work_type": work_type,
                    "salary": salary,
                    "biz": scores["biz"],
                    "research": scores["research"],
                    "growth": scores["growth"],
                    "format": format_key,
                    "grade": grade,
                }
            )

    if not selected_ids and not custom_scenarios:
        errors["selected_ids"] = "Выберите хотя бы одну альтернативу или добавьте направление."
    if errors:
        error_summary = list(dict.fromkeys(errors.values()))
        return _render(
            request,
            weights=weight_values,
            desired_salary=desired_salary_raw,
            selected_ids=selected_ids,
            custom_directions=custom_directions,
            errors=errors,
            error_summary=error_summary,
        )

    all_custom = custom_scenarios
    ranking_ids = [*selected_ids, *(scenario["id"] for scenario in all_custom)]
    results = calculate(parsed_weights, desired_salary or 0, ranking_ids, all_custom)
    all_alternatives = [*SCENARIOS, *all_custom]
    square_inputs = [
        evaluate_scenario(scenario, desired_salary or 0)
        for scenario in all_alternatives
    ]
    square = evaluate_square(square_inputs)
    square_by_track = {
        "T_ind": square["blocks"][0],
        "T_acad": square["blocks"][1],
    }
    for item in results:
        block = square_by_track[item["track"]]
        item["immediate_summary"] = [
            f"{row['method']}: {row['source']} → {row['derived']} "
            f"({row['truth']}; {row['status'].lower()})"
            for row in block["inferences"]
            if row["source"] == "A"
        ]
    return _render(
        request,
        weights=weight_values,
        desired_salary=desired_salary_raw,
        selected_ids=selected_ids,
        custom_directions=custom_directions,
        results=results,
        square=square,
    )


def main() -> None:
    import uvicorn

    uvicorn.run("knowledge_base.main:app", host="127.0.0.1", port=8000)
