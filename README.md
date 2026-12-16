**Knowledge Base** - учебная система поддержки принятия решений для выбора карьерного пути после магистратуры.

## Запуск

```bash
uv sync
uv run uvicorn knowledge_base.main:app --reload
```

Приложение доступно по адресу `http://127.0.0.1:8000`.

## Проверка

```bash
uv run python -m unittest discover -s tests -v
```