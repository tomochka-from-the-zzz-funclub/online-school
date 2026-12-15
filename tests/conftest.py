from datetime import datetime
from online_school.domain.models.submission import Submission
import pytest


@pytest.fixture
def submission() -> Submission:
    return Submission("sub-1", "student-1", "lab-1", datetime.fromisoformat("2026-12-14T10:00:00+03:00"), "hello\n\nworld", "print(1)\n", False)
