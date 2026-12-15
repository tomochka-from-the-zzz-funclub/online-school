"""Dependency-free test runner.

Runs pytest-style test functions (plain ``test_*`` functions with asserts) from
the lab-2 test directories without installing pytest. Intended for the docker
verification environment (python:3.12-slim has no third-party packages).

Usage: python3 tools/run_tests.py [directories...]
Default directories: tests/similarity tests/evaluation tests/benchmark tests/corpus
"""
from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIRS = (
    "tests/similarity",
    "tests/evaluation",
    "tests/benchmark",
    "tests/corpus",
    "tests/jobs",
    "tests/storage",
    "tests/plugins",
    "tests/decisions",
    "tests/cli",
)


def _load_module(path: Path, unique_name: str):
    spec = importlib.util.spec_from_file_location(unique_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique_name] = module
    spec.loader.exec_module(module)
    return module


def _discover(directory: Path) -> list[Path]:
    return sorted(directory.glob("test_*.py"))


def main(argv: list[str]) -> int:
    directories = [ROOT / item for item in (argv or DEFAULT_DIRS)]
    sys.path.insert(0, str(ROOT / "src"))
    passed, failed = 0, 0
    failures: list[str] = []
    for directory in directories:
        for path in _discover(directory):
            module_name = f"lab2_{path.parent.name}_{path.stem}"
            try:
                module = _load_module(path, module_name)
            except Exception:  # noqa: BLE001
                failed += 1
                failures.append(f"{path}: import error\n{traceback.format_exc()}")
                continue
            tests = [getattr(module, name) for name in dir(module) if name.startswith("test_")]
            tests = [item for item in tests if callable(item)]
            for test in tests:
                try:
                    test()
                    passed += 1
                except Exception:  # noqa: BLE001
                    failed += 1
                    failures.append(f"{path}:{test.__name__}\n{traceback.format_exc()}")
    print(f"passed: {passed}, failed: {failed}")
    for failure in failures:
        print("-" * 70)
        print(failure)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
