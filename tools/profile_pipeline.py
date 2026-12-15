"""cProfile + tracemalloc profiling of the similarity pipeline.

Usage: python3 tools/profile_pipeline.py [records] [method]
Default: 1000 records, token3. Prints the top functions by own time (tottime)
and the top allocation sites - the input to the optimization decision.
"""
from __future__ import annotations

import cProfile
import io
import pstats
import sys
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from online_school.benchmark.synthetic import generate_synthetic_submissions  # noqa: E402
from online_school.similarity.pipeline import SimilarityPipeline  # noqa: E402
from online_school.testing.stdlib_submission_parser import StdlibSubmissionParser  # noqa: E402


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    method = sys.argv[2] if len(sys.argv) > 2 else "token3"
    records = generate_synthetic_submissions(count, seed=42)
    lines = [json_line(row) for row in records]
    parser = StdlibSubmissionParser()
    pipeline = SimilarityPipeline(parser, method_id=method)

    tracemalloc.start()
    profiler = cProfile.Profile()
    profiler.enable()
    run = pipeline.run_lines(iter(lines))
    profiler.disable()
    snapshot = tracemalloc.take_snapshot()
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(f"records={count} method={method} comparisons={len(run.comparisons)}")
    print(f"tracemalloc: current={current / 1024 / 1024:.1f} MB peak={peak / 1024 / 1024:.1f} MB")

    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream)
    stats.sort_stats("tottime").print_stats(14)
    print(stream.getvalue())

    snapshot_sites = tracemalloc_snapshot_sites(snapshot)
    print("top allocation sites:")
    print(snapshot_sites)


def tracemalloc_snapshot_sites(snapshot) -> str:
    stream = io.StringIO()
    for stat in snapshot.statistics("lineno")[:8]:
        stream.write(f"{stat}\n")
    return stream.getvalue()


def json_line(row: dict) -> str:
    import json

    return json.dumps(row, ensure_ascii=False)


if __name__ == "__main__":
    main()
