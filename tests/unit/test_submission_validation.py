import pytest
from online_school.infrastructure.validation.submission_parser import SubmissionParser, SubmissionParseError


def test_valid_json(submission):
    import json
    raw = json.dumps({"submission_id": submission.submission_id, "student_id": submission.student_id, "assignment_id": submission.assignment_id, "submitted_at": submission.submitted_at.isoformat(), "text": submission.text, "code": submission.code, "ai_declaration": False})
    assert SubmissionParser().parse_json(raw) == submission


@pytest.mark.parametrize("raw", ["{broken", "[]", '{"submission_id":"x","student_id":"","assignment_id":"a","submitted_at":"2026-01-01T10:00:00","text":"","code":"","ai_declaration":false}'])
def test_invalid_input(raw):
    with pytest.raises(SubmissionParseError):
        SubmissionParser().parse_json(raw)


def test_unknown_field_rejected():
    raw = '{"submission_id":"x","student_id":"s","assignment_id":"a","submitted_at":"2026-01-01T10:00:00+00:00","text":"","code":"","ai_declaration":false,"extra":1}'
    with pytest.raises(SubmissionParseError):
        SubmissionParser().parse_json(raw)
