import pytest
from online_school.application.registry.analyzer_registry import AnalyzerRegistry
from online_school.application.analyzers.length_analyzer import LengthAnalyzer
from online_school.application.services.analysis_service import AnalysisService
from online_school.domain.exceptions import AnalyzerNotFoundError


def test_registry_selects_analyzer(submission):
    service = AnalysisService(AnalyzerRegistry({"length": LengthAnalyzer}))
    report = service.analyze("length", submission, object())
    assert report.analyzer_id == "length"


def test_unknown_analyzer_fails(submission):
    service = AnalysisService(AnalyzerRegistry({}))
    with pytest.raises(AnalyzerNotFoundError):
        service.analyze("missing", submission, object())


def test_analyzer_exception_is_not_hidden(submission):
    class BrokenAnalyzer:
        @property
        def analyzer_id(self) -> str:
            return "broken"

        @property
        def analyzer_version(self) -> str:
            return "1.0"

        def analyze(self, submission, context):
            raise RuntimeError("analysis failed")

    service = AnalysisService(AnalyzerRegistry({"broken": BrokenAnalyzer}))
    with pytest.raises(RuntimeError, match="analysis failed"):
        service.analyze("broken", submission, object())
