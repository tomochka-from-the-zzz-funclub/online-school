# Online School

Backend-вариант лабораторной: приём сдач на Pydantic v2 и расширяемые анализаторы через Protocol.

## Установка

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Импорт JSONL

```bash
python -m online_school --file data/submissions.jsonl
```

## Тесты

```bash
pytest
```

`data/*.jsonl` и `data/assignments.json` содержат демонстрационные записи. Замените их файлами, выданными преподавателем. Принятый студенческий код нигде не исполняется.


