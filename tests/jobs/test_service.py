"""AnalysisService tests: idempotent enqueue, attempts, recovery, persistence."""
import asyncio

from online_school.domain.models.submission import Submission
from online_school.jobs.errors import IdempotencyConflictError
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


def _service(store, adapter) -> AnalysisService:
    return AnalysisService(
        store,
        registry=None,
        concurrency_limit=2,
        queue_limit=5,
        job_timeout=5.0,
        adapter_factory=lambda job: adapter,
    )


def test_execute_persists_succeeded_with_report_and_idempotent_repeat():
    store = MemoryAnalysisStore()
    adapter = ScriptedAdapter("ok")
    service = _service(store, adapter)
    service.save_submission(_submission("s-1"))

    summary = asyncio.run(service.execute_specs([
        JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-1"),
    ]))
    assert summary[0]["status"] == "succeeded"
    job = store.jobs_for_submission("s-1")[0]
    assert job.status is JobStatus.SUCCEEDED
    assert store.get_report(job.job_id) is not None

    # repeat of the same key returns the same job and does not execute again
    result = service.submit("s-1", "template", {}, idempotency_key="k-1")
    assert result.outcome == "existing"
    assert result.job.job_id == job.job_id
    assert len(adapter.calls) == 1


def test_conflicting_payload_under_same_key_is_rejected():
    store = MemoryAnalysisStore()
    adapter = ScriptedAdapter("ok")
    service = _service(store, adapter)
    service.save_submission(_submission("s-1"))
    service.submit("s-1", "template", {}, idempotency_key="k-1")
    try:
        service.submit("s-1", "template", {"top_k": 3}, idempotency_key="k-1")
    except IdempotencyConflictError:
        pass
    else:
        raise AssertionError("same key with a different payload must be a conflict")


def test_repeat_after_failed_is_new_attempt_under_new_key():
    store = MemoryAnalysisStore()
    adapter = ScriptedAdapter("error")
    service = _service(store, adapter)
    service.save_submission(_submission("s-1"))
    summary = asyncio.run(service.execute_specs([
        JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-1"),
    ]))
    assert summary[0]["status"] == "failed"
    assert summary[0]["error_code"] == "adapter_error"

    recovering = ScriptedAdapter("ok")
    service2 = AnalysisService(
        store,
        registry=None,
        concurrency_limit=2,
        queue_limit=5,
        job_timeout=5.0,
        adapter_factory=lambda job: recovering,
    )
    summary2 = asyncio.run(service2.execute_specs([
        JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-2"),
    ]))
    assert summary2[0]["status"] == "succeeded"
    jobs = store.jobs_for_submission("s-1")
    assert [job.attempt_no for job in jobs] == [1, 2]
    assert jobs[0].status is JobStatus.FAILED and jobs[1].status is JobStatus.SUCCEEDED
    # failed history is preserved, not overwritten
    assert store.get_report(jobs[1].job_id) is not None


def test_recover_marks_unfinished_interrupted():
    store = MemoryAnalysisStore()
    service = _service(store, ScriptedAdapter("ok"))
    service.save_submission(_submission("s-1"))
    enqueue = service.submit("s-1", "template", {}, idempotency_key="k-1")
    # simulate a crash: the job was created but never executed
    assert enqueue.job.status is JobStatus.QUEUED

    restarted = _service(store, ScriptedAdapter("ok"))
    recovered = restarted.recover()
    assert recovered["interrupted"] == [enqueue.job.job_id]
    assert recovered["confirmed"] == []
    stored = store.get_job(enqueue.job.job_id)
    assert stored is not None and stored.status is JobStatus.FAILED
    assert stored.error_code == "interrupted"
    # and a new attempt is possible under a fresh key
    result = restarted.submit("s-1", "template", {}, idempotency_key="k-2")
    assert result.outcome == "created" and result.job.attempt_no == 2
