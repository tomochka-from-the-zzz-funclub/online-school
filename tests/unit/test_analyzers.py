from online_school.application.analyzers.length_analyzer import LengthAnalyzer
from online_school.application.analyzers.template_analyzer import TemplateAnalyzer
from online_school.domain.models.assignment import Assignment
from online_school.infrastructure.assignments.json_assignment_provider import AnalysisContextImpl


def test_length_analyzer_counts_non_empty_lines(submission):
    report = LengthAnalyzer().analyze(submission, object())
    assert report.score is None
    assert report.metrics["text_non_empty_lines"] == 2
    assert report.metrics["code_non_empty_lines"] == 1


def test_template_analyzer_reports_allowed_match(submission):
    context = AnalysisContextImpl(Assignment("lab-1", "Test", (), ("hello",)))
    report = TemplateAnalyzer().analyze(submission, context)
    assert report.similarity is not None
    assert report.similarity.is_allowed_match is True
    assert report.evidence[0].line_start == 1


def test_analyzers_do_not_mutate_submission(submission):
    before = (submission.submission_id, submission.student_id, submission.text, submission.code)
    LengthAnalyzer().analyze(submission, object())
    context = AnalysisContextImpl(Assignment("lab-1", "Test", (), ("hello",)))
    TemplateAnalyzer().analyze(submission, context)
    after = (submission.submission_id, submission.student_id, submission.text, submission.code)
    assert after == before


def test_evidence_line_ranges_are_within_original_content(submission):
    context = AnalysisContextImpl(Assignment("lab-1", "Test", (), ("hello",)))
    report = TemplateAnalyzer().analyze(submission, context)
    original_lines = submission.text.splitlines()
    for item in report.evidence:
        source = submission.text if item.source == "text" else submission.code
        line_count = len(source.splitlines())
        assert 1 <= item.line_start <= item.line_end <= line_count
        assert original_lines[item.line_start - 1] == item.matched_text
