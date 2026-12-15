"""SQLite backup/restore tests (stdlib backup API, consistent snapshots)."""
import asyncio
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from online_school.domain.models.submission import Submission
from online_school.jobs.hashing import submission_content_hash
from online_school.jobs.models import JobStatus
from online_school.jobs.service import AnalysisService, JobSpec
from online_school.storage.backup import backup_database, restore_database
from online_school.storage.contracts import SubmissionRecord
from online_school.storage.sqlite_store import SqliteAnalysisStore
from online_school.testing.async_adapters import ScriptedAdapter


def _submission(identifier: str) -> Submission:
    return Submission(
        submission_id=identifier,
        student_id=f"u-{identifier}",
        assignment_id="lab-001",
        submitted_at=datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))),
        text="решение",
        code="print(1)",
        ai_declaration=False,
    )


def test_backup_restore_roundtrip_preserves_state():
    directory = Path(tempfile.mkdtemp(prefix="lab3-backup-"))
    database = directory / "lab3.sqlite3"
    backup_file = directory / "backup" / "lab3.sqlite3.bak"

    store = SqliteAnalysisStore(database)
    try:
        service = AnalysisService(store, registry=None, adapter_factory=lambda job: ScriptedAdapter("ok"))
        service.save_submission(_submission("s-1"))
        asyncio.run(service.execute_specs([JobSpec(_submission("s-1"), "template", {}, idempotency_key="k-1")]))
        job = store.jobs_for_submission("s-1")[0]
        assert job.status is JobStatus.SUCCEEDED
    finally:
        store.close()

    backup_database(database, backup_file)

    # mutate the live database after the backup
    store = SqliteAnalysisStore(database)
    try:
        record = SubmissionRecord(
            submission_id="s-2",
            student_id="u-s-2",
            assignment_id="lab-001",
            submitted_at=_submission("s-2").submitted_at.isoformat(),
            text="другая",
            code="print(2)",
            ai_declaration=False,
            submission_hash=submission_content_hash(_submission("s-2")),
        )
        assert store.save_submission(record) == "saved"
    finally:
        store.close()

    restore_database(backup_file, database)

    # after restore the state equals the backup, not the mutated live database
    reopened = SqliteAnalysisStore(database)
    try:
        assert reopened.get_submission("s-1") is not None
        assert reopened.get_submission("s-2") is None, "post-backup mutation must be rolled back by restore"
        job = reopened.jobs_for_submission("s-1")[0]
        assert job.status is JobStatus.SUCCEEDED
        assert reopened.get_report(job.job_id) is not None
    finally:
        reopened.close()


def test_restore_refuses_same_source_and_target():
    directory = Path(tempfile.mkdtemp(prefix="lab3-backup-"))
    database = directory / "lab3.sqlite3"
    SqliteAnalysisStore(database).close()
    try:
        restore_database(database, database)
    except ValueError:
        pass
    else:
        raise AssertionError("restore must refuse to read and write the same file")
