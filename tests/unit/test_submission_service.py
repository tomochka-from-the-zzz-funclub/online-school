from online_school.application.services.submission_service import SubmissionService
from online_school.domain.exceptions import SubmissionConflictError
from online_school.infrastructure.repositories.in_memory_submission_repository import InMemorySubmissionRepository
import pytest


def test_accept_and_duplicate(submission):
    repo = InMemorySubmissionRepository()
    service = SubmissionService(repo)
    first = service.accept(submission)
    second = service.accept(submission)
    assert first.status == "accepted"
    assert second.status == "duplicate"
    assert repo.count() == 1


def test_conflict_does_not_overwrite(submission):
    repo = InMemorySubmissionRepository()
    service = SubmissionService(repo)
    service.accept(submission)
    changed = type(submission)(submission.submission_id, submission.student_id, submission.assignment_id, submission.submitted_at, "changed", submission.code, submission.ai_declaration)
    with pytest.raises(SubmissionConflictError):
        service.accept(changed)
    assert repo.get_by_id(submission.submission_id) == submission
    assert repo.count() == 1
