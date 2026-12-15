"""TeacherDecision tests: validation, history, analyzer-never-decides."""
import inspect
from datetime import datetime, timezone

import online_school.jobs.analyzers as analyzers_module
from online_school.decisions import TeacherDecision, TeacherOutcome, validate_decision
from online_school.domain.models.submission import Submission
from online_school.jobs.service import AnalysisService, JobSpec
from online_school.storage.memory_store import MemoryAnalysisStore
from online_school.testing.async_adapters import ScriptedAdapter


def _decision(outcome: str, rationale: str, decision_id: str, created_at: str) -> TeacherDecision:
    return TeacherDecision(
        decision_id=decision_id,
        report_id="job-1",
        teacher_id="teacher-a",
        outcome=TeacherOutcome(outcome),
        rationale=rationale,
        created_at=created_at,
    )


def test_outcome_must_be_from_the_fixed_set():
    for outcome in ("no_issue", "needs_clarification", "policy_violation"):
        validate_decision(outcome=outcome, rationale="ok", teacher_id="t-1", report_id="job-1")
    try:
        validate_decision(outcome="auto_fail", rationale="ok", teacher_id="t-1", report_id="job-1")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown outcomes must be rejected")


def test_policy_violation_requires_non_empty_rationale():
    try:
        validate_decision(outcome="policy_violation", rationale="   ", teacher_id="t-1", report_id="job-1")
    except ValueError:
        pass
    else:
        raise AssertionError("policy_violation without rationale must be rejected")
    # an analyzer score never fills the rationale automatically
    try:
        TeacherDecision(
            decision_id="d-1",
            report_id="job-1",
            teacher_id="t-1",
            outcome=TeacherOutcome.POLICY_VIOLATION,
            rationale="",
            created_at="2026-12-10T10:00:00+00:00",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("constructor must enforce the same rule")


def test_blank_teacher_or_report_reference_rejected():
    try:
        validate_decision(outcome="no_issue", rationale="x", teacher_id="  ", report_id="job-1")
    except ValueError:
        pass
    else:
        raise AssertionError("blank teacher_id must be rejected")
    try:
        validate_decision(outcome="no_issue", rationale="x", teacher_id="t-1", report_id="")
    except ValueError:
        pass
    else:
        raise AssertionError("blank report_id must be rejected")


def test_two_decisions_are_history_not_overwrite():
    store = MemoryAnalysisStore()
    first = _decision("no_issue", "ok", "d-1", "2026-12-10T10:00:00+00:00")
    second = _decision("policy_violation", "совпадение по шаблону", "d-2", "2026-12-11T10:00:00+00:00")
    assert store.save_decision(first) == "saved"
    assert store.save_decision(second) == "saved"
    history = store.decisions_for_report("job-1")
    assert [item.decision_id for item in history] == ["d-1", "d-2"], "both decisions survive"


def test_analyzer_never_creates_decisions():
    async def scenario():
        store = MemoryAnalysisStore()
        service = AnalysisService(
            store,
            registry=None,
            concurrency_limit=1,
            queue_limit=5,
            job_timeout=5.0,
            adapter_factory=lambda job: ScriptedAdapter("ok"),
        )
        submission = Submission(
            submission_id="s-1",
            student_id="u-1",
            assignment_id="lab-001",
            submitted_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
            text="решение",
            code="print(1)",
            ai_declaration=False,
        )
        service.save_submission(submission)
        await service.execute_specs([JobSpec(submission, "template", {}, idempotency_key="k-1")])
        return store

    store = asyncio.run(scenario())
    job = store.jobs_for_submission("s-1")[0]
    assert store.get_report(job.job_id) is not None
    assert store.decisions_for_report(job.job_id) == [], "the analyzer must not assign outcomes"
    source = inspect.getsource(analyzers_module)
    assert "TeacherDecision" not in source, "analyzers module must not even reference decisions"
