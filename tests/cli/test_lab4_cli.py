"""CLI-level lab-4 tests: decide, backup/restore, recover, summary."""
import contextlib
import io
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from online_school.adapters.cli.main import main


def _write_submissions(path: Path) -> None:
    base = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone(timedelta(hours=3)))
    rows = [
        {
            "submission_id": "cli-1",
            "student_id": "u-cli-1",
            "assignment_id": "lab-001",
            "submitted_at": base.isoformat(),
            "text": "решение с пояснением",
            "code": "# Лабораторная 1. Сумма цифр числа\nn = int(input())\nprint(n % 10)",
            "ai_declaration": False,
        },
        {
            "submission_id": "cli-2",
            "student_id": "u-cli-2",
            "assignment_id": "lab-001",
            "submitted_at": (base + timedelta(hours=1)).isoformat(),
            "text": "другое решение",
            "code": "print('другое')",
            "ai_declaration": False,
        },
    ]
    path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")


def _capture(argv: list[str]) -> dict:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        main(argv)
    return json.loads(buffer.getvalue())


def _prepared_database() -> tuple[Path, Path, str, Path]:
    """submit + analyze for cli-1; returns (directory, database, job_id)."""
    directory = Path(tempfile.mkdtemp(prefix="lab4-cli-"))
    source = directory / "submissions.jsonl"
    database = directory / "lab3.sqlite3"
    log_file = directory / "logs" / "run.jsonl"
    _write_submissions(source)
    _capture(["submit", "--file", str(source), "--db", str(database)])
    analyzed = _capture([
        "analyze",
        "--submission-id", "cli-1",
        "--analyzer", "template",
        "--db", str(database),
        "--pool", "thread",
        "--idempotency-key", "cli-key-1",
        "--log-file", str(log_file),
    ])
    assert analyzed["jobs"][0]["status"] == "succeeded"
    return directory, database, analyzed["jobs"][0]["job_id"], log_file


def test_teacher_decision_flow_history_and_validation():
    _directory, database, job_id, _log = _prepared_database()

    # the report initially has no decisions: the analyzer never decides
    report = _capture(["report", "--job-id", job_id, "--db", str(database)])
    assert report["teacher_decisions"] == []

    # policy_violation without rationale is rejected
    denied = _capture([
        "decide", "--job-id", job_id, "--db", str(database),
        "--teacher-id", "t-1", "--outcome", "policy_violation", "--rationale", " ",
    ])
    assert "error" in denied

    # two human decisions are stored as history, not overwritten
    _capture([
        "decide", "--job-id", job_id, "--db", str(database),
        "--teacher-id", "t-1", "--outcome", "no_issue", "--rationale", "посмотрел работу",
        "--decision-id", "dec-1",
    ])
    _capture([
        "decide", "--job-id", job_id, "--db", str(database),
        "--teacher-id", "t-2", "--outcome", "policy_violation",
        "--rationale", "совпадение с шаблоном", "--decision-id", "dec-2",
    ])
    report = _capture(["report", "--job-id", job_id, "--db", str(database)])
    assert [item["decision_id"] for item in report["teacher_decisions"]] == ["dec-1", "dec-2"]
    assert report["teacher_decisions"][1]["outcome"] == "policy_violation"

    # a decision without a stored report is refused
    missing = _capture([
        "decide", "--job-id", "no-such-job", "--db", str(database),
        "--teacher-id", "t-1", "--outcome", "no_issue", "--rationale", "x",
    ])
    assert "error" in missing


def test_backup_restore_rolls_database_back():
    directory, database, job_id, _log = _prepared_database()
    backup_file = directory / "backup.sqlite3"

    _capture(["backup", "--db", str(database), "--backup-path", str(backup_file)])
    assert backup_file.exists()

    # mutate after the backup: analyze the second submission
    _capture([
        "analyze",
        "--submission-id", "cli-2",
        "--analyzer", "template",
        "--db", str(database),
        "--pool", "thread",
        "--idempotency-key", "cli-key-2",
    ])
    after_mutation = _capture(["status", "--db", str(database)])
    assert len(after_mutation["jobs"]) == 2

    _capture(["restore", "--db", str(database), "--backup-path", str(backup_file)])
    after_restore = _capture(["status", "--db", str(database)])
    assert [job["job_id"] for job in after_restore["jobs"]] == [job_id], "restore returns the backup state"


def test_recover_reports_interrupted_and_is_idempotent():
    directory = Path(tempfile.mkdtemp(prefix="lab4-cli-"))
    source = directory / "submissions.jsonl"
    database = directory / "lab3.sqlite3"
    _write_submissions(source)
    _capture(["submit", "--file", str(source), "--db", str(database)])

    # enqueue without executing: a queued job stays in the journal
    from online_school.jobs.service import AnalysisService
    from online_school.storage.sqlite_store import SqliteAnalysisStore

    store = SqliteAnalysisStore(database)
    try:
        service = AnalysisService(store, registry=None)
        enqueue = service.submit("cli-1", "template", {}, idempotency_key="lost-1")
    finally:
        store.close()

    first = _capture(["recover", "--db", str(database)])
    assert first["interrupted"] == [enqueue.job.job_id]
    assert first["confirmed"] == []

    # the second pass finds nothing unfinished: history is not rewritten twice
    second = _capture(["recover", "--db", str(database)])
    assert second["interrupted"] == []

    status = _capture(["status", "--job-id", enqueue.job.job_id, "--db", str(database)])
    assert status["job"]["status"] == "failed"
    assert status["job"]["error_code"] == "interrupted"


def test_summary_reads_structured_log():
    _directory, _database, _job_id, log_file = _prepared_database()
    summary = _capture(["summary", "--log-file", str(log_file)])
    assert summary["counts_by_status"] == {"succeeded": 1}
    assert summary["jobs"] == 1
    assert summary["total_duration_ms"] >= 0
