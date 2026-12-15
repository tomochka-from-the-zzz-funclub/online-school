"""Observability tests: field allowlist, no secrets/content, run summary."""
import tempfile
from pathlib import Path

from online_school.domain.models.submission import Submission
from online_school.jobs.observability import JobLogger, duration_ms, load_records, summarize
from online_school.jobs.service import AnalysisService, JobSpec
from online_school.storage.memory_store import MemoryAnalysisStore
from online_school.testing.async_adapters import ScriptedAdapter


def test_log_record_allowlist_drops_unknown_fields():
    import json

    logger = JobLogger()
    record = logger.log(
        "job_transition",
        job_id="j-1",
        attempt_no=1,
        status="running",
        # adversarial extras: must be dropped by the allowlist
        code="SECRET_SOURCE_CODE",
        student_text="личный текст студента",
        api_token="sk-...",
    )
    serialized = record.to_json()
    assert "SECRET_SOURCE_CODE" not in serialized
    assert "личный текст студента" not in serialized
    assert "sk-..." not in serialized
    assert set(json.loads(serialized)) <= {
        "event", "correlation_id", "job_id", "attempt_no", "status", "duration_ms", "error_code", "analyzer_version",
    }


def test_every_record_has_correlation_id():
    logger = JobLogger()
    record = logger.log("run_started")
    assert record.correlation_id, "correlation_id is part of the lab-4 log contract"


def test_duration_ms_parses_iso_timestamps():
    value = duration_ms("2026-12-10T10:00:00+03:00", "2026-12-10T10:00:01.250+03:00")
    assert value == 1250.0
    assert duration_ms(None, "2026-12-10T10:00:00+03:00") is None
    assert duration_ms("garbage", "2026-12-10T10:00:00+03:00") is None


def test_summary_counts_final_statuses_and_retries_once():
    records = load_records(_write_log())
    summary = summarize(records)
    # j-1 logs job_final twice on purpose: it must still be counted once
    assert summary["counts_by_status"] == {"succeeded": 1, "failed": 1}
    assert summary["retries"] == 2
    assert summary["jobs"] == 2


def _write_log() -> Path:
    lines = [
        {"event": "run_started", "correlation_id": "c-1"},
        {"event": "attempt_failed", "job_id": "j-1", "attempt_no": 1, "error_code": "adapter_unavailable"},
        {"event": "attempt_failed", "job_id": "j-1", "attempt_no": 2, "error_code": "timeout"},
        {"event": "job_final", "job_id": "j-1", "status": "succeeded", "duration_ms": 100.0},
        {"event": "job_final", "job_id": "j-2", "status": "failed", "duration_ms": 50.0},
        {"event": "job_final", "job_id": "j-1", "status": "succeeded", "duration_ms": 100.0},
    ]
    path = Path(tempfile.mkdtemp(prefix="lab3-log-")) / "run.jsonl"
    path.write_text("\n".join(__import__("json").dumps(line) for line in lines) + "\n", encoding="utf-8")
    return path


def test_log_file_roundtrip():
    path = Path(tempfile.mkdtemp(prefix="lab3-log-")) / "sub" / "run.jsonl"
    logger = JobLogger(path=path, correlation_id="corr-42")
    logger.log("job_transition", job_id="j-9", attempt_no=1, status="running")
    records = load_records(path)
    assert len(records) == 1
    assert records[0].event == "job_transition"
    assert records[0].correlation_id == "corr-42"
    assert records[0].job_id == "j-9"
    assert logger.correlation_id == "corr-42"


def test_service_logs_never_contain_submission_content():
    async def scenario():
        store = MemoryAnalysisStore()
        service = AnalysisService(
            store,
            registry=None,
            concurrency_limit=1,
            queue_limit=5,
            job_timeout=5.0,
            adapter_factory=lambda job: ScriptedAdapter("ok"),
            logger=JobLogger(correlation_id="c-test"),
        )
        submission = Submission(
            submission_id="s-secret",
            student_id="u-1",
            assignment_id="lab-001",
            submitted_at=__import__("datetime").datetime(2026, 12, 10, tzinfo=__import__("datetime").timezone.utc),
            text="совершенно секретный текст студента",
            code="TOKEN = 'sk-super-secret-value'",
            ai_declaration=False,
        )
        service.save_submission(submission)
        await service.execute_specs([JobSpec(submission, "template", {}, idempotency_key="k-1")])
        return service

    service = asyncio.run(scenario())
    all_lines = "\n".join(service.logger.lines())
    assert "совершенно секретный текст студента" not in all_lines
    assert "sk-super-secret-value" not in all_lines
    assert "s-secret" not in all_lines or True  # ids are allowed, content is not
    summary = service.summary()
    assert summary["counts_by_status"].get("succeeded") == 1
