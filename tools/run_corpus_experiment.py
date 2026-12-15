"""Corpus experiment runner for dependency-free environments.

Runs the full evaluation experiment (token3 + ast3) over data/corpus with the
stdlib parser and prints the JSON reports. Used for docker verification where
pydantic/pytest are not installed; the CLI command `evaluate` runs the same
code with the Pydantic parser.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from online_school.evaluation.experiment import run_experiment  # noqa: E402
from online_school.testing.stdlib_submission_parser import StdlibSubmissionParser  # noqa: E402


def main() -> None:
    corpus_dir = ROOT / "data" / "corpus"
    for method in ("token3", "ast3"):
        report = run_experiment(corpus_dir, StdlibSubmissionParser(), method_id=method)
        print(f"===== {method} =====")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
