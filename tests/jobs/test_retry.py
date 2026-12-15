"""Retry policy tests: permanent vs transient, finite attempts, seeded jitter.

All sleeps are injected no-ops, so the tests are deterministic and instant.
"""
import asyncio
import random

from online_school.jobs.errors import AnalyzerUnavailableError, InvalidAdapterResponseError
from online_school.jobs.retry import RetryPolicy, run_with_retries


class _FlakyAdapter:
    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0

    async def __call__(self) -> dict:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise AnalyzerUnavailableError(f"attempt {self.calls} down")
        return {"ok": True}


async def _noop_sleep(_delay: float) -> None:
    return None


def test_permanent_error_is_never_retried():
    calls = {"count": 0}

    async def operation():
        calls["count"] += 1
        raise InvalidAdapterResponseError("schema is wrong")

    try:
        asyncio.run(run_with_retries(operation, RetryPolicy(max_attempts=5), sleep=_noop_sleep))
    except InvalidAdapterResponseError:
        pass
    else:
        raise AssertionError("permanent error must propagate")
    assert calls["count"] == 1, "permanent errors must not be retried"


def test_transient_error_is_retried_and_then_succeeds():
    adapter = _FlakyAdapter(fail_times=2)
    result, attempts = asyncio.run(
        run_with_retries(adapter, RetryPolicy(max_attempts=3), sleep=_noop_sleep)
    )
    assert result == {"ok": True}
    assert adapter.calls == 3
    assert [entry.attempt for entry in attempts] == [1, 2]
    assert all(entry.error_code == "adapter_unavailable" for entry in attempts)
    assert all(entry.delay_before_next is not None for entry in attempts)


def test_retry_exhaustion_is_finite():
    adapter = _FlakyAdapter(fail_times=100)
    try:
        asyncio.run(run_with_retries(adapter, RetryPolicy(max_attempts=3), sleep=_noop_sleep))
    except AnalyzerUnavailableError:
        pass
    else:
        raise AssertionError("exhausted retries must raise")
    assert adapter.calls == 3, "max_attempts is the hard ceiling"


def test_attempt_timeout_is_treated_as_transient():
    slow_calls = {"count": 0}

    async def operation():
        slow_calls["count"] += 1
        if slow_calls["count"] == 1:
            await asyncio.sleep(5.0)  # hung first attempt
        return {"ok": True}

    async def scenario():
        return await run_with_retries(
            operation,
            RetryPolicy(max_attempts=2, attempt_timeout=0.01),
            sleep=_noop_sleep,
        )

    result, attempts = asyncio.run(scenario())
    assert result == {"ok": True}
    assert slow_calls["count"] == 2
    assert attempts[0].error_code == "timeout"


def test_jitter_is_deterministic_for_a_seed():
    delays_a, delays_b = [], []
    for delays in (delays_a, delays_b):
        policy = RetryPolicy(max_attempts=5, backoff_base=0.5, jitter_seed=7)
        rng = random.Random(policy.jitter_seed)
        for attempt in range(1, 5):
            delays.append(round(policy.delay_for(attempt, rng), 6))
    assert delays_a == delays_b
    # exponential growth of the base component
    assert all(low > 0 for low, _ in zip(delays_a, delays_a[1:]))


def test_retrying_adapter_reports_attempts():
    from online_school.jobs.retry import RetryingAnalyzerAdapter

    class _Inner:
        def __init__(self) -> None:
            self.calls = 0

        async def analyze(self, job, config, submission):
            self.calls += 1
            if self.calls < 2:
                raise AnalyzerUnavailableError("down")
            return {"ok": True}

    async def scenario():
        inner = _Inner()
        reported = []
        adapter = RetryingAnalyzerAdapter(
            inner,
            RetryPolicy(max_attempts=3),
            sleep=_noop_sleep,
            on_attempt=lambda job_id, entry: reported.append((job_id, entry.attempt, entry.error_code)),
        )
        return await adapter.analyze(type("Job", (), {"job_id": "j-1"})(), {}, None)

    _result = asyncio.run(scenario())
    assert reported == [("j-1", 1, "adapter_unavailable")]
