"""Package without running regression tests or accessing their legacy cache."""

from contextlib import contextmanager, redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[2] / "package_agent.py"
SPEC = importlib.util.spec_from_file_location("form_agent_packaging_cli_tests", SCRIPT)
PACKAGING = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGING)


class PackagingCommandTests(unittest.TestCase):
    def setUp(self):
        self.stdout = io.StringIO()
        redirect = redirect_stdout(self.stdout)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        temporary = tempfile.TemporaryDirectory(prefix="form-agent-cli-test-")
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

    @contextmanager
    def without_tests(self):
        with patch.object(subprocess, "run", side_effect=AssertionError("Unexpected test runner")) as run:
            yield run

    def test_does_not_read_unrelated_files_or_python_environment(self):
        for name in (
            "specialized-agent-package/tests/test_example.py",
            "specialized-agent-package/tests/fixtures/example.json",
            "doc/property-context.example.json",
            "README.md",
            ".cache/form-agent-package/tests.json",
        ):
            self.write(name, "\x00")
        with self.without_tests(), patch.dict(os.environ, {"PYTHONPATH": "/different/imports"}):
            PACKAGING.main([])
        self.assertTrue(self.output.is_file())

    def test_builds_never_run_tests_or_create_a_test_cache(self):
        with self.without_tests() as run:
            PACKAGING.main([])
            self.assertTrue(self.output.is_file())
            PACKAGING.main([])
            run.assert_not_called()
        self.assertFalse(self.cache.exists())
        with zipfile.ZipFile(self.output) as archive:
            self.assertIn("form_generation/__init__.py", archive.namelist())
            self.assertNotIn("tests/test_example.py", archive.namelist())

    def test_changed_inputs_do_not_read_or_rewrite_legacy_test_cache(self):
        self.write(".cache/form-agent-package/tests.json", "invalid JSON")
        original_read = Path.read_text

        def read_without_cache(path, *args, **kwargs):
            if path == self.cache:
                raise AssertionError("Packaging read the legacy test cache")
            return original_read(path, *args, **kwargs)

        with self.without_tests() as run, patch.object(Path, "read_text", read_without_cache):
            PACKAGING.main([])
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
            run.assert_not_called()
        self.assertEqual(self.cache.read_text(), "invalid JSON")

    def test_failed_compression_keeps_previous_archive_and_cleans_temporary(self):
        self.output.write_bytes(b"previous archive")
        with self.without_tests(), patch.object(PACKAGING, "write_archive", side_effect=OSError("compression failed")):
            with self.assertRaisesRegex(OSError, "compression failed"):
                PACKAGING.main([])
        self.assertFalse(self.cache.exists())
        self.assertEqual(self.output.read_bytes(), b"previous archive")
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_encrypted_source_keeps_existing_zip_and_cleans_temporary(self):
        self.output.write_bytes(b"previous archive")
        self.write("specialized-agent-package/agent_definition.py", "%TSD-Header-###%encrypted-source")
        with self.without_tests():
            with self.assertRaisesRegex(ValueError, "agent_definition.py"):
                PACKAGING.main([])
        self.assertEqual(self.output.read_bytes(), b"previous archive")
        self.assertFalse(self.cache.exists())
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_preserves_source_line_endings(self):
        path = self.source / "bootstrap.py"
        content = b"# entrypoint\r\n# another line\r\n"
        path.write_bytes(content)
        with self.without_tests():
            PACKAGING.main([])
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual(archive.read("bootstrap.py"), content)

    def test_every_build_validates_zip_before_replacing_archive(self):
        with self.without_tests() as run:
            PACKAGING.main([])
            original = self.output.read_bytes()
            with patch.object(PACKAGING, "validate_archive", side_effect=ValueError("invalid ZIP")) as validate:
                with self.assertRaisesRegex(ValueError, "invalid ZIP"):
                    PACKAGING.main([])
                validate.assert_called_once()
            run.assert_not_called()
        self.assertEqual(self.output.read_bytes(), original)

    def test_relative_output_is_resolved_from_callers_working_directory(self):
        caller = self.root / "caller"
        caller.mkdir()
        previous = Path.cwd()
        try:
            os.chdir(caller)
            with self.without_tests():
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
