"""Unit tests for pytest_mirror.cli CLI logic."""

import sys

import pytest

from pytest_mirror import cli
from pytest_mirror.cli import generate_missing_tests, validate_missing_tests


def test_generate_missing_tests_creates_test_and_init(tmp_path):
    """Test that generate_missing_tests creates test stubs and __init__.py files."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    foo = pkg / "foo.py"
    foo.parent.mkdir(parents=True, exist_ok=True)
    foo.write_text("# dummy\n")
    created = generate_missing_tests(pkg, tests)
    assert created is True
    test_file = tests / "test_foo.py"
    assert test_file.exists()
    assert (tests / "__init__.py").exists()
    # The test file should contain assert False
    content = test_file.read_text()
    assert "assert False" in content


def test_generate_missing_tests_nested(tmp_path):
    """Test that nested test directories and __init__.py are created."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    sub = pkg / "sub"
    foo = sub / "foo.py"
    foo.parent.mkdir(parents=True, exist_ok=True)
    foo.write_text("# dummy\n")
    generate_missing_tests(pkg, tests)
    test_file = tests / "sub" / "test_foo.py"
    assert test_file.exists()
    assert (tests / "sub" / "__init__.py").exists()


def test_validate_missing_tests_reports_missing(capsys, tmp_path):
    """Test that validate_missing_tests prints missing test files."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    foo = pkg / "foo.py"
    foo.parent.mkdir(parents=True, exist_ok=True)
    foo.write_text("# dummy\n")
    validate_missing_tests(pkg, tests)
    out = capsys.readouterr().out
    assert "Missing tests detected" in out
    assert "test_foo.py" in out


def test_generate_missing_tests_no_modules(tmp_path, capsys):
    """Test generate_missing_tests when there are no modules to mirror."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    pkg.mkdir()
    created = generate_missing_tests(pkg, tests)
    assert created is False
    out = capsys.readouterr().out
    assert "All tests are in place" in out


def test_generate_missing_tests_existing_tests(tmp_path, capsys):
    """Test generate_missing_tests does not overwrite existing test files."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    foo = pkg / "foo.py"
    foo.parent.mkdir(parents=True, exist_ok=True)
    foo.write_text("# dummy\n")
    test_file = tests / "test_foo.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# existing test\n")
    generate_missing_tests(pkg, tests)
    content = test_file.read_text()
    assert "existing test" in content


def test_validate_missing_tests_no_missing(tmp_path, capsys):
    """Test validate_missing_tests when all tests are present."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    foo = pkg / "foo.py"
    foo.parent.mkdir(parents=True, exist_ok=True)
    foo.write_text("# dummy\n")
    test_file = tests / "test_foo.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# test\n")
    validate_missing_tests(pkg, tests)
    out = capsys.readouterr().out
    assert "All tests are in place" in out


def test_cli_main_generate_and_validate(monkeypatch, tmp_path, capsys):
    """Test cli.main() for both generate and validate commands."""
    import sys

    from pytest_mirror import cli

    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")

    # Test generate — exits 1 when stubs are created (like ruff --fix)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest-mirror",
            "generate",
            "--package-dir",
            str(pkg),
            "--tests-dir",
            str(tests),
        ],
    )
    with pytest.raises(SystemExit) as exc_info:
        cli.main()
    assert exc_info.value.code == 1
    out = capsys.readouterr().out
    assert "Created" in out or "All tests are in place" in out

    # Remove test file to test validate
    test_file = tests / "test_foo.py"
    if test_file.exists():
        test_file.unlink()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest-mirror",
            "validate",
            "--package-dir",
            str(pkg),
            "--tests-dir",
            str(tests),
        ],
    )
    cli.main(cwd=tmp_path)
    out = capsys.readouterr().out
    assert "Missing tests detected" in out


def test_cli_main_help(monkeypatch, capsys):
    """Test cli.main() with --help prints usage."""
    monkeypatch.setattr(sys, "argv", ["pytest-mirror", "--help"])
    try:
        cli.main()
    except SystemExit as e:
        assert e.code == 0
    out = capsys.readouterr().out
    assert "usage" in out.lower()


def test_cli_main_no_command(monkeypatch):
    """Test cli.main() with no command prints usage and exits."""
    import sys

    from pytest_mirror import cli

    monkeypatch.setattr(sys, "argv", ["pytest-mirror"])
    try:
        cli.main()
    except SystemExit as e:
        assert e.code != 0


def test_cli_main_invalid_command(monkeypatch, capsys):
    """Test cli.main() with an invalid command prints error and exits (with capsys)."""
    import sys

    from pytest_mirror import cli

    monkeypatch.setattr(sys, "argv", ["pytest-mirror", "notarealcommand"])
    try:
        cli.main()
    except SystemExit as e:
        assert e.code != 0
    err = capsys.readouterr().err
    assert "usage" in err.lower() or "error" in err.lower()


def test_cli_main_missing_required_args(monkeypatch, capsys):
    """Test cli.main() with missing required args prints usage and exits."""
    import sys

    from pytest_mirror import cli

    # Only the program name, no command
    monkeypatch.setattr(sys, "argv", ["pytest-mirror"])
    try:
        cli.main()
    except SystemExit as e:
        assert e.code != 0
    out_err = capsys.readouterr()
    combined = (out_err.out + out_err.err).lower()
    assert "usage" in combined or "error" in combined


def write_pyproject(tmp_path, config: dict):
    """Helper to write a minimal pyproject.toml with [tool.pytest-mirror] section."""
    pyproject = tmp_path / "pyproject.toml"
    lines = ["[tool.pytest-mirror]"]
    for k, v in config.items():
        if isinstance(v, str):
            # Always use forward slashes for TOML compatibility on Windows
            v_fixed = v.replace("\\", "/")
            lines.append(f'{k} = "{v_fixed}"')
        elif isinstance(v, bool):
            lines.append(f"{k} = {str(v).lower()}")
        else:
            lines.append(f"{k} = {v}")
    pyproject.write_text("\n".join(lines) + "\n")
    return pyproject


def test_cli_main_default_command_from_pyproject(monkeypatch, tmp_path, capsys):
    """Test CLI uses default_command from pyproject.toml if no command is given."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    write_pyproject(
        tmp_path,
        {
            "default_command": "generate",
            "package_dir": str(pkg),
            "tests_dir": str(tests),
        },
    )
    monkeypatch.chdir(tmp_path)
    import sys

    monkeypatch.setattr(sys, "argv", ["pytest-mirror"])
    # Import cli after chdir and argv monkeypatch so config is loaded from correct dir
    import importlib

    import pytest_mirror.cli as cli_mod

    importlib.reload(cli_mod)
    with pytest.raises(SystemExit) as exc_info:
        cli_mod.main(cwd=tmp_path)
    assert exc_info.value.code == 1
    out = capsys.readouterr().out
    assert "Created" in out or "All tests are in place" in out


def test_cli_main_package_and_tests_dir_from_pyproject(monkeypatch, tmp_path, capsys):
    """Test CLI uses package_dir and tests_dir from pyproject.toml."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    write_pyproject(
        tmp_path,
        {
            "default_command": "generate",
            "package_dir": str(pkg),
            "tests_dir": str(tests),
        },
    )
    monkeypatch.chdir(tmp_path)
    import sys

    monkeypatch.setattr(sys, "argv", ["pytest-mirror"])
    import importlib

    import pytest_mirror.cli as cli_mod

    importlib.reload(cli_mod)
    with pytest.raises(SystemExit) as exc_info:
        cli_mod.main(cwd=tmp_path)
    assert exc_info.value.code == 1
    out = capsys.readouterr().out
    assert "Created" in out or "All tests are in place" in out


def test_validate_exit_non_zero_on_missing_exits_1(tmp_path):
    """Test that --exit-non-zero-on-missing causes exit(1) when tests are missing."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    with pytest.raises(SystemExit) as exc_info:
        validate_missing_tests(pkg, tests, exit_non_zero_on_missing=True)
    assert exc_info.value.code == 1


def test_validate_exit_non_zero_on_missing_no_exit_when_all_present(tmp_path):
    """Test that --exit-non-zero-on-missing does not exit when all tests exist."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    (tests / "test_foo.py").parent.mkdir(parents=True, exist_ok=True)
    (tests / "test_foo.py").write_text("# test\n")
    # Should not raise
    validate_missing_tests(pkg, tests, exit_non_zero_on_missing=True)


def test_validate_default_does_not_exit_on_missing(tmp_path):
    """Test that validate without flag does not exit even when tests are missing."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    # Should not raise
    validate_missing_tests(pkg, tests)


def test_cli_generate_exits_nonzero_when_stubs_created(monkeypatch, tmp_path):
    """Test that `generate` exits with code 1 when stubs are created (like ruff --fix)."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest-mirror",
            "generate",
            "--package-dir",
            str(pkg),
            "--tests-dir",
            str(tests),
        ],
    )
    with pytest.raises(SystemExit) as exc_info:
        cli.main()
    assert exc_info.value.code == 1
    assert (tests / "test_foo.py").exists()


def test_cli_generate_exits_zero_when_nothing_to_create(monkeypatch, tmp_path):
    """Test that `generate` exits 0 when all tests already exist."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    (tests / "test_foo.py").parent.mkdir(parents=True, exist_ok=True)
    (tests / "test_foo.py").write_text("# test\n")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest-mirror",
            "generate",
            "--package-dir",
            str(pkg),
            "--tests-dir",
            str(tests),
        ],
    )
    # Should not raise
    cli.main()


def test_cli_validate_exit_non_zero_on_missing_flag(monkeypatch, tmp_path):
    """Test --exit-non-zero-on-missing flag via the CLI entrypoint."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest-mirror",
            "validate",
            "--exit-non-zero-on-missing",
            "--package-dir",
            str(pkg),
            "--tests-dir",
            str(tests),
        ],
    )
    with pytest.raises(SystemExit) as exc_info:
        cli.main()
    assert exc_info.value.code == 1


def test_validate_exit_non_zero_on_missing_from_pyproject(monkeypatch, tmp_path):
    """Test that exit-non-zero-on-missing in pyproject.toml causes exit(1) without CLI flag."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    write_pyproject(tmp_path, {"exit_non_zero_on_missing": True})
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pytest-mirror",
            "validate",
            "--package-dir",
            str(pkg),
            "--tests-dir",
            str(tests),
        ],
    )
    with pytest.raises(SystemExit) as exc_info:
        cli.main(cwd=tmp_path)
    assert exc_info.value.code == 1


class TestConfigurationEdgeCases:
    """Test configuration and CLI edge cases."""

    def test_cli_config_loading_errors(self, tmp_path, monkeypatch):
        """Test CLI config loading with various error conditions."""
        from pytest_mirror.cli import _get_pyproject_config

        # Test with corrupted TOML file
        bad_toml = tmp_path / "pyproject.toml"
        bad_toml.write_text("[tool.pytest-mirror\n# invalid toml")

        config = _get_pyproject_config(cwd=tmp_path)
        assert config == {}  # Should return empty dict on error

        # Test with valid TOML but no pytest-mirror section
        good_toml = tmp_path / "pyproject.toml"
        good_toml.write_text("[tool.other]\nkey = 'value'\n")

        config = _get_pyproject_config(cwd=tmp_path)
        assert config == {}

    def test_detect_default_package_dir_fallbacks(self, tmp_path, monkeypatch):
        """Test package directory detection fallback logic."""
        from pytest_mirror.cli import detect_default_package_dir

        monkeypatch.chdir(tmp_path)

        # Test when no src directory exists
        result = detect_default_package_dir()
        assert result == tmp_path  # Should fallback to cwd

        # Test when src exists but is empty
        (tmp_path / "src").mkdir()
        result = detect_default_package_dir()
        assert result == tmp_path  # Should still fallback to cwd

        # Test when src has subdirectories
        (tmp_path / "src" / "mypackage").mkdir()
        result = detect_default_package_dir()
        assert result == tmp_path / "src" / "mypackage"


def test_legacy_hyphenated_pyproject_keys(monkeypatch, tmp_path, capsys):
    """Test CLI still reads legacy hyphenated pyproject.toml keys."""
    pkg = tmp_path / "pkg"
    tests = tmp_path / "tests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    write_pyproject(
        tmp_path,
        {
            "default-command": "validate",
            "package-dir": str(pkg),
            "tests-dir": str(tests),
        },
    )
    monkeypatch.chdir(tmp_path)
    import sys

    monkeypatch.setattr(sys, "argv", ["pytest-mirror"])
    import importlib

    import pytest_mirror.cli as cli_mod

    importlib.reload(cli_mod)
    cli_mod.main(cwd=tmp_path)
    out = capsys.readouterr().out
    # validate ran with the configured directories instead of falling
    # back to auto-detection
    assert "Missing tests" in out


def test_underscore_pyproject_keys_win_over_legacy(monkeypatch, tmp_path, capsys):
    """Test underscore keys take precedence when both spellings are present.

    The underscore values deliberately differ from the auto-detection
    fallbacks so the test cannot pass when the config is ignored.
    """
    pkg = tmp_path / "aaa_pkg"
    tests = tmp_path / "mytests"
    (pkg / "foo.py").parent.mkdir(parents=True, exist_ok=True)
    (pkg / "foo.py").write_text("# dummy\n")
    other = tmp_path / "other"
    write_pyproject(
        tmp_path,
        {
            "package-dir": str(other),
            "package_dir": str(pkg),
            "tests-dir": str(other),
            "tests_dir": str(tests),
        },
    )
    monkeypatch.chdir(tmp_path)
    import sys

    monkeypatch.setattr(sys, "argv", ["pytest-mirror", "validate"])
    import importlib

    import pytest_mirror.cli as cli_mod

    importlib.reload(cli_mod)
    cli_mod.main(cwd=tmp_path)
    out = capsys.readouterr().out
    assert "Using package_dir" in out
    # the missing path must come from the underscore spelling (mytests)
    # rather than the hyphenated one (other)
    assert str(tests / "test_foo.py") in out
    assert str(other) not in out


class TestNormalizeConfigKeys:
    """Direct unit tests of the legacy key normalization."""

    def test_legacy_only_keys_are_mapped(self):
        """Hyphenated keys map to their underscore spellings."""
        from pytest_mirror.cli import _normalize_config_keys

        result = _normalize_config_keys(
            {
                "default-command": "validate",
                "package-dir": "pkg",
                "tests-dir": "tests",
                "exit-non-zero-on-missing": True,
            }
        )
        assert result == {
            "default_command": "validate",
            "package_dir": "pkg",
            "tests_dir": "tests",
            "exit_non_zero_on_missing": True,
        }

    def test_underscore_wins_when_both_spellings_present(self):
        """The underscore key's value is kept when both are present."""
        from pytest_mirror.cli import _normalize_config_keys

        result = _normalize_config_keys(
            {"package-dir": "legacy", "package_dir": "modern"}
        )
        assert result == {"package_dir": "modern"}

    def test_underscore_wins_regardless_of_order(self):
        """Precedence holds whichever spelling comes first in the file."""
        from pytest_mirror.cli import _normalize_config_keys

        result = _normalize_config_keys({"tests_dir": "modern", "tests-dir": "legacy"})
        assert result == {"tests_dir": "modern"}

    def test_unknown_keys_pass_through(self):
        """Keys outside the known set are kept unchanged."""
        from pytest_mirror.cli import _normalize_config_keys

        result = _normalize_config_keys({"custom": 1})
        assert result == {"custom": 1}

    def test_empty_config(self):
        """An empty [tool.pytest-mirror] table stays empty."""
        from pytest_mirror.cli import _normalize_config_keys

        assert _normalize_config_keys({}) == {}

    def test_non_table_tool_section_returns_empty(self, tmp_path):
        """A non-table tool.pytest-mirror value falls back gracefully."""
        (tmp_path / "pyproject.toml").write_text(
            '[tool]\npytest-mirror = "not a table"\n'
        )
        from pytest_mirror.cli import _get_pyproject_config

        assert _get_pyproject_config(cwd=tmp_path) == {}
