"""Tests for validation script failure-output formatting."""

import importlib.util
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_MINIMAL_COVERAGE_XML = """\
<?xml version="1.0" ?>
<coverage version="7.6.1" timestamp="1" lines-valid="100" lines-covered="87"
 line-rate="0.87" branches-covered="0" branches-valid="0" branch-rate="0"
 complexity="0">
  <sources><source>src</source></sources>
  <packages/>
</coverage>
"""


def _load_validate_code_module():
    """Load scripts/validate_code.py as a testable module."""
    module_path = Path(__file__).resolve().parents[3] / "scripts" / "validate_code.py"
    spec = importlib.util.spec_from_file_location(
        "validate_code_under_test", module_path
    )
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


validate_code = _load_validate_code_module()


def test_format_failure_output_prioritizes_pytest_failure_sections():
    """Pytest failures should show summaries and traceback, not just passing noise."""
    noisy_stdout = "\n".join(
        [f"test_{index:03d} PASSED" for index in range(120)]
        + [
            "============================= FAILURES =============================",
            "__________________________ test_example ___________________________",
            "    def test_example():",
            ">       assert 1 == 2",
            "E       AssertionError: assert 1 == 2",
            (
                "======================= short test summary info "
                "======================="
            ),
            (
                "FAILED tests/backend/unit/test_example.py::test_example - "
                "AssertionError: assert 1 == 2"
            ),
        ]
    )

    formatted = validate_code.format_failure_output(noisy_stdout, "")

    assert "Pytest short summary:" in formatted
    assert "FAILED tests/backend/unit/test_example.py::test_example" in formatted
    assert "Failure details:" in formatted
    assert "AssertionError: assert 1 == 2" in formatted
    assert "test_000 PASSED" not in formatted


def test_format_failure_output_includes_coverage_details():
    """Coverage threshold failures should remain visible in the formatted output."""
    stdout = "\n".join(
        [
            (
                "============================= test session starts "
                "============================="
            ),
            "tests/backend/unit/test_something.py::test_ok PASSED [100%]",
            (
                "________________________ coverage: platform win32 "
                "_________________________"
            ),
            "TOTAL                                              6096   4145  32.00%",
            (
                "FAIL Required test coverage of 85% not reached. "
                "Total coverage: 32.00%"
            ),
        ]
    )

    formatted = validate_code.format_failure_output(stdout, "")

    assert "Coverage details:" in formatted
    assert "FAIL Required test coverage of 85% not reached." in formatted
    assert (
        "TOTAL                                              6096   4145  32.00%"
        in formatted
    )


def test_format_failure_output_falls_back_to_compact_generic_view():
    """Non-pytest failures should still show a readable head/tail summary."""
    stdout = "\n".join([f"line {index}" for index in range(220)])

    formatted = validate_code.format_failure_output(stdout, "")

    assert "First lines:" in formatted
    assert "Last lines:" in formatted
    assert "... [160 lines omitted for brevity] ..." in formatted
    assert "line 0" in formatted
    assert "line 219" in formatted


def test_run_command_merges_explicit_env_overrides(monkeypatch):
    """run_command should apply explicit env overrides on top of ironclad defaults."""

    captured = {}

    class _Result:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def _fake_run(*_args, **kwargs):
        captured["env"] = kwargs["env"]
        return _Result()

    monkeypatch.setattr(validate_code.subprocess, "run", _fake_run)

    success, _ = validate_code.run_command(
        ["python", "-V"],
        "python version",
        check=False,
        env={"E2E_TEST": "true", "CUSTOM_FLAG": "enabled"},
    )

    assert success is True
    assert captured["env"]["E2E_TEST"] == "true"
    assert captured["env"]["CUSTOM_FLAG"] == "enabled"


def test_run_command_preserves_windows_root_env_vars(monkeypatch):
    """run_command should propagate SYSTEMDRIVE/PROGRAMDATA into subprocess env."""

    captured = {}

    class _Result:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def _fake_run(*_args, **kwargs):
        captured["env"] = kwargs["env"]
        return _Result()

    monkeypatch.setattr(validate_code.subprocess, "run", _fake_run)
    monkeypatch.setenv("SYSTEMDRIVE", "C:")
    monkeypatch.setenv("PROGRAMDATA", r"C:\ProgramData")
    monkeypatch.setenv("HOMEDRIVE", "C:")
    monkeypatch.setenv("HOMEPATH", r"\Users\tester")

    success, _ = validate_code.run_command(
        ["python", "-V"],
        "python version",
        check=False,
    )

    assert success is True
    assert captured["env"]["SYSTEMDRIVE"] == os.environ["SYSTEMDRIVE"]
    assert captured["env"]["PROGRAMDATA"] == os.environ["PROGRAMDATA"]
    assert captured["env"]["HOMEDRIVE"] == os.environ["HOMEDRIVE"]
    assert captured["env"]["HOMEPATH"] == os.environ["HOMEPATH"]


def test_python_module_fallback_command_maps_known_tools():
    """Known tool names should map to python -m fallback commands."""
    cmd = validate_code._python_module_fallback_command(["ruff", "check", "src"])
    assert cmd is not None
    assert cmd[:3] == [validate_code.sys.executable, "-m", "ruff"]
    assert cmd[3:] == ["check", "src"]

    diff_cmd = validate_code._python_module_fallback_command(
        ["diff-cover", "coverage.xml"]
    )
    assert diff_cmd is not None
    assert diff_cmd[:3] == [
        validate_code.sys.executable,
        "-m",
        "diff_cover.diff_cover_tool",
    ]


def test_python_module_fallback_command_ignores_unknown_or_explicit_paths():
    """Unknown tools and explicit paths should not be rewritten."""
    assert validate_code._python_module_fallback_command(["unknown-tool"]) is None
    assert (
        validate_code._python_module_fallback_command(
            [
                "C:/tools/ruff.exe",
                "check",
                "src",
            ]
        )
        is None
    )


def test_run_command_retries_known_tool_with_python_module(monkeypatch):
    """run_command should retry known tools with python -m when PATH lookup fails."""
    calls = []

    def _fake_run(cmd, **_kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            raise FileNotFoundError("ruff not found")
        return MagicMock(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(validate_code.subprocess, "run", _fake_run)

    success, output = validate_code.run_command(
        ["ruff", "check", "src"],
        "Ruff linting",
        check=False,
    )

    assert success is True
    assert output == "ok"
    assert len(calls) == 2
    assert calls[1][:3] == [validate_code.sys.executable, "-m", "ruff"]


class TestValidateCodeRobust:
    """Robust tests for validate_code.py logic and environment management."""

    def test_dedupe_output_blocks_handles_none_and_whitespace(self):
        """Verify _dedupe_output_blocks is resilient to various inputs."""
        inputs = ["block1", None, "  ", "block1", "block2\n", "block2"]
        # normalized "block2\n" is "block2", so it's a duplicate
        expected = ["block1", "block2"]
        assert validate_code._dedupe_output_blocks(*inputs) == expected

    def test_extract_coverage_block_variations(self):
        """Test coverage extraction with different output patterns."""
        lines = [
            "some output",
            "TOTAL                                              100     10  90%",
            "coverage: platform win32",
            "more lines",
            "Required test coverage of 85% reached.",
        ]
        extracted = validate_code._extract_coverage_block(lines)
        assert "TOTAL" in extracted
        assert "90%" in extracted

        # Empty case
        assert validate_code._extract_coverage_block(["no coverage info"]) == ""

    def test_run_command_environment_sanitization(self, monkeypatch):
        """Verify that ironclad environment sanitizes sensitive variables."""
        captured_env = {}

        def mock_run(cmd, **kwargs):
            captured_env.update(kwargs.get("env", {}))
            return MagicMock(returncode=0, stdout="success", stderr="")

        monkeypatch.setattr(validate_code.subprocess, "run", mock_run)

        # Set a "poison" variable in current environment
        monkeypatch.setenv("PORTABLE_DISTRIBUTION", "true")

        validate_code.run_command(["ls"], "test")

        # Ironclad should have forced it to false
        assert captured_env["PORTABLE_DISTRIBUTION"] == "false"
        assert captured_env["CI"] == "true"
        assert captured_env["TESTING"] == "1"

    def test_format_failure_output_max_lines_limit(self):
        """Test truncation logic for very long generic failure output."""
        long_output = "\n".join([f"line {i}" for i in range(500)])
        formatted = validate_code.format_failure_output(long_output, "")

        assert "First lines:" in formatted
        assert "Last lines:" in formatted
        assert "line 0" in formatted
        assert "line 499" in formatted
        assert "lines omitted for brevity" in formatted

    def test_pytest_section_parsing_complex(self):
        """Test parsing of multiple pytest sections."""
        output = [
            "============================= FAILURES =============================",
            "fail1",
            "============================= ERRORS ===============================",
            "error1",
            "====================== short test summary info ======================",
            "summary1",
        ]
        ranges = validate_code._find_pytest_section_ranges(output)
        assert "failures" in ranges
        assert "errors" in ranges
        assert "short test summary info" in ranges

        assert ranges["failures"] == (0, 2)
        assert ranges["errors"] == (2, 4)
        assert ranges["short test summary info"] == (4, 6)

    def test_run_command_shell_selection(self, monkeypatch):
        """Verify npm/npx commands are prefixed with 'cmd /c' on Windows."""
        captured = []

        def mock_run(cmd, **kwargs):
            captured.append(cmd)
            return MagicMock(returncode=0, stdout="ok", stderr="")

        monkeypatch.setattr(validate_code.subprocess, "run", mock_run)

        # Mocking Windows — npm should be prefixed with cmd /c
        monkeypatch.setattr(validate_code.sys, "platform", "win32")
        validate_code.run_command(["npm", "test"], "npm test")
        assert captured[-1][:2] == ["cmd", "/c"]

        validate_code.run_command(["python", "run.py"], "python")
        assert captured[-1][0] == "python"
        assert "cmd" not in captured[-1]

        # Mocking Linux — npm should NOT be prefixed
        monkeypatch.setattr(validate_code.sys, "platform", "linux")
        validate_code.run_command(["npm", "test"], "npm test")
        assert captured[-1][0] == "npm"
        assert "cmd" not in captured[-1]


class TestValidatePythonBackendPaths:
    """Tests covering all branch paths in validate_python_backend.

    Exercises every combination of quick/full mode, files/no-files, and scope detection
    so that diff-cover sees 95%+ coverage for new lines.
    """

    @pytest.fixture(autouse=True)
    def _setup(self, monkeypatch):
        """Mock run_command to always succeed and fake coverage.xml."""
        monkeypatch.setattr(
            validate_code,
            "run_command",
            lambda cmd, desc, **kwargs: (True, ""),
        )
        _orig_exists = os.path.exists
        monkeypatch.setattr(
            os.path,
            "exists",
            lambda p: True if p == "coverage.xml" else _orig_exists(p),
        )

    def test_full_mode_no_files(self):
        """Full mode: default targets, full suite, coverage threshold, diff-cover."""
        result = validate_code.validate_python_backend(quick=False, files=None)
        assert result is True

    def test_quick_with_test_files(self):
        """Quick mode with test files runs targeted tests and scoped diff-cover."""
        result = validate_code.validate_python_backend(
            quick=True,
            files=["tests/backend/unit/test_foo.py", "src/app.py"],
        )
        assert result is True

    def test_quick_source_only_full_suite(self, monkeypatch):
        """Quick + source files + full_suite scope triggers global test run."""
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": True,
                "backend": [],
                "frontend": [],
                "reason": None,
            },
        )
        result = validate_code.validate_python_backend(
            quick=True,
            files=["src/app.py"],
        )
        assert result is True

    def test_quick_source_only_backend_scope(self, monkeypatch):
        """Quick + source files + backend scope targets specific test dirs."""
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": ["tests/backend"],
                "frontend": [],
                "reason": None,
            },
        )
        result = validate_code.validate_python_backend(
            quick=True,
            files=["src/app.py"],
        )
        assert result is True

    def test_quick_no_files_full_suite(self, monkeypatch):
        """Quick without files + full_suite runs all tests."""
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": True,
                "backend": [],
                "frontend": [],
                "reason": None,
            },
        )
        result = validate_code.validate_python_backend(quick=True, files=None)
        assert result is True

    def test_quick_no_files_backend_scope(self, monkeypatch):
        """Quick without files + backend scope targets specific dirs."""
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": ["tests/backend"],
                "frontend": [],
                "reason": None,
            },
        )
        result = validate_code.validate_python_backend(quick=True, files=None)
        assert result is True

    def test_quick_only_test_files_skips_diff_cover(self):
        """Quick with only test files has no source → skips diff-cover."""
        result = validate_code.validate_python_backend(
            quick=True,
            files=["tests/backend/unit/test_foo.py"],
        )
        assert result is True

    def test_quick_no_relevant_scopes_skips_tests(self, monkeypatch):
        """Quick + source files + empty scopes skips test execution."""
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": [],
                "frontend": [],
                "reason": None,
            },
        )
        result = validate_code.validate_python_backend(
            quick=True,
            files=["src/app.py"],
        )
        assert result is True

    def test_quick_no_files_no_scopes(self, monkeypatch):
        """Quick without files + no scopes → skip tests entirely."""
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": [],
                "frontend": [],
                "reason": None,
                "changed_files": [],
            },
        )
        result = validate_code.validate_python_backend(quick=True, files=None)
        assert result is True

    def test_detect_changed_scopes_no_changes(self, monkeypatch):
        """Test that detect_changed_scopes correctly defaults when no changes."""
        monkeypatch.setattr(validate_code, "_get_changed_files", lambda: [])
        result = validate_code.detect_changed_scopes()
        assert result == {
            "full_suite": True,
            "backend": [],
            "frontend": [],
            "reason": None,
            "changed_files": [],
        }

    def test_detect_changed_scopes_expands_directory_input(self):
        """Directory arguments should expand into files.

        Phase 4: in-repo collab is decoupled from app validation — changes to
        legacy collab paths no longer map to any backend test scope
        (backend should be empty).
        """
        result = validate_code.detect_changed_scopes(files=[".collab"])
        assert result["full_suite"] is False
        assert result["backend"] == []
        # Strict Phase 4: in-repo collab directory is removed, so the raw input path
        # is preserved instead of expanding into nested file entries.
        assert result["changed_files"] == [".collab"]

    def test_expand_input_paths_preserves_empty_directory(self, tmp_path, monkeypatch):
        """Empty existing dirs must keep the raw path (diff-cover line 571)."""
        empty_dir = tmp_path / "empty_runtime"
        empty_dir.mkdir()
        monkeypatch.chdir(tmp_path)
        assert validate_code._expand_input_paths(["empty_runtime"]) == ["empty_runtime"]

    def test_expand_input_paths_ignores_runtime_files_under_collab(
        self, tmp_path, monkeypatch
    ):
        """Runtime-only files under .collab/ must not expand into changed_files
        entries."""
        collab = tmp_path / ".collab" / "logs"
        collab.mkdir(parents=True)
        (collab / "collab.log").write_text("x", encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        assert validate_code._expand_input_paths([".collab"]) == [".collab"]


def test_validate_python_backend_expands_directory_targets(tmp_path, monkeypatch):
    """Passing a directory should still run backend checks for nested Python files."""
    pkg = tmp_path / "pkg"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "mod.py").write_text("x = 1\n", encoding="utf-8")

    commands: list[list[str]] = []

    def _fake_run_command(cmd, desc, **kwargs):
        commands.append(cmd)
        return True, ""

    monkeypatch.setattr(validate_code, "run_command", _fake_run_command)
    _orig_exists = os.path.exists
    monkeypatch.setattr(
        validate_code.os.path,
        "exists",
        lambda p: True if p == "coverage.xml" else _orig_exists(p),
    )

    result = validate_code.validate_python_backend(quick=False, files=[str(pkg)])
    assert result is True
    assert any(cmd and cmd[0] == "isort" for cmd in commands)


class TestValidatePythonBackendEdgeCases:
    """Edge-case tests that need different fixture setup."""

    def test_full_mode_no_coverage_xml(self, monkeypatch):
        """Full mode without coverage.xml skips diff-cover gracefully."""
        monkeypatch.setattr(
            validate_code,
            "run_command",
            lambda cmd, desc, **kwargs: (True, ""),
        )
        # coverage.xml does NOT exist → diff-cover is skipped
        _orig_exists = os.path.exists
        monkeypatch.setattr(
            os.path,
            "exists",
            lambda p: False if p == "coverage.xml" else _orig_exists(p),
        )
        result = validate_code.validate_python_backend(quick=False, files=None)
        assert result is True


class TestValidateOthersPrettierNotInstalled:
    """Test validate_others when Prettier is not installed."""

    def test_prettier_not_installed_skips_gracefully(self, monkeypatch):
        """validate_others skips linting when npm list prettier returns non-zero."""
        monkeypatch.setattr(
            validate_code.subprocess,
            "run",
            lambda *a, **kw: MagicMock(returncode=1),
        )
        result = validate_code.validate_others(files=["docs/readme.md"])
        assert result is True


class TestValidateOthersPrettierInstalled:
    """Test validate_others when Prettier IS installed (line 1023+)."""

    def test_prettier_installed_runs_check(self, monkeypatch):
        """validate_others runs prettier check when npm list returns 0."""
        call_log = []

        def mock_subprocess_run(*args, **kwargs):
            call_log.append(args)
            return MagicMock(returncode=0, stdout="ok", stderr="")

        monkeypatch.setattr(validate_code.subprocess, "run", mock_subprocess_run)
        monkeypatch.setattr(
            validate_code,
            "run_command",
            lambda cmd, desc, **kw: (True, ""),
        )
        result = validate_code.validate_others(files=["docs/readme.md"])
        assert result is True

    def test_prettier_check_exception_skips(self, monkeypatch):
        """validate_others skips when subprocess raises an exception."""

        def boom(*a, **kw):
            raise OSError("npm not found")

        monkeypatch.setattr(validate_code.subprocess, "run", boom)
        result = validate_code.validate_others(files=["docs/readme.md"])
        assert result is True


class TestValidateOthersDocDates:
    """Test the documentation last-updated date check inside validate_others."""

    def test_stale_doc_date_fails_validation(self, monkeypatch):
        """A stale/missing persistent-doc marker fails Others validation."""
        # Skip prettier (npm list returns non-zero) so we reach the date check.
        monkeypatch.setattr(
            validate_code.subprocess,
            "run",
            lambda *a, **kw: MagicMock(returncode=1),
        )
        monkeypatch.setattr(
            validate_code.doc_dates,
            "check",
            lambda root, files=None: [
                ("README.md", "marker date 2020-01-01 is not today")
            ],
        )
        result = validate_code.validate_others(files=["README.md"])
        assert result is False

    def test_current_doc_dates_pass_validation(self, monkeypatch):
        """Current persistent-doc markers pass Others validation."""
        monkeypatch.setattr(
            validate_code.subprocess,
            "run",
            lambda *a, **kw: MagicMock(returncode=1),
        )
        monkeypatch.setattr(
            validate_code.doc_dates, "check", lambda root, files=None: []
        )
        result = validate_code.validate_others(files=["README.md"])
        assert result is True


class TestDiffCoverNotInstalled:
    """Test diff-cover not installed path (lines 964-971)."""

    def test_diff_cover_not_installed_soft_passes(self, monkeypatch):
        """When diff-cover --version fails, should soft-pass."""
        _orig_exists = os.path.exists
        monkeypatch.setattr(
            os.path,
            "exists",
            lambda p: True if p == "coverage.xml" else _orig_exists(p),
        )

        call_count = [0]

        def mock_run(cmd, desc, **kwargs):
            call_count[0] += 1
            # Make diff-cover --version fail
            if "diff-cover" in cmd and "--version" in cmd:
                return (False, "not found")
            return (True, "")

        monkeypatch.setattr(validate_code, "run_command", mock_run)
        result = validate_code.validate_python_backend(quick=False, files=None)
        assert result is True


class TestDiffCoverFailure:
    """Test diff-cover execution failure path (line 961)."""

    def test_diff_cover_fails_reports_failure(self, monkeypatch):
        """When diff-cover check fails, the overall result should be False."""
        _orig_exists = os.path.exists
        monkeypatch.setattr(
            os.path,
            "exists",
            lambda p: True if p == "coverage.xml" else _orig_exists(p),
        )

        def mock_run(cmd, desc, **kwargs):
            # diff-cover --version succeeds
            if "diff-cover" in cmd and "--version" in cmd:
                return (True, "diff-cover 1.0")
            # diff-cover check FAILS
            if "diff-cover" in cmd and "coverage.xml" in cmd:
                return (False, "Coverage below 95%")
            return (True, "")

        monkeypatch.setattr(validate_code, "run_command", mock_run)
        result = validate_code.validate_python_backend(quick=False, files=None)
        # Should be False because diff-cover failed
        assert result is False


class TestDiffCoverStrictQuickMode:
    """Test diff-cover is strictly enforced in quick mode (scoped via --include)."""

    def test_quick_mode_diff_cover_failure_blocks_commit(self, monkeypatch):
        """When diff-cover fails in quick mode, overall result is False."""
        _orig_exists = os.path.exists
        monkeypatch.setattr(
            os.path,
            "exists",
            lambda p: True if p == "coverage.xml" else _orig_exists(p),
        )

        def mock_run(cmd, desc, **kwargs):
            if "diff-cover" in cmd and "--version" in cmd:
                return (True, "diff-cover 1.0")
            if "diff-cover" in cmd and "coverage.xml" in cmd:
                return (False, "Coverage below 95%")
            return (True, "")

        monkeypatch.setattr(validate_code, "run_command", mock_run)
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": True,
                "backend": [],
                "frontend": [],
                "reason": None,
            },
        )
        result = validate_code.validate_python_backend(quick=True, files=None)
        # Should be False — diff-cover is strictly enforced even in quick mode
        assert result is False


class TestDetectChangedScopesReason:
    """Test that detect_changed_scopes returns reason strings."""

    def test_reason_for_global_config(self, monkeypatch):
        """Global config change returns a reason string."""
        monkeypatch.setattr(
            validate_code, "_get_changed_files", lambda: ["conftest.py"]
        )
        scopes = validate_code.detect_changed_scopes()
        assert scopes["full_suite"] is True
        assert scopes["reason"] is not None
        assert "conftest.py" in scopes["reason"]

    def test_reason_for_infrastructure(self, monkeypatch):
        """Infrastructure change returns a reason string."""
        monkeypatch.setattr(
            validate_code, "_get_changed_files", lambda: ["scripts/validate.py"]
        )
        scopes = validate_code.detect_changed_scopes()
        assert scopes["full_suite"] is True
        assert scopes["reason"] is not None
        assert "scripts" in scopes["reason"]

    def test_no_reason_for_normal_changes(self, monkeypatch):
        """Normal changes return reason=None."""
        monkeypatch.setattr(validate_code, "_get_changed_files", lambda: ["src/app.py"])
        scopes = validate_code.detect_changed_scopes()
        assert scopes["reason"] is None


class TestSummaryPrintsErrors:
    """Test the summary loop prints errors for failed checks (line 976+)."""

    def test_failed_check_prints_error(self, monkeypatch, capsys):
        """When a linting step fails, the summary should print FAIL."""
        _orig_exists = os.path.exists
        monkeypatch.setattr(
            os.path,
            "exists",
            lambda p: True if p == "coverage.xml" else _orig_exists(p),
        )

        call_count = [0]

        def mock_run(cmd, desc, **kwargs):
            call_count[0] += 1
            # Make the first check (isort) fail
            if "isort" in cmd:
                return (False, "unsorted imports")
            return (True, "")

        monkeypatch.setattr(validate_code, "run_command", mock_run)
        result = validate_code.validate_python_backend(quick=False, files=None)
        assert result is False
        out = capsys.readouterr().out
        assert "FAIL" in out


class TestValidateJsFrontend:
    """Test validate_javascript_frontend branches."""

    def test_npm_not_available_skips(self, monkeypatch):
        """When npm is not found, frontend validation should pass (skip)."""
        monkeypatch.setattr(shutil, "which", lambda name: None)
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is True

    def test_no_frontend_files_returns_true(self, monkeypatch):
        """When given files with no frontend targets, should return True early."""
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        result = validate_code.validate_javascript_frontend(
            quick=False, files=["src/app.py"]
        )
        assert result is True

    def test_quick_jest_targeted_files(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(
            validate_code, "run_command", lambda *args, **kwargs: (True, "")
        )
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": [],
                "frontend": [],
                "reason": None,
                "changed_files": [],
            },
        )
        result = validate_code.validate_javascript_frontend(
            quick=True, files=["src/index.test.js"]
        )
        assert result is True

    def test_quick_jest_skips_when_no_frontend(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(
            validate_code, "run_command", lambda *args, **kwargs: (True, "")
        )
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": [],
                "frontend": [],
                "reason": None,
                "changed_files": [],
            },
        )
        result = validate_code.validate_javascript_frontend(
            quick=True, files=["src/main.js"]
        )
        assert result is True

    def test_quick_jest_smart_scope(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(
            validate_code, "run_command", lambda *args, **kwargs: (True, "")
        )
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": [],
                "frontend": ["src/main.js"],
                "reason": "test",
                "changed_files": [],
            },
        )
        result = validate_code.validate_javascript_frontend(
            quick=True, files=["src/main.js"]
        )
        assert result is True

    def test_quick_jest_full_suite(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(
            validate_code, "run_command", lambda *args, **kwargs: (True, "")
        )
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": True,
                "backend": [],
                "frontend": [],
                "reason": "test",
                "changed_files": [],
            },
        )
        result = validate_code.validate_javascript_frontend(quick=True, files=None)
        assert result is True

    def test_quick_jest_no_files_no_scopes(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(
            validate_code, "run_command", lambda *args, **kwargs: (True, "")
        )
        monkeypatch.setattr(
            validate_code,
            "detect_changed_scopes",
            lambda *args, **kwargs: {
                "full_suite": False,
                "backend": [],
                "frontend": [],
                "reason": None,
                "changed_files": [],
            },
        )
        result = validate_code.validate_javascript_frontend(quick=True, files=None)
        assert result is True

    def test_javascript_frontend_full_mode_passes(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(
            validate_code, "run_command", lambda *args, **kwargs: (True, "")
        )
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is True

    def test_javascript_frontend_full_mode_fails_e2e(self, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")

        def fake_run(cmd, *args, **kwargs):
            if "playwright" in str(cmd):
                return False, ""
            return True, ""

        monkeypatch.setattr(validate_code, "run_command", fake_run)
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is False

    def test_files_mode_with_eslint_targets(self, monkeypatch):
        """Files= with JS targets exercises the targeted ESLint branch."""
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        monkeypatch.setattr(validate_code, "run_command", lambda *a, **k: (True, ""))
        result = validate_code.validate_javascript_frontend(
            quick=False, files=["src/static/js/base.js"]
        )
        assert result is True

    def test_frontend_diff_cover_skipped_when_no_lcov(self, monkeypatch):
        """No coverage/lcov.info => frontend diff-cover is skipped (soft pass)."""
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        real_exists = os.path.exists
        monkeypatch.setattr(
            validate_code.os.path,
            "exists",
            lambda p: False if "lcov.info" in str(p) else real_exists(p),
        )
        monkeypatch.setattr(validate_code, "run_command", lambda *a, **k: (True, ""))
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is True

    def test_frontend_diff_cover_success(self, monkeypatch):
        """Lcov present + diff-cover available + passing gate => True."""
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        real_exists = os.path.exists
        monkeypatch.setattr(
            validate_code.os.path,
            "exists",
            lambda p: True if "lcov.info" in str(p) else real_exists(p),
        )
        monkeypatch.setattr(validate_code, "run_command", lambda *a, **k: (True, ""))
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is True

    def test_frontend_diff_cover_failure_blocks(self, monkeypatch):
        """Lcov present + diff-cover gate fails => overall validation fails."""
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        real_exists = os.path.exists
        monkeypatch.setattr(
            validate_code.os.path,
            "exists",
            lambda p: True if "lcov.info" in str(p) else real_exists(p),
        )

        def fake_run(cmd, *a, **k):
            # diff-cover --version (availability probe) succeeds
            if "diff-cover" in cmd and "--version" in cmd:
                return True, ""
            # diff-cover coverage gate fails
            if "diff-cover" in cmd and any("lcov.info" in str(c) for c in cmd):
                return False, ""
            return True, ""

        monkeypatch.setattr(validate_code, "run_command", fake_run)
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is False

    def test_frontend_diff_cover_missing_tool_soft_pass(self, monkeypatch):
        """Lcov present but diff-cover not installed => soft pass."""
        monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/npm")
        real_exists = os.path.exists
        monkeypatch.setattr(
            validate_code.os.path,
            "exists",
            lambda p: True if "lcov.info" in str(p) else real_exists(p),
        )

        def fake_run(cmd, *a, **k):
            # diff-cover availability probe fails => treated as not installed
            if "diff-cover" in cmd and "--version" in cmd:
                return False, ""
            return True, ""

        monkeypatch.setattr(validate_code, "run_command", fake_run)
        result = validate_code.validate_javascript_frontend(quick=False, files=None)
        assert result is True

    def test_detect_changed_scopes_backslash(self, monkeypatch):
        result = validate_code.detect_changed_scopes(files=["src\\app.py"])
        assert "src/app.py" in result["changed_files"]


class TestValidateConfiguration:
    """Tests for validate_configuration."""

    def test_validates_json_files(self, monkeypatch):
        """Should validate JSON files that exist."""
        monkeypatch.setattr(
            validate_code,
            "run_command",
            lambda cmd, desc, **kw: (True, ""),
        )
        result = validate_code.validate_configuration()
        assert isinstance(result, bool)


class TestDetectChangedScopes:
    """Tests for detect_changed_scopes edge cases."""

    def test_global_config_file_triggers_full_suite(self, monkeypatch):
        """Changes to conftest.py trigger full suite."""
        monkeypatch.setattr(
            validate_code, "_get_changed_files", lambda: ["conftest.py"]
        )
        scopes = validate_code.detect_changed_scopes()
        assert scopes["full_suite"] is True

    def test_infrastructure_prefix_triggers_full_suite(self, monkeypatch):
        """Changes to scripts/ trigger full suite."""
        monkeypatch.setattr(
            validate_code, "_get_changed_files", lambda: ["scripts/validate.py"]
        )
        scopes = validate_code.detect_changed_scopes()
        assert scopes["full_suite"] is True

    def test_frontend_only_change(self, monkeypatch):
        """CSS changes should map to frontend only, not backend."""
        monkeypatch.setattr(
            validate_code, "_get_changed_files", lambda: ["src/static/css/style.css"]
        )
        scopes = validate_code.detect_changed_scopes()
        assert scopes["full_suite"] is False
        assert scopes["backend"] == []
        assert len(scopes["frontend"]) > 0


class TestUpdateCoverageBadge:
    """Tests for self-hosted README coverage badge generation."""

    def test_resolve_genbadge_from_path(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """resolve_genbadge should prefer shutil.which."""
        monkeypatch.setattr(
            validate_code.shutil, "which", lambda _name: "/bin/genbadge"
        )
        assert validate_code.resolve_genbadge() == "/bin/genbadge"

    def test_resolve_genbadge_from_venv_scripts(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """resolve_genbadge should fall back to the active Python scripts dir."""
        scripts_dir = tmp_path / "Scripts"
        scripts_dir.mkdir()
        genbadge_exe = scripts_dir / "genbadge.exe"
        genbadge_exe.write_text("", encoding="utf-8")
        monkeypatch.setattr(validate_code.shutil, "which", lambda _name: None)
        monkeypatch.setattr(
            validate_code.sys, "executable", str(scripts_dir / "python.exe")
        )
        assert validate_code.resolve_genbadge() == str(genbadge_exe)

    def test_resolve_genbadge_missing_raises(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """resolve_genbadge should raise when genbadge is not installed."""
        monkeypatch.setattr(validate_code.shutil, "which", lambda _name: None)
        monkeypatch.setattr(
            validate_code.sys,
            "executable",
            "/nonexistent/python",
        )
        with pytest.raises(RuntimeError, match="genbadge not found"):
            validate_code.resolve_genbadge()

    def test_update_coverage_badge_writes_svg(self, tmp_path: Path) -> None:
        """Genbadge should produce a non-empty SVG from coverage.xml."""
        pytest.importorskip(
            "genbadge",
            reason="genbadge[coverage] must be installed (requirements-dev.txt)",
        )
        coverage_xml = tmp_path / "coverage.xml"
        coverage_xml.write_text(_MINIMAL_COVERAGE_XML, encoding="utf-8")
        output_svg = tmp_path / "coverage.svg"

        validate_code.update_coverage_badge(coverage_xml, output_svg)

        content = output_svg.read_text(encoding="utf-8")
        assert output_svg.is_file()
        assert "<svg" in content
        assert "87" in content

    def test_update_coverage_badge_missing_input_raises(
        self,
        tmp_path: Path,
    ) -> None:
        """Missing coverage.xml should raise FileNotFoundError."""
        with pytest.raises(FileNotFoundError, match="Coverage report not found"):
            validate_code.update_coverage_badge(
                tmp_path / "missing.xml",
                tmp_path / "out.svg",
            )

    def test_main_update_coverage_badge_success(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--update-coverage-badge returns 0 when generation succeeds."""
        monkeypatch.setattr(
            validate_code,
            "update_coverage_badge",
            lambda *_args, **_kwargs: None,
        )
        monkeypatch.setattr(
            validate_code.sys,
            "argv",
            ["validate_code.py", "--update-coverage-badge"],
        )
        assert validate_code.main() == 0

    def test_main_update_coverage_badge_missing_input(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--update-coverage-badge returns 1 when coverage.xml is absent."""

        def _raise(*_args, **_kwargs) -> None:
            raise FileNotFoundError("Coverage report not found: coverage.xml")

        monkeypatch.setattr(validate_code, "update_coverage_badge", _raise)
        monkeypatch.setattr(
            validate_code.sys,
            "argv",
            ["validate_code.py", "--update-coverage-badge"],
        )
        assert validate_code.main() == 1

    def test_main_update_coverage_badge_genbadge_failure(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--update-coverage-badge returns 1 when genbadge fails."""

        def _fail(*_args, **_kwargs) -> None:
            raise subprocess.CalledProcessError(1, "genbadge")

        monkeypatch.setattr(validate_code, "update_coverage_badge", _fail)
        monkeypatch.setattr(
            validate_code.sys,
            "argv",
            ["validate_code.py", "--update-coverage-badge"],
        )
        assert validate_code.main() == 1

    def test_main_update_coverage_badge_runtime_error(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--update-coverage-badge returns 1 when genbadge is not installed."""

        def _fail(*_args, **_kwargs) -> None:
            raise RuntimeError("genbadge not found on PATH")

        monkeypatch.setattr(validate_code, "update_coverage_badge", _fail)
        monkeypatch.setattr(
            validate_code.sys,
            "argv",
            ["validate_code.py", "--update-coverage-badge"],
        )
        assert validate_code.main() == 1
