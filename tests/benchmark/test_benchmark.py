from online_school.benchmark.measure import run_benchmark
from online_school.benchmark.synthetic import generate_synthetic_submissions
from online_school.testing.stdlib_submission_parser import StdlibSubmissionParser

PARSER = StdlibSubmissionParser()


def test_synthetic_generation_is_deterministic():
    first = generate_synthetic_submissions(50, seed=7)
    second = generate_synthetic_submissions(50, seed=7)
    assert first == second
    assert len(first) == 50


def test_synthetic_code_is_valid_python():
    for row in generate_synthetic_submissions(30, seed=42):
        compile(row["code"], "<synthetic>", "exec")


def test_benchmark_report_structure_and_medians():
    report = run_benchmark(sizes=(20,), repeats=1, seed=42, method_ids=("token3",), parser=PARSER)
    assert report["environment"]["python"]
    assert report["parameters"]["seed"] == 42
    entries = report["methods"]["token3"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["size"] == 20
    assert entry["wall_seconds_median"] > 0
    assert entry["peak_mb_median"] > 0
    assert entry["runs"][0]["repeat"] == 1


def test_benchmark_median_of_three_runs():
    report = run_benchmark(sizes=(15,), repeats=3, seed=42, method_ids=("token3",), parser=PARSER)
    runs = report["methods"]["token3"][0]["runs"]
    assert len(runs) == 3
    walls = sorted(item["wall_seconds"] for item in runs)
    median = report["methods"]["token3"][0]["wall_seconds_median"]
    assert median == walls[1]
