"""Contract checks over the generated study corpus (data/corpus)."""
import json
from pathlib import Path

from online_school.evaluation.labels import load_pair_labels, load_corpus_manifest, validate_no_family_leakage

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def _submissions() -> list[dict]:
    rows = []
    for line in (CORPUS / "submissions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def test_corpus_size_requirements():
    manifest = load_corpus_manifest(CORPUS / "corpus_manifest.json")
    counts = manifest["counts"]
    assert counts["submissions"] >= 30, "corpus must contain at least 30 submissions"
    assert counts["pairs"] >= 40, "corpus must contain at least 40 labeled pairs"
    assert counts["template_only_pairs"] >= 5, "at least 5 pairs with the allowed template"
    assert counts["assignments"] >= 2


def test_every_pair_has_existing_same_assignment_different_student_submissions():
    by_id = {row["submission_id"]: row for row in _submissions()}
    labels = load_pair_labels(CORPUS / "pairs.jsonl")
    assert len(labels) >= 40
    for label in labels:
        a, b = by_id[label.submission_a], by_id[label.submission_b]
        assert a["assignment_id"] == label.assignment_id == b["assignment_id"]
        assert a["student_id"] != b["student_id"], "self-match must not appear in labeled pairs"


def test_labels_follow_provenance_semantics():
    labels = load_pair_labels(CORPUS / "pairs.jsonl")
    provenance = json.loads((CORPUS / "provenance.json").read_text(encoding="utf-8"))
    for label in labels:
        expected_derivation = provenance[label.submission_a]["family_id"] == provenance[label.submission_b]["family_id"]
        assert label.derivation_relation == expected_derivation
        if label.template_only:
            assert not label.derivation_relation, "template_only pair cannot also be a derivation pair"
            assert provenance[label.submission_a]["variant"] == "template_base"
            assert provenance[label.submission_b]["variant"] == "template_base"


def test_family_split_has_no_leakage_and_pairs_respect_it():
    manifest = load_corpus_manifest(CORPUS / "corpus_manifest.json")
    validate_no_family_leakage(manifest)  # must not raise
    tuning = set(manifest["split"]["tuning_families"])
    eval_families = set(manifest["split"]["eval_families"])
    assert tuning.isdisjoint(eval_families)
    labels = load_pair_labels(CORPUS / "pairs.jsonl")
    for label in labels:
        if label.split == "tuning":
            assert label.family_a in tuning and label.family_b in tuning
        elif label.split == "eval":
            assert label.family_a in eval_families and label.family_b in eval_families
        else:
            assert label.split == "cross_split"


def test_corrupted_manifest_leakage_is_detected():
    manifest = load_corpus_manifest(CORPUS / "corpus_manifest.json")
    broken = json.loads(json.dumps(manifest))
    broken["split"]["eval_families"] = list(broken["split"]["eval_families"]) + [broken["split"]["tuning_families"][0]]
    try:
        validate_no_family_leakage(broken)
    except ValueError as exc:
        assert "leakage" in str(exc)
    else:
        raise AssertionError("family leakage must be detected")


def test_resubmissions_recorded_and_handled_separately():
    manifest = load_corpus_manifest(CORPUS / "corpus_manifest.json")
    assert len(manifest["repeated_versions"]) >= 2
    labels = load_pair_labels(CORPUS / "pairs.jsonl")
    for group in manifest["repeated_versions"]:
        student = group["student_id"]
        for label in labels:
            if label.submission_a in group["submission_ids"] and label.submission_b in group["submission_ids"]:
                raise AssertionError("versions of one student must not be paired")


def test_assignments_declare_allowed_templates():
    assignments = json.loads((CORPUS / "assignments.json").read_text(encoding="utf-8"))
    assert len(assignments) >= 2
    for row in assignments:
        assert row["allowed_templates"], f"{row['assignment_id']} must declare allowed templates"


def test_no_fstrings_in_corpus_for_cross_version_determinism():
    # f-string tokenization differs between Python 3.11 and 3.12; the corpus
    # avoids them so features are interpreter-independent
    for row in _submissions():
        lowered = row["code"].replace(" ", "")
        assert "f'" not in lowered and 'f"' not in lowered, f"f-string in {row['submission_id']}"
