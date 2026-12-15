"""Crash-recovery tests for the two modeled crash points.

The lab requires:
  - a stop after computing, before saving (job stays running, no report);
  - a stop after saving, before confirming (consistent state, safe repeat);
  - restart discovers the unfinished attempt and applies the recovery policy
    without overwriting history;
  - one canonical report per job; the re-record of the result is idempotent.
"""
import asyncio

from online_school.domain.models.submission import Submission
from online_school.jobs.errors import CrashError, ReportConflictError
from online_school.jobs.models import JobStatus
from online_school.jobs.service import AnalysisService, JobSpec
from online_school.storage.memory_store import MemoryAnalysisStore
from online_school.testing.async_adapters import ScriptedAdapter


def _submission(identifier: str) -> Submission:
    from datetime import datetime, timedelta, timezone

    return Submission(
        submission_id=identifier,
        student_id=f"u-{identifier}",
        assignment_id="lab-001",
        submitted_at=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))),
        text="решение",
        code="print(1)",
        ai_declaration=False,
    )


def _service(store, adapter, crash_hook=None) -> AnalysisService:
    return AnalysisService(
        store,
        registry=None,
        concurrency_limit=2,
        queue_limit=5,
        job_timeout=5.0,
        adapter_factory=lambda job: adapter,
        crash_hook=crash_hook,
    )


def _run(service: AnalysisService, *specs: JobSpec) -> list[dict]:
    return asyncio.run(service.execute_specs(list(specs)))


def test_crash_before_save_leaves_running_without_report():
    def crash(job, phase, report):
        if phase == "before_save":
            raise CrashError(phase)

    store = MemoryAnalysisStore()
    service = _service(store, ScriptedAdapter("ok"), crash_hook=crash)
    service.save_submission(_submission("s-1"))
    _run(service, JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-1"))

    stored = store.get_job([job for job in store.list_jobs(limit=10)][0].job_id)
    assert stored is not None
    assert stored.status is JobStatus.RUNNING, "killed mid-flight: status not finalized"
    assert store.get_report(stored.job_id) is None, "no canonical report before save"

    # restart: the unfinished attempt is discovered and finalized as interrupted
    restarted = _service(store, ScriptedAdapter("ok"))
    report = restarted.recover()
    assert report["interrupted"] == [stored.job_id]
    recovered = store.get_job(stored.job_id)
    assert recovered.status is JobStatus.FAILED
    assert recovered.error_code == "interrupted"

    # history preserved; a repeat is a new attempt under a new key
    result = restarted.submit("s-1", "template", {}, idempotency_key="k-2")
    assert result.outcome == "created" and result.job.attempt_no == 2
    jobs = store.jobs_for_submission("s-1")
    assert [job.status for job in jobs] == [JobStatus.FAILED, JobStatus.QUEUED]


def test_crash_after_save_is_consistent_and_repeat_is_idempotent():
    def crash(job, phase, report):
        if phase == "after_save":
            raise CrashError(phase)

    store = MemoryAnalysisStore()
    service = _service(store, ScriptedAdapter("ok"), crash_hook=crash)
    service.save_submission(_submission("s-1"))
    _run(service, JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-1"))

    job = store.jobs_for_submission("s-1")[0]
    assert job.status is JobStatus.SUCCEEDED
    stored_report = store.get_report(job.job_id)
    assert stored_report is not None

    # restart: no interrupted jobs, the result is confirmed without re-execution
    restarted = _service(store, ScriptedAdapter("ok"))
    report = restarted.recover()
    assert report["interrupted"] == []
    assert report["confirmed"] == [job.job_id]
    assert len([item for item in store.list_jobs(limit=10) if item.job_id == job.job_id]) == 1

    # repeat of the result record (idempotency after timeout-of-confirmation)
    again = store.record_success(job.job_id, stored_report.payload, finished_at="2026-12-10T12:00:00+03:00")
    assert again.status is JobStatus.SUCCEEDED
    reports = [item for item in store.list_jobs(limit=10)]
    assert sum(1 for item in reports if item.job_id == job.job_id) == 1
    assert store.get_report(job.job_id) is stored_report or store.get_report(job.job_id).payload == stored_report.payload


def test_conflicting_result_record_is_a_report_conflict():
    store = MemoryAnalysisStore()
    service = _service(store, ScriptedAdapter("ok"))
    service.save_submission(_submission("s-1"))
    _run(service, JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-1"))

    job = store.jobs_for_submission("s-1")[0]
    try:
        store.record_success(job.job_id, {"completely": "different"}, finished_at="2026-12-10T12:00:00+03:00")
    except ReportConflictError:
        pass
    else:
        raise AssertionError("a second canonical report must not be silently written")


def test_crash_of_one_job_does_not_lose_other_results():
    def crash(job, phase, report):
        if phase == "before_save" and job.submission_id == "s-bad":
            raise CrashError(phase)

    store = MemoryAnalysisStore()
    service = _service(store, ScriptedAdapter("ok"), crash_hook=crash)
    for identifier in ("s-bad", "s-good"):
        service.save_submission(_submission(identifier))
    _run(
        service,
        JobSpec(_submission("s-bad"), "template", {}, idempotency_key="k-1"),
        JobSpec(_submission("s-good"), "template", {}, idempotency_key="k-2"),
    )

    statuses = {job.submission_id: job.status for job in store.jobs_for_submission("s-bad")}
    statuses.update({f"good:{job.submission_id}": job.status for job in store.jobs_for_submission("s-good")})
    assert statuses["good:s-good"] is JobStatus.SUCCEEDED, "plugin/adapter failure of one job never loses the others"
    assert statuses["s-bad"] is JobStatus.RUNNING
