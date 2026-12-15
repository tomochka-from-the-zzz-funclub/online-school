# Online School

Backend-вариант лабораторной: приём сдач на Pydantic v2 и расширяемые анализаторы через Protocol.

## Установка

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Импорт JSONL

```bash
online-school --file data/submissions.jsonl
# или
python -m online_school --file data/submissions.jsonl
```

## Тесты

```bash
pytest
```

`data/*.jsonl` и `data/assignments.json` содержат демонстрационные записи. Замените их файлами, выданными преподавателем. Принятый студенческий код нигде не исполняется.

## Пример .env

```bash
ONLINE_SCHOOL_ENVIRONMENT=development
ONLINE_SCHOOL_APP_CONFIG=config/app.toml
ONLINE_SCHOOL_ANALYZERS_CONFIG=config/analyzers.toml
```bash