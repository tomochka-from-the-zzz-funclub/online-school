"""CLI-level lab-3 tests: submit -> analyze -> status -> report via main(argv)."""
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


def test_submit_analyze_status_report_roundtrip():
    directory = Path(tempfile.mkdtemp(prefix="lab3-cli-"))
    source = directory / "submissions.jsonl"
    database = directory / "lab3.sqlite3"
    _write_submissions(source)

    submitted = _capture(["submit", "--file", str(source), "--db", str(database)])
    assert [row["result"] for row in submitted["submissions"]] == ["saved", "saved"]

    analyzed = _capture([
        "analyze",
        "--submission-id", "cli-1",
        "--analyzer", "template",
        "--db", str(database),
        "--pool", "thread",
        "--concurrency", "1",
        "--queue-limit", "2",
        "--job-timeout", "30",
        "--idempotency-key", "cli-key-1",
    ])
    assert len(analyzed["jobs"]) == 1
    job = analyzed["jobs"][0]
    assert job["status"] == "succeeded"
    assert job["outcome"] == "created"

    # repeat of the same command (same key) returns the existing job
    repeated = _capture([
        "analyze",
        "--submission-id", "cli-1",
        "--analyzer", "template",
        "--db", str(database),
        "--pool", "thread",
        "--idempotency-key", "cli-key-1",
    ])
    assert repeated["jobs"][0]["outcome"] == "existing"
    assert repeated["jobs"][0]["job_id"] == job["job_id"]

    status = _capture(["status", "--job-id", job["job_id"], "--db", str(database)])
    assert status["job"]["has_report"] is True
    assert status["job"]["status"] == "succeeded"

    report = _capture(["report", "--job-id", job["job_id"], "--db", str(database)])
    assert report["payload"]["analyzer_id"] == "template"
    assert report["payload"]["metrics"]["non_empty_lines"] >= 1

    # original submission content is untouched by analysis
    again = _capture(["submit", "--file", str(source), "--db", str(database)])
    assert [row["result"] for row in again["submissions"]] == ["kept", "kept"]


def test_analyze_all_batch_and_status_listing():
    directory = Path(tempfile.mkdtemp(prefix="lab3-cli-"))
    source = directory / "submissions.jsonl"
    database = directory / "lab3.sqlite3"
    _write_submissions(source)
    _capture(["submit", "--file", str(source), "--db", str(database)])

    batch = _capture([
        "analyze", "--all",
        "--analyzer", "template",
        "--db", str(database),
        "--pool", "thread",
        "--concurrency", "2",
        "--queue-limit", "1",
    ])
    assert len(batch["jobs"]) == 2
    assert all(item["status"] == "succeeded" for item in batch["jobs"])

    listing = _capture(["status", "--db", str(database)])
    assert len(listing["jobs"]) == 2
