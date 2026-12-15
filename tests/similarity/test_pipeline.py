import json
import tempfile
from datetime import datetime
from pathlib import Path

from online_school.similarity.pipeline import SimilarityPipeline, top_k
from online_school.testing.stdlib_submission_parser import StdlibSubmissionParser

PARSER = StdlibSubmissionParser()
TEMPLATES = {"lab-1": ("n = int(input())",)}


def _row(submission_id: str, student_id: str, assignment_id: str, code: str) -> str:
    return json.dumps({
        "submission_id": submission_id,
        "student_id": student_id,
        "assignment_id": assignment_id,
        "submitted_at": "2026-12-01T10:00:00+03:00",
        "text": "решение",
        "code": code,
        "ai_declaration": False,
    }, ensure_ascii=False)


def _write(rows: list[str]) -> Path:
    file = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
    file.write("\n".join(rows) + "\n")
    file.close()
    return Path(file.name)


def _pipeline(method: str = "token3") -> SimilarityPipeline:
    return SimilarityPipeline(PARSER, method_id=method, allowed_templates=TEMPLATES)


def _base_rows() -> list[str]:
    return [
        _row("s-1", "u-1", "lab-1", "value = int(input())\nprint(value)"),
        _row("s-2", "u-2", "lab-1", "value = int(input())\nprint(value)"),
        _row("s-3", "u-3", "lab-1", "print('другое')"),
        _row("s-4", "u-1", "lab-1", "value = int(input())\nprint(value + 1)"),  # resubmission of u-1
        _row("s-5", "u-4", "lab-2", "value = int(input())\nprint(value)"),  # another assignment
    ]


def test_self_match_excluded_and_cross_assignment_never_paired():
    run = _pipeline().run(_write(_base_rows()))
    for item in run.comparisons:
        assert item.pair.student_a != item.pair.student_b, "self-match must be excluded"
        assert item.pair.assignment_id == "lab-1", "pairs must stay inside one assignment"
    ids = {(item.pair.submission_a, item.pair.submission_b) for item in run.comparisons}
    assert ("s-1", "s-2") in ids
    assert all("s-5" not in pair for pair in ids), "another assignment must not be paired"


def test_repeated_versions_reported_separately():
    run = _pipeline().run(_write(_base_rows()))
    assert [(item.pair.submission_a, item.pair.submission_b) for item in run.repeated] == [("s-1", "s-4")]
    ids = {item.pair.submission_a for item in run.comparisons} | {item.pair.submission_b for item in run.comparisons}
    main_pairs = {(item.pair.submission_a, item.pair.submission_b) for item in run.comparisons}
    assert ("s-1", "s-4") not in main_pairs
    assert "s-4" in ids, "resubmission still participates in cross-student pairs"


def test_deterministic_order():
    first = _pipeline().run(_write(_base_rows()))
    second = _pipeline().run(_write(_base_rows()))
    assert [item.pair.submission_a for item in first.comparisons] == [item.pair.submission_a for item in second.comparisons]
    assert [item.primary.score for item in first.comparisons] == [item.primary.score for item in second.comparisons]


def test_broken_json_line_becomes_row_issue():
    rows = ["{broken json", _base_rows()[0]]
    run = _pipeline().run(_write(rows))
    assert len(run.issues) == 1
    assert run.issues[0]["line"] == "1"
    assert run.index_stats["submissions"] == 1


def test_ast_fallback_marks_parse_error():
    rows = [
        _row("s-1", "u-1", "lab-1", "value = int(input()\n"),  # SyntaxError
        _row("s-2", "u-2", "lab-1", "value = int(input())\nprint(value)"),
    ]
    run = _pipeline("ast3").run(_write(rows))
    assert len(run.comparisons) == 1
    item = run.comparisons[0]
    assert item.primary.status == "parse_error_fallback"
    assert item.used_method == "token3"
    assert item.primary.detail is not None and "SyntaxError" in item.primary.detail


def test_top_k_has_no_self_and_no_other_assignment():
    run = _pipeline().run(_write(_base_rows()))
    best = top_k(run, 10)
    # lab-1 cross-student pairs: (s-1,s-2),(s-1,s-3),(s-2,s-3),(s-2,s-4),(s-3,s-4);
    # (s-1,s-4) is the same student -> excluded, s-5 is another assignment
    assert len(best) == 5
    for item in best:
        assert item.primary.score is not None
        assert item.pair.student_a != item.pair.student_b


def test_top_k_for_single_submission():
    run = _pipeline().run(_write(_base_rows()))
    best = top_k(run, 10, "s-1")
    assert best
    for item in best:
        assert "s-1" in (item.pair.submission_a, item.pair.submission_b)


def test_evidence_lines_exist_in_sources():
    run = _pipeline().run(_write(_base_rows()))
    best = top_k(run, 1)
    assert best
    item = best[0]
    codes = {
        index.submission_id: index.code
        for index in (PARSER.parse_json(_base_rows()[0]), PARSER.parse_json(_base_rows()[1]))
    }
    for evidence in item.primary.evidence:
        if "первой работе" in evidence.explanation:
            code = codes[item.pair.submission_a]
        else:
            code = codes[item.pair.submission_b]
        lines = code.splitlines()
        assert 1 <= evidence.line_start <= evidence.line_end <= len(lines)
