"""End-to-end smoke test for the pre-commit hooks.

Installs the hooks from this repository revision into a temporary
consumer repository via its own `.pre-commit-config.yaml`, and covers
the full loop: hook installation from the consuming repository, config
resolution, validation failure when tests are missing, and generation
followed by a successful rerun.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = "qa"


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def _git(cwd: Path, *args: str) -> str:
    result = _run(["git", *args], cwd)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.fixture
def consumer_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a temporary consumer repository with a package module."""
    # The installed hook runs in a separate project with its own pyproject.toml.
    # Keep its coverage data separate from the parent pytest session.
    monkeypatch.delenv("COV_CORE_DATAFILE", raising=False)

    repo = tmp_path / "consumer"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "smoke-test@example.com")
    _git(repo, "config", "user.name", "pytest-mirror smoke test")

    package = repo / "src" / "demo"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "calculator.py").write_text("def add(a, b):\n    return a + b\n")

    (repo / "pyproject.toml").write_text(
        "[tool.pytest-mirror]\n"
        f'tests_dir = "{TESTS_DIR}"\n'
        "exit_non_zero_on_missing = true\n"
    )

    revision = _git(PROJECT_ROOT, "rev-parse", "HEAD")
    config = repo / ".pre-commit-config.yaml"
    config.write_text(
        "repos:\n"
        f"  - repo: {PROJECT_ROOT}\n"
        f"    rev: {revision}\n"
        "    hooks:\n"
        "      - id: pytest-mirror-validate\n"
        "      - id: pytest-mirror-generate\n"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "Add demo package")
    return repo


def test_pre_commit_hooks_end_to_end(consumer_repo: Path) -> None:
    """Run the full install, fail, generate, and pass loop."""
    repo = consumer_repo
    stub = Path(TESTS_DIR) / "test_calculator.py"

    # 1. Hook installed from this repository's revision, configured by
    # the consumer, reports the missing test file and fails the commit
    # when blocking is enabled.
    missing = _run(
        ["pre-commit", "run", "pytest-mirror-validate", "--all-files"],
        cwd=repo,
    )
    assert missing.returncode == 1, missing.stdout + missing.stderr
    assert str(stub) in missing.stdout

    # 2. The generate hook creates the missing stub and exits non-zero,
    # the ruff --fix behavior, so the stub lands as a reviewable change.
    generated = _run(
        ["pre-commit", "run", "pytest-mirror-generate", "--all-files"],
        cwd=repo,
    )
    assert generated.returncode != 0, generated.stdout + generated.stderr
    assert (repo / stub).is_file()
    assert "def test" in (repo / stub).read_text()

    # 3. A rerun now validates cleanly, the generate-and-retry loop
    # terminates. --verbose surfaces the hook's own output, which
    # pre-commit otherwise hides on success.
    clean = _run(
        ["pre-commit", "run", "pytest-mirror-validate", "--all-files", "--verbose"],
        cwd=repo,
    )
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert "All tests are in place" in clean.stdout
