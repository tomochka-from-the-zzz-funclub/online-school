import json
from datetime import datetime

import pytest

from online_school.infrastructure.validation.submission_parser import SubmissionParser, SubmissionParseError
from online_school.testing.stdlib_submission_parser import StdlibSubmissionParser

VALID = {
    "submission_id": "s-1",
    "student_id": "u-1",
    "assignment_id": "lab-1",
    "submitted_at": "2026-12-01T10:00:00+03:00",
    "text": "решение",
    "code": "print(1)",
    "ai_declaration": False,
}

CASES = [
    dict(VALID),
    {**VALID, "submitted_at": "2026-12-01T10:00:00Z"},
    {**VALID, "text": "", "code": ""},
    {**VALID, "ai_declaration": True},
]


@pytest.mark.parametrize("row", CASES)
def test_valid_rows_parse_identically(row):
    raw = json.dumps(row, ensure_ascii=False)
    assert SubmissionParser().parse_json(raw) == StdlibSubmissionParser().parse_json(raw)


INVALID_CASES = [
    "{broken",
    "[]",
    json.dumps({**VALID, "extra": 1}),
    json.dumps({key: value for key, value in VALID.items() if key != "code"}),
    json.dumps({**VALID, "student_id": "  "}),
    json.dumps({**VALID, "submitted_at": "2026-12-01T10:00:00"}),
    json.dumps({**VALID, "submitted_at": "not-a-date"}),
    json.dumps({**VALID, "ai_declaration": "false"}),
    json.dumps({**VALID, "code": 5}),
]


@pytest.mark.parametrize("raw", INVALID_CASES)
def test_invalid_rows_rejected_by_both_parsers(raw):
    for parser in (SubmissionParser(), StdlibSubmissionParser()):
        with pytest.raises(SubmissionParseError):
            parser.parse_json(raw)
