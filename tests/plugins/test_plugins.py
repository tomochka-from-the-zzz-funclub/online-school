"""Plugin API tests: enrichment, failure isolation, config loading."""
import json
import tempfile
from pathlib import Path

from online_school.domain.models.submission import Submission
from online_school.jobs.service import AnalysisService, JobSpec
from online_school.plugins.base import PluginRegistry
from online_school.plugins.builtin import code_stats_plugin
from online_school.storage.memory_store import MemoryAnalysisStore
from online_school.testing.async_adapters import ScriptedAdapter


def _submission(identifier: str = "s-1") -> Submission:
    from datetime import datetime, timezone

    return Submission(
        submission_id=identifier,
        student_id=f"u-{identifier}",
        assignment_id="lab-001",
        submitted_at=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc),
        text="решение",
        code="# Лабораторная\nn = int(input())\nprint(n % 10)",
        ai_declaration=False,
    )


class _GoodPlugin:
    plugin_id = "good"

    def process(self, submission, payload):
        return {"checked": True}


class _BoomPlugin:
    plugin_id = "boom"

    def process(self, submission, payload):
        raise RuntimeError("plugin exploded")


def test_plugin_enriches_payload_under_its_id():
    registry = PluginRegistry([_GoodPlugin(), code_stats_plugin])
    payload, diagnostics = registry.apply(_submission(), {"analyzer_id": "template"})
    assert diagnostics == []
    assert payload["plugins"]["good"] == {"checked": True}
    assert payload["plugins"]["code_stats"]["non_empty_lines"] == 3
    # canonical analyzer fields are untouched
    assert payload["analyzer_id"] == "template"


def test_failing_plugin_does_not_break_the_rest():
    registry = PluginRegistry([_BoomPlugin(), _GoodPlugin()])
    payload, diagnostics = registry.apply(_submission(), {"analyzer_id": "template"})
    assert payload["plugins"]["good"] == {"checked": True}, "the remaining plugins still run"
    assert len(diagnostics) == 1
    assert diagnostics[0]["plugin_id"] == "boom"
    assert diagnostics[0]["error_code"] == "plugin_error"
    assert "RuntimeError" in diagnostics[0]["message"]


def test_duplicate_plugin_ids_are_rejected():
    try:
        PluginRegistry([_GoodPlugin(), _GoodPlugin()])
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate plugin ids must be rejected")


def test_from_config_loads_module_attribute():
    path = Path(tempfile.mkdtemp(prefix="lab3-plugins-")) / "plugins.json"
    path.write_text(json.dumps([{"plugin": "online_school.plugins.builtin:code_stats_plugin"}]), encoding="utf-8")
    registry = PluginRegistry.from_config(path)
    assert registry.plugin_ids == ("code_stats",)


def test_failing_plugin_never_loses_the_report():
    import asyncio

    async def scenario():
        store = MemoryAnalysisStore()
        service = AnalysisService(
            store,
            registry=None,
            concurrency_limit=1,
            queue_limit=5,
            job_timeout=5.0,
            adapter_factory=lambda job: ScriptedAdapter("ok"),
            plugins=PluginRegistry([_BoomPlugin()]),
        )
        service.save_submission(_submission())
        summaries = await service.execute_specs([
            JobSpec(_submission(), "template", {}, idempotency_key="k-1"),
        ])
        return store, summaries

    store, summaries = asyncio.run(scenario())
    assert summaries[0]["status"] == "succeeded", "a failing plugin must not fail the job"
    job = store.jobs_for_submission("s-1")[0]
    report = store.get_report(job.job_id)
    assert report is not None
    assert report.payload["plugin_diagnostics"][0]["error_code"] == "plugin_error"


def test_analysis_plugin_protocol_shape():
    plugin = code_stats_plugin
    assert plugin.plugin_id == "code_stats"
    result = plugin.process(_submission(), {})
    assert set(result) == {"non_empty_lines", "code_length", "has_ai_declaration"}
