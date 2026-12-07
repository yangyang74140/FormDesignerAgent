"""Keep cached test results bound to all packaging and regression inputs."""

from contextlib import contextmanager, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[2] / "package_agent.py"
SPEC = importlib.util.spec_from_file_location("form_agent_packaging_cache_tests", SCRIPT)
PACKAGING = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGING)


class PackagingCacheTests(unittest.TestCase):
    def setUp(self):
        self.stdout = io.StringIO()
        redirect = redirect_stdout(self.stdout)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        # platform.platform() can itself invoke subprocess.run on macOS; do that
        # before mocking the packaging test runner.
        platform.platform()
        temporary = tempfile.TemporaryDirectory(prefix="form-agent-cache-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "specialized-agent-package"
        files = {
            "package_agent.py": "# packaging entrypoint\n",
            "package_agent.sh": "#!/bin/sh\n",
            "sync_component_contracts.py": "# contract generator\n",
            "README.md": "Package documentation\n",
            "doc/property-context.example.json": "{}\n",
            "specialized-agent-package/manifest.yaml": 'version: "1.2.3"\n',
            "specialized-agent-package/bootstrap.py": "# entrypoint\n",
            "specialized-agent-package/agent_definition.py": "# definition\n",
            "specialized-agent-package/README.md": "Plugin documentation\n",
            "specialized-agent-package/release_config.json": "{}\n",
            "specialized-agent-package/form_generation/__init__.py": "",
            "specialized-agent-package/tests/test_example.py": "# regression test\n",
            "specialized-agent-package/tests/fixtures/example.json": "{}\n",
            "specialized-agent-package/specs/actions.md": "Actions\n",
        }
        for name, content in files.items():
            self.write(name, content)
        self.output = self.root / "specialized-agent-package-1.2.3.zip"
        self.cache = self.root / ".cache/form-agent-package/tests.json"
        script_patch = patch.object(PACKAGING, "__file__", str(self.root / "package_agent.py"))
        script_patch.start()
        self.addCleanup(script_patch.stop)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def fingerprint(self):
        return PACKAGING.validation_fingerprint(self.root, self.source)

    @contextmanager
    def successful_tests(self):
        with patch.object(PACKAGING.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0)
            yield run

    def test_fingerprint_tracks_contents_paths_and_all_regression_inputs(self):
        baseline = self.fingerprint()
        self.assertRegex(baseline, r"^[a-f0-9]{64}$")
        self.assertEqual(baseline, self.fingerprint())
        for name in (
            "specialized-agent-package/agent_definition.py",
            "specialized-agent-package/tests/test_example.py",
            "specialized-agent-package/tests/fixtures/example.json",
            "specialized-agent-package/specs/actions.md",
            "specialized-agent-package/release_config.json",
            "doc/property-context.example.json",
            "package_agent.py",
            "package_agent.sh",
            "sync_component_contracts.py",
            "README.md",
        ):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                metadata = path.stat()
                path.write_bytes(original + b" ")
                os.utime(path, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
                self.assertNotEqual(baseline, self.fingerprint())
                path.write_bytes(original)
                self.assertEqual(baseline, self.fingerprint())
        added = self.write("specialized-agent-package/tests/fixtures/extra.json", "{}")
        self.assertNotEqual(baseline, self.fingerprint())
        added.rename(added.with_name("renamed.json"))
        renamed = self.fingerprint()
        self.assertNotEqual(baseline, renamed)
        added.with_name("renamed.json").unlink()
        self.assertEqual(baseline, self.fingerprint())

    def test_fingerprint_ignores_generated_and_hidden_files(self):
        baseline = self.fingerprint()
        for name in (
            "specialized-agent-package/__pycache__/module.pyc",
            "specialized-agent-package/.hidden/data.json",
            "doc/.hidden-example.json",
            ".cache/form-agent-package/tests.json",
            "specialized-agent-package-1.2.3.zip",
        ):
            self.write(name, "generated content")
        self.assertEqual(baseline, self.fingerprint())

    def test_fingerprint_tracks_interpreter_and_python_environment(self):
        baseline = self.fingerprint()
        alternate = self.write("alternate-python", "another interpreter")
        with patch.object(PACKAGING.sys, "executable", str(alternate)):
            self.assertNotEqual(baseline, self.fingerprint())
        with patch.object(PACKAGING.sys, "prefix", "/different/venv"):
            self.assertNotEqual(baseline, self.fingerprint())
        with patch.dict(os.environ, {"PYTHONPATH": "/different/imports"}):
            self.assertNotEqual(baseline, self.fingerprint())

    def test_cache_round_trip_and_invalid_records_are_misses(self):
        fingerprint = self.fingerprint()
        self.assertFalse(PACKAGING.read_test_cache(self.cache, fingerprint))
        PACKAGING.write_test_cache(self.cache, fingerprint)
        self.assertEqual(json.loads(self.cache.read_text()), {"version": 1, "fingerprint": fingerprint})
        self.assertTrue(PACKAGING.read_test_cache(self.cache, fingerprint))
        self.assertFalse(PACKAGING.read_test_cache(self.cache, "different"))
        for content in ("not json", "null", "[]", "{}", json.dumps({"version": 2, "fingerprint": fingerprint})):
            with self.subTest(content=content):
                self.cache.write_text(content, encoding="utf-8")
                self.assertFalse(PACKAGING.read_test_cache(self.cache, fingerprint))

    def test_first_build_runs_tests_next_build_reuses_and_retest_forces(self):
        with self.successful_tests() as run:
            PACKAGING.main([])
            self.assertEqual(run.call_count, 1)
            self.assertTrue(self.output.is_file())
            PACKAGING.main([])
            self.assertEqual(run.call_count, 1)
            PACKAGING.main(["--retest"])
            self.assertEqual(run.call_count, 2)
        with zipfile.ZipFile(self.output) as archive:
            self.assertIn("form_generation/__init__.py", archive.namelist())
            self.assertNotIn("tests/test_example.py", archive.namelist())

    def test_changed_inputs_and_corrupt_cache_rerun_tests(self):
        with self.successful_tests() as run:
            PACKAGING.main([])
            expected_calls = 1
            for name in (
                "specialized-agent-package/agent_definition.py",
                "specialized-agent-package/tests/test_example.py",
                "specialized-agent-package/tests/fixtures/example.json",
                "doc/property-context.example.json",
                "sync_component_contracts.py",
                "package_agent.sh",
            ):
                with self.subTest(name=name):
                    path = self.root / name
                    path.write_text(path.read_text() + " ", encoding="utf-8")
                    PACKAGING.main([])
                    expected_calls += 1
                    self.assertEqual(run.call_count, expected_calls)
            self.cache.write_text("invalid JSON", encoding="utf-8")
            PACKAGING.main([])
            self.assertEqual(run.call_count, expected_calls + 1)

    def test_failed_tests_leave_previous_archive_and_no_success_cache(self):
        self.output.write_bytes(b"previous archive")
        failure = subprocess.CalledProcessError(1, ["unittest"])
        with patch.object(PACKAGING.subprocess, "run", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                PACKAGING.main([])
        self.assertFalse(self.cache.exists())
        self.assertEqual(self.output.read_bytes(), b"previous archive")

    def test_changes_during_tests_do_not_publish_or_record_success(self):
        def change_source(*args, **kwargs):
            self.write("specialized-agent-package/agent_definition.py", "# changed during tests\n")
            return subprocess.CompletedProcess([], 0)

        with patch.object(PACKAGING.subprocess, "run", side_effect=change_source):
            with self.assertRaises((RuntimeError, ValueError)):
                PACKAGING.main([])
        self.assertFalse(self.output.exists())
        self.assertFalse(self.cache.exists())

    def test_failed_retest_invalidates_previous_success_and_keeps_archive(self):
        with self.successful_tests():
            PACKAGING.main([])
        original = self.output.read_bytes()
        self.assertTrue(self.cache.exists())
        failure = subprocess.CalledProcessError(1, ["unittest"])
        with patch.object(PACKAGING.subprocess, "run", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                PACKAGING.main(["--retest"])
        self.assertFalse(self.cache.exists())
        self.assertEqual(self.output.read_bytes(), original)

    def test_changes_during_archive_validation_keep_existing_zip_and_clean_temporary(self):
        self.output.write_bytes(b"previous archive")
        original_validate = PACKAGING.validate_archive

        def validate_and_change(path):
            original_validate(path)
            self.write("specialized-agent-package/agent_definition.py", "# changed during ZIP validation\n")

        with self.successful_tests(), patch.object(PACKAGING, "validate_archive", side_effect=validate_and_change):
            with self.assertRaises((RuntimeError, ValueError)):
                PACKAGING.main([])
        self.assertEqual(self.output.read_bytes(), b"previous archive")
        self.assertFalse(self.cache.exists())
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_cache_hit_still_validates_zip_before_replacing_archive(self):
        with self.successful_tests() as run:
            PACKAGING.main([])
            original = self.output.read_bytes()
            with patch.object(PACKAGING, "validate_archive", side_effect=ValueError("invalid ZIP")) as validate:
                with self.assertRaisesRegex(ValueError, "invalid ZIP"):
                    PACKAGING.main([])
                validate.assert_called_once()
            self.assertEqual(run.call_count, 1)
        self.assertEqual(self.output.read_bytes(), original)

    def test_relative_output_is_resolved_from_callers_working_directory(self):
        caller = self.root / "caller"
        caller.mkdir()
        previous = Path.cwd()
        try:
            os.chdir(caller)
            with self.successful_tests():
                PACKAGING.main(["--output", "custom.zip"])
        finally:
            os.chdir(previous)
        self.assertTrue((caller / "custom.zip").is_file())
        self.assertFalse(self.output.exists())

    def test_detached_shell_launcher_uses_repository_in_callers_directory(self):
        launcher = self.write("downloads with spaces/package_agent.sh", SCRIPT.with_suffix(".sh").read_text())
        self.write("package_agent.py", "import sys\nprint(sys.argv[1])\n")
        result = subprocess.run(["sh", str(launcher), "custom output.zip"], cwd=self.root,
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "custom output.zip")

        result = subprocess.run(["sh", str(launcher)], cwd=launcher.parent, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("请进入 FormDesignerAgent 仓库根目录", result.stderr)


if __name__ == "__main__":
    unittest.main()
