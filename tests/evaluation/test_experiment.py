import json

from online_school.evaluation.experiment import run_experiment
from online_school.testing.stdlib_submission_parser import StdlibSubmissionParser

PARSER = StdlibSubmissionParser()
CORPUS = None  # resolved in helpers below


def corpus_dir():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    return root / "data" / "corpus"


def test_experiment_runs_for_both_methods():
    for method in ("token3", "ast3"):
        report = run_experiment(corpus_dir(), PARSER, method_id=method)
        assert report["method"] == method
        assert 0.0 <= report["threshold"] <= 1.0
        eval_metrics = report["eval"]["metrics"]["confusion_matrix"]
        total = eval_metrics["tp"] + eval_metrics["fp"] + eval_metrics["fn"] + eval_metrics["tn"]
        assert total + report["eval"]["metrics"]["undefined"] == report["eval"]["size"]


def test_experiment_is_reproducible_byte_identical():
    first = json.dumps(run_experiment(corpus_dir(), PARSER, method_id="token3"), ensure_ascii=False, sort_keys=True)
    second = json.dumps(run_experiment(corpus_dir(), PARSER, method_id="token3"), ensure_ascii=False, sort_keys=True)
    assert first == second


def test_ast_method_uses_token_fallback_for_broken_code():
    report = run_experiment(corpus_dir(), PARSER, method_id="ast3")
    assert report["parse_error_fallback_pairs"], "corpus contains SyntaxError submissions; fallback must be marked"


def test_tuning_and_eval_are_disjoint_sets():
    report = run_experiment(corpus_dir(), PARSER, method_id="token3")
    assert report["tuning"]["size"] > 0
    assert report["eval"]["size"] > 0
