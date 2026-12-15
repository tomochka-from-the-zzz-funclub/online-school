"""Stage-A acceptance tests for the bounded executor.

All synchronization uses ScriptedAdapter events and generous wall-clock
ceilings - no random sleeps, so the tests are deterministic.
"""
import asyncio
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

from online_school.domain.models.submission import Submission
from online_school.jobs.analyzers import CpuAnalyzerAdapter
from online_school.jobs.errors import QueueFullError
from online_school.jobs.executor import BoundedAnalysisExecutor
from online_school.jobs.models import JobStatus
from online_school.testing.async_adapters import ScriptedAdapter, sleep_worker, square_worker


def _submission(identifier: str) -> Submission:
    from datetime import datetime, timedelta, timezone

    return Submission(
        submission_id=identifier,
        student_id=f"u-{identifier}",
        assignment_id="lab-001",
        submitted_at=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))) ,
        text="решение",
        code="print(1)",
        ai_declaration=False,
    )


def _make(**kwargs) -> BoundedAnalysisExecutor:
    defaults = dict(
        concurrency_limit=3,
        queue_limit=25,
        job_timeout=5.0,
        adapter_for=kwargs.pop("adapter_for"),
    )
    defaults.update(kwargs)
    return BoundedAnalysisExecutor(**defaults)


def test_twenty_jobs_with_limit_three_respect_concurrency():
    async def scenario():
        adapter = ScriptedAdapter("delay", delay=0.05)
        executor = _make(concurrency_limit=3, queue_limit=25, adapter_for=lambda job: adapter)
        jobs = [executor.submit(_submission(f"s-{i:02d}"), "template", {}) for i in range(20)]
        await adapter.wait_until_concurrency(3)
        await executor.drain()
        await executor.close()
        assert adapter.max_concurrent == 3, adapter.max_concurrent
        assert all(job.status is JobStatus.SUCCEEDED for job in jobs)
        assert len(adapter.finished) == 20

    asyncio.run(scenario())


def test_queue_overflow_is_explicit_rejection():
    async def scenario():
        adapter = ScriptedAdapter("hang")
        executor = _make(concurrency_limit=1, queue_limit=2, adapter_for=lambda job: adapter)
        first = executor.submit(_submission("s-1"), "template", {})
        await adapter.wait_until_concurrency(1)
        executor.submit(_submission("s-2"), "template", {})
        executor.submit(_submission("s-3"), "template", {})
        try:
            executor.submit(_submission("s-4"), "template", {})
        except QueueFullError:
            pass
        else:
            raise AssertionError("overflow must be an explicit rejection")
        assert executor.rejected == 1
        assert executor.inflight() == 3
        adapter.release()
        await executor.drain()
        await executor.close()
        assert first.status is JobStatus.SUCCEEDED

    asyncio.run(scenario())


def test_cancel_queued_job_transitions_to_canceled():
    async def scenario():
        adapter = ScriptedAdapter("hang")
        executor = _make(concurrency_limit=1, queue_limit=5, adapter_for=lambda job: adapter)
        running = executor.submit(_submission("s-1"), "template", {})
        queued = executor.submit(_submission("s-2"), "template", {})
        await adapter.wait_until_concurrency(1)
        canceled = executor.cancel(queued.job_id)
        assert canceled.status is JobStatus.CANCELED
        adapter.release()
        await executor.drain()
        await executor.close()
        assert running.status is JobStatus.SUCCEEDED
        assert executor.jobs[queued.job_id].status is JobStatus.CANCELED

    asyncio.run(scenario())


def test_cancel_running_job_and_worker_survives():
    async def scenario():
        hang = ScriptedAdapter("hang")
        ok = ScriptedAdapter("ok")
        executor = _make(
            concurrency_limit=2,
            queue_limit=5,
            adapter_for=lambda job: hang if job.submission_id == "s-1" else ok,
        )
        slow = executor.submit(_submission("s-1"), "template", {})
        await hang.wait_until_concurrency(1)
        executor.cancel(slow.job_id)
        await asyncio.sleep(0.05)
        assert executor.jobs[slow.job_id].status is JobStatus.CANCELED
        # the worker loop survived the canceled job: the next job still runs
        followup = executor.submit(_submission("s-2"), "template", {})
        await executor.drain()
        await executor.close()
        assert followup.status is JobStatus.SUCCEEDED
        assert ok.calls, "worker must keep serving the queue after a cancellation"

    asyncio.run(scenario())


def test_timeout_moves_job_to_timeout_status():
    async def scenario():
        adapter = ScriptedAdapter("hang")
        executor = _make(concurrency_limit=1, queue_limit=5, job_timeout=0.05, adapter_for=lambda job: adapter)
        job = executor.submit(_submission("s-1"), "template", {})
        await executor.drain()
        await executor.close()
        final = executor.jobs[job.job_id]
        assert final.status is JobStatus.TIMEOUT
        assert final.error_code == "timeout"

    asyncio.run(scenario())


def test_one_failure_does_not_lose_other_results():
    async def scenario():
        bad = ScriptedAdapter("error")
        good = ScriptedAdapter("ok")
        executor = _make(
            concurrency_limit=2,
            queue_limit=5,
            adapter_for=lambda job: bad if job.submission_id == "s-bad" else good,
        )
        failing = executor.submit(_submission("s-bad"), "template", {})
        healthy = [executor.submit(_submission(f"s-ok-{i}"), "template", {}) for i in range(3)]
        await executor.drain()
        await executor.close()
        assert executor.jobs[failing.job_id].status is JobStatus.FAILED
        assert executor.jobs[failing.job_id].error_code == "adapter_error"
        assert all(executor.jobs[job.job_id].status is JobStatus.SUCCEEDED for job in healthy)


    asyncio.run(scenario())


def test_adapter_codes_are_distinct():
    async def scenario():
        unavailable = ScriptedAdapter("unavailable")
        invalid = ScriptedAdapter("invalid")
        executor = _make(
            concurrency_limit=2,
            queue_limit=5,
            adapter_for=lambda job: unavailable if job.submission_id == "s-u" else invalid,
        )
        first = executor.submit(_submission("s-u"), "template", {})
        second = executor.submit(_submission("s-i"), "template", {})
        await executor.drain()
        await executor.close()
        assert executor.jobs[first.job_id].error_code == "adapter_unavailable"
        assert executor.jobs[second.job_id].error_code == "invalid_response"

    asyncio.run(scenario())


def test_close_leaves_no_running_tasks():
    async def scenario():
        adapter = ScriptedAdapter("hang")
        executor = _make(concurrency_limit=2, queue_limit=5, adapter_for=lambda job: adapter)
        job = executor.submit(_submission("s-1"), "template", {})
        await adapter.wait_until_concurrency(1)
        await executor.close()
        assert executor.inflight() == 0
        assert executor.jobs[job.job_id].status is JobStatus.CANCELED

    asyncio.run(scenario())


def test_cpu_analysis_in_threads_does_not_block_event_loop():
    async def scenario():
        loop = asyncio.get_running_loop()
        pool = ThreadPoolExecutor(max_workers=1)
        adapter = CpuAnalyzerAdapter(
            sleep_worker,
            pool,
            payload_builder=lambda job, config, submission: {"seconds": config["seconds"]},
        )
        ticks = 0
        stop = asyncio.Event()

        async def ticker():
            nonlocal ticks
            while not stop.is_set():
                ticks += 1
                await asyncio.sleep(0.01)

        ticker_task = asyncio.create_task(ticker())
        captured = {}
        executor = _make(
            concurrency_limit=1,
            queue_limit=5,
            job_timeout=5.0,
            adapter_for=lambda job: adapter,
            on_success=lambda job, report: captured.update({job.job_id: report}),
        )
        job = executor.submit(_submission("s-cpu"), "template", {"seconds": 0.2})
        await executor.drain()
        await executor.close()
        stop.set()
        await ticker_task
        pool.shutdown(wait=True)
        assert ticks >= 5, f"event loop was blocked: {ticks} ticks during 0.2s CPU job"
        assert captured[job.job_id] == {"slept": 0.2}
        assert loop is asyncio.get_running_loop()

    asyncio.run(scenario())


def test_real_process_pool_executes_picklable_worker():
    async def scenario():
        pool = ProcessPoolExecutor(max_workers=1)
        adapter = CpuAnalyzerAdapter(
            square_worker,
            pool,
            payload_builder=lambda job, config, submission: {"x": config["x"]},
        )
        captured = {}
        executor = _make(
            concurrency_limit=1,
            queue_limit=5,
            job_timeout=30.0,
            adapter_for=lambda job: adapter,
            on_success=lambda job, report: captured.update({job.job_id: report}),
        )
        job = executor.submit(_submission("s-proc"), "template", {"x": 5})
        await executor.drain()
        await executor.close()
        pool.shutdown(wait=True)
        assert captured[job.job_id] == {"square": 25}

    asyncio.run(scenario())
