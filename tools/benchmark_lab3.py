"""Lab-3 measurements: sequential vs concurrent execution on one workload.

Workload model (fixed, same job set for every mode):
  - io scenario: N=40 jobs, adapter delay 50 ms (I/O-like: the "slow adapter");
  - cpu scenario: N=40 jobs, pure-python burn of 200k iterations each;
  - similarity scenario: N=35 jobs, the real lab-2 similarity worker over the
    study corpus (one job per corpus submission).

Modes: sequential (one job at a time), executor over threads (concurrency 8
for io / 4 for cpu), executor over processes (concurrency 4 for cpu).
Expected (verified in REPORT.md): io speeds up ~with concurrency; pure python
CPU does not speed up on threads (GIL) but does on processes; the real
similarity worker is small enough that process spawn overhead can dominate -
an absence of speedup is also a documented result.

Reported per mode: wall time, throughput (jobs/s), error count.
Usage: python3 tools/benchmark_lab3.py [--output reports/lab3_concurrency.json]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from online_school.domain.models.submission import Submission  # noqa: E402
from online_school.jobs.analyzers import CpuAnalyzerAdapter, similarity_worker  # noqa: E402
from online_school.jobs.executor import BoundedAnalysisExecutor  # noqa: E402
from online_school.testing.async_adapters import burn_worker, sleep_worker  # noqa: E402

IO_JOBS = 40
IO_DELAY = 0.05
CPU_JOBS = 40
CPU_ITERATIONS = 200_000
REPEATS = 3


def _submission(index: int) -> Submission:
    base = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone(timedelta(hours=3)))
    return Submission(
        submission_id=f"bench-{index:03d}",
        student_id=f"u-{index:03d}",
        assignment_id="lab-001",
        submitted_at=base + timedelta(minutes=index),
        text="измерение",
        code="print(1)",
        ai_declaration=False,
    )


class _DelayAdapter:
    """I/O-like slow adapter (asyncio.sleep) - cancelable, loop-friendly."""

    def __init__(self, delay: float) -> None:
        self._delay = delay

    async def analyze(self, job, config, submission):
        await asyncio.sleep(self._delay)
        return {"ok": True}


def _errors(executor: BoundedAnalysisExecutor) -> int:
    return sum(
        1 for job in executor.jobs.values()
        if job.status.value in ("failed", "timeout")
    )


def _measure(name: str, runner, jobs: int, repeats: int = REPEATS) -> dict:
    walls: list[float] = []
    errors = 0
    for _ in range(repeats):
        wall, errors = runner()
        walls.append(wall)
    median = statistics.median(walls)
    return {
        "mode": name,
        "jobs": jobs,
        "wall_seconds_median": round(median, 4),
        "wall_seconds_all": [round(item, 4) for item in walls],
        "throughput_jobs_per_sec": round(jobs / median, 2) if median > 0 else 0.0,
        "errors": errors,
    }


def _run_sequential_io() -> tuple[float, int]:
    adapter = _DelayAdapter(IO_DELAY)

    async def one(submission):
        return await adapter.analyze(None, {}, submission)

    async def scenario():
        started = time.perf_counter()
        for index in range(IO_JOBS):
            await one(_submission(index))
        return time.perf_counter() - started, 0

    return asyncio.run(scenario())


def _run_executor_io(concurrency: int) -> tuple[float, int]:
    async def scenario():
        adapter = _DelayAdapter(IO_DELAY)
        executor = BoundedAnalysisExecutor(
            concurrency_limit=concurrency,
            queue_limit=IO_JOBS,
            job_timeout=30.0,
            adapter_for=lambda job: adapter,
        )
        started = time.perf_counter()
        for index in range(IO_JOBS):
            executor.submit(_submission(index), "template", {})
        await executor.drain()
        await executor.close()
        return time.perf_counter() - started, _errors(executor)

    return asyncio.run(scenario())


def _run_pool_cpu(pool_factory, concurrency: int) -> tuple[float, int]:
    pool = pool_factory(concurrency)
    adapter = CpuAnalyzerAdapter(
        burn_worker,
        pool,
        payload_builder=lambda job, config, submission: {"iterations": CPU_ITERATIONS},
    )

    async def scenario():
        executor = BoundedAnalysisExecutor(
            concurrency_limit=concurrency,
            queue_limit=CPU_JOBS,
            job_timeout=300.0,
            adapter_for=lambda job: adapter,
        )
        started = time.perf_counter()
        for index in range(CPU_JOBS):
            executor.submit(_submission(index), "template", {})
        await executor.drain()
        await executor.close()
        return time.perf_counter() - started, _errors(executor)

    try:
        return asyncio.run(scenario())
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def _run_sequential_cpu() -> tuple[float, int]:
    started = time.perf_counter()
    for index in range(CPU_JOBS):
        burn_worker({"iterations": CPU_ITERATIONS})
    return time.perf_counter() - started, 0


def _similarity_payload_builder(job, config, submission) -> dict:
    from online_school.jobs.analyzers import _submission_row

    return {
        "submission": _submission_row(submission),
        "reference_path": config["reference_path"],
        "method": "token3",
        "top_k": 3,
        "exclude_same_student": True,
        "allowed_templates": [],
    }


def _run_similarity_processes(concurrency: int) -> tuple[float, int]:
    corpus = ROOT / "data" / "corpus" / "submissions.jsonl"
    templates = json.loads((ROOT / "data" / "corpus" / "assignments.json").read_text(encoding="utf-8"))
    templates_map = {row["assignment_id"]: tuple(row.get("allowed_templates", ())) for row in templates}
    pool = ProcessPoolExecutor(max_workers=concurrency)
    adapter = CpuAnalyzerAdapter(similarity_worker, pool, _similarity_payload_builder)

    async def scenario():
        executor = BoundedAnalysisExecutor(
            concurrency_limit=concurrency,
            queue_limit=100,
            job_timeout=300.0,
            adapter_for=lambda job: adapter,
        )
        rows = [line for line in corpus.read_text(encoding="utf-8").splitlines() if line.strip()]
        started = time.perf_counter()
        for index, raw in enumerate(rows):
            row = json.loads(raw)
            submission = Submission(
                submission_id=row["submission_id"],
                student_id=row["student_id"],
                assignment_id=row["assignment_id"],
                submitted_at=datetime.fromisoformat(row["submitted_at"]),
                text=row["text"],
                code=row["code"],
                ai_declaration=row["ai_declaration"],
            )
            executor.submit(
                submission,
                "similarity",
                {"reference_path": str(corpus)},
                idempotency_key=None,
            )
        await executor.drain()
        await executor.close()
        return time.perf_counter() - started, _errors(executor)

    try:
        return asyncio.run(scenario())
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "lab3_concurrency.json")
    args = parser.parse_args()

    report = {
        "environment": {
            "python": platform_python(),
            "workload": {
                "io": f"{IO_JOBS} jobs x {IO_DELAY}s delay",
                "cpu": f"{CPU_JOBS} jobs x {CPU_ITERATIONS} iterations",
                "similarity": "35 corpus submissions vs the corpus (token3)",
            },
            "repeats": REPEATS,
            "aggregation": "median of repeats",
        },
        "scenarios": [],
    }
    report["scenarios"].append(_measure("io_sequential", _run_sequential_io, IO_JOBS))
    report["scenarios"].append(_measure("io_executor_threads_c8", lambda: _run_executor_io(8), IO_JOBS))
    report["scenarios"].append(_measure("cpu_sequential", _run_sequential_cpu, CPU_JOBS))
    report["scenarios"].append(_measure("cpu_executor_threads_c4", lambda: _run_pool_cpu(ThreadPoolExecutor, 4), CPU_JOBS))
    report["scenarios"].append(_measure("cpu_executor_processes_c4", lambda: _run_pool_cpu(ProcessPoolExecutor, 4), CPU_JOBS))
    similarity_jobs = len([line for line in (ROOT / "data" / "corpus" / "submissions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()])
    report["scenarios"].append(_measure("similarity_executor_processes_c4", lambda: _run_similarity_processes(4), similarity_jobs))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def platform_python() -> str:
    import platform
    import sys

    return f"{platform.python_implementation()} {sys.version.split()[0]}"


if __name__ == "__main__":
    main()
