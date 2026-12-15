from pathlib import Path
from online_school.adapters.cli.import_submissions import run_import
from online_school.application.services.submission_service import SubmissionService
from online_school.infrastructure.repositories.in_memory_submission_repository import InMemorySubmissionRepository
from online_school.infrastructure.validation.submission_parser import SubmissionParser


def test_import_continues_after_bad_json(tmp_path: Path):
    path = tmp_path / "input.jsonl"
    path.write_text('{broken\n{"submission_id":"s1","student_id":"u1","assignment_id":"a1","submitted_at":"2026-01-01T10:00:00+00:00","text":"t","code":"c","ai_declaration":false}\n', encoding="utf-8")
    report = run_import(path, SubmissionService(InMemorySubmissionRepository()), SubmissionParser())
    assert len(report["errors"]) == 1
    assert len(report["accepted"]) == 1
