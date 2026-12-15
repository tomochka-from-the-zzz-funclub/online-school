"""Shared contract tests for MemoryAnalysisStore and SqliteAnalysisStore.

The same scenarios run against both implementations:
  - submission storage keeps the original version;
  - idempotency: same key + same payload -> same job; same key + different
    payload -> conflict;
  - repeat after failed -> new attempt number under a new key;
  - transition validation against the shared status contract;
  - record_success is atomic: a mid-transaction failure leaves neither a
    report nor a succeeded status (rollback);
  - unfinished jobs are recovered as failed(interrupted);
  - a fresh instance over the same storage reads the previous run's data.
"""
import itertools
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from online_school.jobs.errors import IdempotencyConflictError, InvalidTransitionError
from online_school.jobs.hashing import config_hash, submission_content_hash
from online_school.jobs.models import JobRequest, JobStatus
from online_school.domain.models.submission import Submission
from online_school.storage.contracts import SubmissionRecord
from online_school.storage.memory_store import MemoryAnalysisStore
from online_school.storage.sqlite_store import SqliteAnalysisStore


def _record(identifier: str) -> SubmissionRecord:
    submission = Submission(
        submission_id=identifier,
        student_id=f"u-{identifier}",
        assignment_id="lab-001",
        submitted_at=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))),
        text="решение",
        code="print(1)",
        ai_declaration=False,
    )
    return SubmissionRecord(
        submission_id=submission.submission_id,
        student_id=submission.student_id,
        assignment_id=submission.assignment_id,
        submitted_at=submission.submitted_at.isoformat(),
        text=submission.text,
        code=submission.code,
        ai_declaration=submission.ai_declaration,
        submission_hash=submission_content_hash(submission),
    )


def _request(identifier: str, cfg: dict | None = None, key: str | None = None) -> JobRequest:
    config = cfg or {}
    return JobRequest(
        submission_id=identifier,
        submission_hash=_record(identifier).submission_hash,
        analyzer_id="template",
        config_hash=config_hash(config),
        config=config,
        idempotency_key=key,
        created_at="2026-12-10T10:00:00+03:00",
    )


def _raises(callable_):
    try:
        callable_()
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def _exercise_store(store) -> None:
    # --- submissions: saved once, original kept
    assert store.save_submission(_record("s-1")) == "saved"
    assert store.save_submission(_record("s-1")) == "kept"
    original = store.get_submission("s-1")
    assert original is not None and original.code == "print(1)"

    # --- idempotency: created -> existing (same payload, same job)
    job, outcome = store.submit_job(_request("s-1", {}, key="key-1"))
    assert outcome == "created" and job.attempt_no == 1
    again, outcome2 = store.submit_job(_request("s-1", {}, key="key-1"))
    assert outcome2 == "existing" and again.job_id == job.job_id

    # --- idempotency conflict: same key, different payload
    conflict = _raises(lambda: store.submit_job(_request("s-1", {"top_k": 5}, key="key-1")))
    assert isinstance(conflict, IdempotencyConflictError)

    # --- transition validation
    running = store.transition(job.job_id, JobStatus.RUNNING)
    assert running.status is JobStatus.RUNNING and running.started_at
    unknown = _raises(lambda: store.transition("no-such-job", JobStatus.SUCCEEDED))
    assert unknown is not None and "unknown job" in str(unknown)
    invalid = _raises(lambda: store.transition(job.job_id, JobStatus.RUNNING))
    assert isinstance(invalid, InvalidTransitionError)

    # --- rollback: crash inside the success transaction
    store.fail_next_success = RuntimeError("boom")
    failure = _raises(lambda: store.record_success(job.job_id, {"ok": True}, finished_at="2026-12-10T10:01:00+03:00"))
    assert isinstance(failure, RuntimeError)
    after_rollback = store.get_job(job.job_id)
    assert after_rollback is not None and after_rollback.status is JobStatus.RUNNING
    assert store.get_report(job.job_id) is None

    # --- success without report is impossible: report + status together
    done = store.record_success(job.job_id, {"ok": True}, finished_at="2026-12-10T10:02:00+03:00")
    assert done.status is JobStatus.SUCCEEDED
    report = store.get_report(job.job_id)
    assert report is not None and report.payload == {"ok": True}

    # --- repeat after failed: new key, attempt_no + 1
    second, outcome3 = store.submit_job(_request("s-1", {}, key="key-2"))
    assert outcome3 == "created" and second.attempt_no == 2

    # --- recovery of unfinished attempts
    queued, _ = store.submit_job(_request("s-1", {}, key="key-3"))
    assert queued.status is JobStatus.QUEUED
    recovered = store.recover_unfinished()
    assert {job.job_id for job in recovered} == {second.job_id, queued.job_id}
    for job in recovered:
        stored = store.get_job(job.job_id)
        assert stored is not None and stored.status is JobStatus.FAILED
        assert stored.error_code == "interrupted"
    assert store.get_job(job.job_id).status is JobStatus.SUCCEEDED


def test_memory_store_contract():
    counter = itertools.count(1)
    store = MemoryAnalysisStore(job_id_factory=lambda: f"mem-{next(counter):03d}")
    _exercise_store(store)
    assert len(store.list_jobs(limit=10)) >= 3


def test_sqlite_store_contract_and_read_after_restart():
    directory = Path(tempfile.mkdtemp(prefix="lab3-store-"))
    path = directory / "store.sqlite3"
    counter = itertools.count(1)
    store = SqliteAnalysisStore(path, job_id_factory=lambda: f"sql-{next(counter):03d}")
    try:
        _exercise_store(store)
        report_before = store.get_report([job for job in store.list_jobs(limit=50) if job.status is JobStatus.SUCCEEDED][0].job_id)
        assert report_before is not None
    finally:
        store.close()

    # --- restart: a fresh process opens the same file and sees the history
    restarted = SqliteAnalysisStore(path)
    try:
        submission = restarted.get_submission("s-1")
        assert submission is not None and submission.submission_hash == _record("s-1").submission_hash
        jobs = restarted.jobs_for_submission("s-1")
        assert len(jobs) == 3
        statuses = {job.status for job in jobs}
        assert JobStatus.SUCCEEDED in statuses and JobStatus.FAILED in statuses
        succeeded = [job for job in jobs if job.status is JobStatus.SUCCEEDED][0]
        report = restarted.get_report(succeeded.job_id)
        assert report is not None and report.payload == {"ok": True}
        # recovery is idempotent after a restart: nothing left unfinished
        assert restarted.recover_unfinished() == []
    finally:
        restarted.close()
