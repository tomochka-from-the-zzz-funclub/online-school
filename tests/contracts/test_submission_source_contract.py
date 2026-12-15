from pathlib import Path
from online_school.infrastructure.sources.in_memory_submission_source import InMemorySubmissionSource
from online_school.infrastructure.sources.jsonl_submission_source import JSONLSubmissionSource
from online_school.infrastructure.validation.submission_parser import SubmissionParser


def test_in_memory_source_contract(submission):
    with InMemorySubmissionSource([submission]) as items:
        assert list(items) == [submission]


def test_jsonl_source_closes_file(tmp_path: Path, submission):
    import json
    raw = json.dumps({"submission_id": submission.submission_id, "student_id": submission.student_id, "assignment_id": submission.assignment_id, "submitted_at": submission.submitted_at.isoformat(), "text": submission.text, "code": submission.code, "ai_declaration": False})
    path = tmp_path / "submissions.jsonl"
    path.write_text(raw + "\n", encoding="utf-8")
    source = JSONLSubmissionSource(path, SubmissionParser())
    with source as items:
        assert next(items)[1] == submission
    assert source._file is None


def test_jsonl_source_closes_file_after_early_stop(tmp_path: Path, submission):
    import json
    raw = json.dumps({"submission_id": submission.submission_id, "student_id": submission.student_id, "assignment_id": submission.assignment_id, "submitted_at": submission.submitted_at.isoformat(), "text": submission.text, "code": submission.code, "ai_declaration": False})
    path = tmp_path / "submissions.jsonl"
    path.write_text(raw + "\\n" + raw + "\\n", encoding="utf-8")
    source = JSONLSubmissionSource(path, SubmissionParser())
    with source as items:
        next(items)
        break_early = True
        assert break_early
    assert source._file is None
