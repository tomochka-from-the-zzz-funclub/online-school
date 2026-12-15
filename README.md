# Online School — анализатор сдач и ручной разбор

Учебная система приёма студенческих сдач и проверки их анализаторами.
Траектория **Python Core**: ограниченный asyncio-исполнитель, SQLite-хранение,
CLI-интерфейс. Проект закрывает четыре лабораторные работы:

| ЛР | Что добавляет | Ключевые модули |
|----|---------------|-----------------|
| 1 | Приём сдач (Pydantic v2), шаблонный анализатор | `infrastructure/validation`, `application/analyzers` |
| 2 | Сходство (token3/ast3), корпус, оценка, оптимизация | `similarity`, `evaluation`, `benchmark` |
| 3 | Очередь заданий, ограниченный исполнитель, идемпотентность, SQLite | `jobs`, `storage` |
| 4 | Отказы и восстановление, журналы, решения преподавателя, релиз | `jobs/retry`, `jobs/observability`, `decisions.py`, `plugins`, `storage/backup` |

> Учебный прототип, не production-система. Ограничения перечислены внизу.

## Установка

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

Требуется Python ≥ 3.11 (`asyncio.timeout`, `asyncio.Barrier`).

Тесты не требуют ничего, кроме stdlib (аналогичный прогон работает в
контейнере `python:3.12-slim` без сторонних пакетов):

```bash
pytest                       # если установлен pytest
python3 tools/run_tests.py   # stdlib-раннер, без зависимостей
```

## Пример .env

```bash
ONLINE_SCHOOL_ENVIRONMENT=development
ONLINE_SCHOOL_APP_CONFIG=config/app.toml
ONLINE_SCHOOL_ANALYZERS_CONFIG=config/analyzers.toml
```

## Команды CLI

Точка входа: `online-school ...` (или `python -m online_school ...`).

### Приём и анализ (ЛР 1–2)

```bash
online-school --file data/submissions.jsonl      # импорт JSONL (Pydantic-валидация)
online-school similarity --file data/submissions.jsonl --method token3 --top-k 10
online-school evaluate                           # настройка порога + метрики на корпусе
online-school benchmark --sizes 100,1000,5000    # время/память
```

### Очередь заданий (ЛР 3)

```bash
online-school submit --file data/submissions.jsonl --db data/lab3.sqlite3
online-school analyze --submission-id cli-1 --analyzer template --db data/lab3.sqlite3
online-school analyze --all --analyzer similarity --db data/lab3.sqlite3 \
    --concurrency 4 --queue-limit 20 --job-timeout 60 --pool process
online-school status  --db data/lab3.sqlite3                 # все задания
online-school status  --job-id <job_id> --db data/lab3.sqlite3
online-school report  --job-id <job_id> --db data/lab3.sqlite3
```

* `--analyzer template` — шаблонный анализ ЛР 1; `--analyzer similarity` —
  сравнение с эталонным корпусом ЛР 2 (`data/corpus/submissions.jsonl`).
* `--pool process` запускает CPU-анализ в процессах, `--pool thread` — в
  потоках. Выбор обоснован измерениями (`tools/benchmark_lab3.py`): чистый CPU
  ускоряется только процессами, I/O-подобная нагрузка — потоками.
* Повторный `analyze` с тем же ключом (`--idempotency-key`, по умолчанию
  выводится из содержимого сдачи и конфигурации) возвращает существующее
  задание, а не создаёт дубликат. Ключ с другой нагрузкой — конфликт.

### Надёжность и ручной разбор (ЛР 4)

```bash
online-school recover --db data/lab3.sqlite3            # протокол восстановления после рестарта
online-school analyze ... --log-file reports/run.jsonl  # структурированные журналы
online-school summary --log-file reports/run.jsonl      # сводка прогона
online-school report  --job-id <job_id> --db data/lab3.sqlite3   # отчёт + решения
online-school decide  --job-id <job_id> --db data/lab3.sqlite3 \
    --teacher-id t-1 --outcome policy_violation --rationale "совпадение с шаблоном"
online-school backup  --db data/lab3.sqlite3 --backup-path backups/lab3.bak
online-school restore --db data/lab3.sqlite3 --backup-path backups/lab3.bak
```

`analyze` принимает `--plugins plugins.json` — конфиг
`[{"plugin": "module:attribute"}]`; плагины обогащают отчёт, отказ одного
плагина сохраняется как диагностика и не портит отчёт (пример встроенного
плагина — `online_school/plugins/builtin.py`).

## Модель заданий

`AnalysisJob`: `job_id`, `submission_id`, `submission_hash`, `analyzer_id`,
`config_hash`, `status`, `attempt_no`, `created_at/started_at/finished_at`,
`error_code/error_message`, `idempotency_key`.

Допустимые переходы (валидация в `jobs/models.py`, недопустимый переход —
ошибка):

```
queued → running → succeeded
                → failed | timeout | canceled
queued → canceled            (отмена до старта)
queued/running → failed(interrupted)   (только при восстановлении после рестарта)
```

Терминальные статусы неизменяемы. `queued → failed` возможен только с кодом
`interrupted` — так фиксируется «задание пережило рестарт процесса».

## Надёжность (ЛР 4)

* **Классификация ошибок.** Постоянные (`invalid_response`, ошибки схемы) не
  повторяются автоматически; временные (`adapter_unavailable`, тайм-аут
  попытки) повторяются не более `max_attempts` раз с экспоненциальным backoff
  и детерминированным jitter (`jobs/retry.py`, seed для тестов, injectable
  sleep).
* **Тайм-аут ≠ откат побочного эффекта.** Поэтому повторная запись результата
  идемпотентна: тот же payload для того же задания ничего не перезаписывает,
  другой payload — `ReportConflictError`. У задания максимум один канонический
  отчёт; диагностические результаты попыток хранятся отдельно
  (`attempt_diagnostics`) и историю не перезаписывают.
* **Две смоделированные точки отказа** (`crash_hook` в исполнителе):
  после вычисления до сохранения (задание остаётся `running`, отчёта нет) и
  после сохранения до подтверждения (состояние согласовано, повтор безопасен).
  `CrashError` наследует `BaseException`, чтобы его нельзя было «проглотить»
  обработчиком `except Exception`.
* **Восстановление.** `recover` по SQLite-журналу: `queued/running` →
  `failed(interrupted)`; задания с отчётом подтверждаются без повторного
  исполнения. Повтор после отказа — новый `idempotency_key`, `attempt_no + 1`,
  история сохраняется.
* **Журналы.** JSONL со строгим набором полей: `correlation_id`, `job_id`,
  `attempt_no`, `status`, `duration_ms`, `error_code`, `analyzer_version`,
  `event`. Код сдачи, тексты и секреты в журнал не попадают — API журнала
  просто не имеет для них полей. `summary` строит сводку: задания по статусам,
  время, число повторов.
* **Политика отказов** — collect-errors: отказ одного задания/плагина не
  теряет результаты остальных; fail-fast не используется.

## Решения преподавателя

`TeacherDecision` (`decisions.py`) отделён от `AnalysisReport`:
`decision_id`, `report_id`, `teacher_id`, `outcome` (`no_issue` /
`needs_clarification` / `policy_violation`), `rationale`, `created_at`.

* Решение вводит человек через `online-school decide`; анализатор не создаёт
  решения (покрыто тестом).
* `policy_violation` требует непустого `rationale`; score не заполняет его
  автоматически.
* Два решения по одному отчёту сохраняются как история, не перезаписываются.

## Хранение и резервные копии

SQLite (stdlib) в WAL-режиме: таблицы `submissions`, `analysis_jobs`,
`analysis_reports`, `attempt_diagnostics`, `teacher_decisions`.

* сдачи append-only: повторный `submit` возвращает `kept`, оригинал не меняется;
* `record_success` — одна транзакция «отчёт + статус succeeded»;
* `backup`/`restore` используют stdlib `sqlite3.backup` (согласованный снимок
  живой базы, проверено тестом на откат изменений после снятия копии).

## Демонстрационный сценарий

1. `submit` — студент отправляет работу и AI-декларацию.
2. `analyze` — система исполняет задание с ограничениями и сохраняет отчёт.
3. `report` — преподаватель читает основания и историю решений.
4. `decide` — преподаватель фиксирует решение (для `policy_violation` —
   с обоснованием).
5. `report` — студент получает отчёт и разрешённую обратную связь.

## Измерения

* ЛР 2: `tools/profile_pipeline.py`, `online-school benchmark` — профиль,
  оптимизация (ленивый evidence + одиночное пересечение), бенчмарк
  100/1000/5000 ×3.
* ЛР 3/4: `python3 tools/benchmark_lab3.py` — последовательно vs потоки vs
  процессы на одной нагрузке (I/O-задержка, чистый CPU, реальный
  similarity-воркер), wall time / throughput / ошибки →
  `reports/lab3_concurrency.json`.

## Схема данных и границы

* Схема: см. `SCHEMA_SQL` в `storage/sqlite_store.py` и раздел «Модель заданий».
* Плагин API: `plugins/base.py` (`AnalysisPlugin.process(submission, payload)`),
  подключение конфигом `--plugins`, контракт проверяется тестами.
* Сборка wheel: `python -m build --wheel`, установка вне исходников:
  `pip install dist/online_school-*.whl` (CLI и примеры конфигурации — `config/`).

**Ограничения (осознанные):** один процесс-владелец очереди (нет распределённых
воркеров); доступ по общему файловому хранилищу без аутентификации пользователей;
студенческий код не исполняется нигде — анализатор не имеет доступа к сети,
секретам и инструментам исполнения; выводы анализатора — эвристические
основания для ручного разбора, а не доказательство списывания; SQLite не
предназначен для конкурентной записи из многих процессов.

## Данные

`data/*.jsonl` и `data/corpus/` — демонстрационные записи. Замените их
файлами, выданными преподавателем. Токены, пароли и реальные работы студентов
в репозиторий не включаются.
