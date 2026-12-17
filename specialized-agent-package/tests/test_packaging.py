"""Validate the uploaded bytes, not only source files before packaging."""

import asyncio
import importlib
import importlib.abc
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4
import zipfile

from test_form_field_list import assert_action_draft


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "specialized-agent-package"
SPEC = importlib.util.spec_from_file_location("form_agent_packaging", ROOT / "package_agent.py")
PACKAGING = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGING)


class PackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory(dir=ROOT, prefix=".form-agent-package-test-")
        cls.addClassCleanup(directory.cleanup)
        cls.valid_archive = Path(directory.name) / "valid.zip"
        cls.contents = {
            path.relative_to(SOURCE).as_posix(): path.read_text(encoding="utf-8").encode("utf-8")
            for path in PACKAGING.source_files(SOURCE)
        }
        PACKAGING.write_archive(cls.valid_archive, cls.contents)

    def setUp(self):
        directory = ROOT / f".form-agent-package-test-{uuid4().hex}"
        directory.mkdir()
        self.addCleanup(shutil.rmtree, directory)
        self.archive_path = directory / "agent.zip"

    def write_archive(self, overrides=None, omitted=(), prefix=""):
        if not (overrides or omitted or prefix):
            shutil.copyfile(self.valid_archive, self.archive_path)
            return
        contents = {**self.contents, **(overrides or {})}
        with zipfile.ZipFile(self.archive_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name, content in contents.items():
                if name not in omitted:
                    archive.writestr(prefix + name, content)

    def test_oversize_archive_without_7zz_reports_how_to_retry(self):
        with patch.object(PACKAGING, "MAX_ARCHIVE_SIZE_BYTES", 1), patch.object(
            PACKAGING.shutil, "which", return_value=None
        ):
            with self.assertRaisesRegex(ValueError, "put 7zz on PATH"):
                PACKAGING.write_archive(self.archive_path, {"manifest.yaml": b"version: 1\n"})

    def test_upload_archive_stays_under_the_platform_size_limit(self):
        self.write_archive()
        self.assertLess(self.archive_path.stat().st_size, PACKAGING.MAX_ARCHIVE_SIZE_BYTES)
        PACKAGING.validate_archive(self.archive_path)

    def test_upload_request_includes_multipart_envelope(self):
        self.write_archive()
        boundary = "----WebKitFormBoundary" + "X" * 48
        filename = "specialized-agent-package-1.3.11.zip"
        prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                  'Content-Type: application/zip\r\n\r\n').encode()
        suffix = f'\r\n--{boundary}--\r\n'.encode()
        request_size = len(prefix) + self.archive_path.stat().st_size + len(suffix)
        self.assertLess(request_size, 1024 * 1024, "ZIP-only size checks miss HTTP 413 multipart overhead")
        self.assertGreaterEqual(1024 * 1024 - self.archive_path.stat().st_size, 32 * 1024)

    def test_archive_budget_reserves_upload_envelope_at_boundary(self):
        for offset in (-1, 0):
            with self.subTest(offset=offset):
                self.write_archive()
                filename = "padding.bin"
                overhead = 76 + 2 * len(filename.encode())
                padding = PACKAGING.MAX_ARCHIVE_SIZE_BYTES + offset - self.archive_path.stat().st_size - overhead
                self.assertGreater(padding, 0)
                with zipfile.ZipFile(self.archive_path, "a", compression=zipfile.ZIP_STORED) as archive:
                    archive.writestr(filename, b"x" * padding)
                self.assertEqual(self.archive_path.stat().st_size, PACKAGING.MAX_ARCHIVE_SIZE_BYTES + offset)
                self.assertLess(self.archive_path.stat().st_size, PACKAGING.MAX_UPLOAD_REQUEST_SIZE_BYTES)
                if offset == 0:
                    with self.assertRaisesRegex(ValueError, "reserve 32768 bytes for multipart"):
                        PACKAGING.validate_archive(self.archive_path)
                else:
                    PACKAGING.validate_archive(self.archive_path)

    def test_rejects_archive_at_the_platform_size_limit(self):
        self.write_archive()
        with zipfile.ZipFile(self.archive_path, "a", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("overflow.bin", b"x" * PACKAGING.MAX_ARCHIVE_SIZE_BYTES)
        with self.assertRaisesRegex(ValueError, "upload archives must be smaller than"):
            PACKAGING.validate_archive(self.archive_path)

    def test_upload_archive_loads_entrypoint_in_two_revision_namespaces(self):
        self.write_archive()
        PACKAGING.validate_archive(self.archive_path)
        sdk = ModuleType("specialized.builder.sdk")
        sdk.create_external_agent = MagicMock()
        builder = sdk.create_external_agent.return_value
        for method in ("use_replace_intent", "use_plan", "output_structured", "pipeline_step", "output_pipeline"):
            getattr(builder, method).return_value = builder
        modules = {
            "specialized": ModuleType("specialized"),
            "specialized.builder": ModuleType("specialized.builder"),
            "specialized.builder.sdk": sdk,
        }
        packages = []
        revisions = ("packaging_revision_a", "packaging_revision_b")
        archive_path = self.archive_path

        class ArchiveLoader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
            def find_spec(self, fullname, path=None, target=None):
                parts = fullname.split(".")
                if len(parts) < 2 or parts[0] not in revisions:
                    return None
                relative = "/".join(parts[1:])
                with zipfile.ZipFile(archive_path) as archive:
                    for member, is_package in ((relative + "/__init__.py", True), (relative + ".py", False)):
                        if member in archive.namelist():
                            spec = importlib.util.spec_from_loader(fullname, self, is_package=is_package)
                            spec.origin = str(archive_path / member)
                            spec.loader_state = member
                            return spec
                return None

            def create_module(self, spec):
                return None

            def exec_module(self, module):
                module.__file__ = module.__spec__.origin
                with zipfile.ZipFile(archive_path) as archive:
                    code = archive.read(module.__spec__.loader_state)
                exec(compile(code, module.__file__, "exec"), module.__dict__)

        with patch.dict(sys.modules, modules), patch.object(sys, "meta_path", [ArchiveLoader(), *sys.meta_path]):
            for name in revisions:
                package = ModuleType(name)
                package.__path__ = [str(self.archive_path)]
                sys.modules[name] = package
                bootstrap = importlib.import_module(f"{name}.bootstrap")
                definition = importlib.import_module(f"{name}.agent_definition")
                compiler = importlib.import_module(f"{name}.form_generation.proposal")
                actions = importlib.import_module(f"{name}.form_generation.action_rules")
                components = importlib.import_module(f"{name}.form_generation.components")
                self.assertIs(compiler.ACTION_KINDS, actions.ACTION_KINDS)
                self.assertIs(compiler.FLOW_COMPONENTS, components.FLOW_COMPONENTS)
                self.assertIs(bootstrap.register_agent, definition.register_agent)
                self.assertIs(definition.compile_form_proposal, compiler.compile_form_proposal)
                self.assertTrue(str(bootstrap.__file__).startswith(str(self.archive_path)))
                context = SimpleNamespace()
                first_step = len(builder.pipeline_step.call_args_list)
                bootstrap.register_specialized_agent(context)
                sdk.create_external_agent.assert_called_with(context)
                steps = [call.kwargs for call in builder.pipeline_step.call_args_list[first_step:]]
                self.assertEqual(steps[0]["key"], "form_work_plan")
                self.assertEqual(steps[-1]["key"], "form.proposal.generate")
                self.assertEqual(steps[0]["input_from"], "original_input")
                self.assertTrue(all(entry["output_visibility"] == "internal" for entry in steps[:-1]))
                self.assertEqual(steps[-1]["output_visibility"], "final_artifact")
                self.assertEqual(builder.output_pipeline.call_args.kwargs["steps"],
                                 [entry["key"] for entry in steps])
                from test_form_field_list import blank_context

                async def generate(**kwargs):
                    if kwargs["allowed_capabilities"][0]["capability"] == "form.requirements.analyze":
                        return SimpleNamespace(**kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                            "components": ["Input"], "properties": [], "node_ids": [],
                        }}, None))
                    return SimpleNamespace(**kwargs["compiler"]({"plan_items": [
                        {"capability": "proposal.begin", "slots": {
                            "request_intent": "form_creation", "summary": "生成学号字段。", "result_kind": "form_fields", "mode": "replace_empty_form",
                        }},
                        {"capability": "form.field.define", "slots": {
                            "client_ref": "student_no", "component_name": "Input", "label": "学号", "name": "student_no",
                        }},
                    ]}, None))

                profile = importlib.import_module(f"{name}.form_generation.components.definitions._shared.capability_profiles")
                creation_context = {"snapshotScope": "full", "currentSchema": {"fields": []},
                    "target": {"schemaId": "form-1", "revision": "rev-1"}, "canvas": {"isBlank": True},
                    "capabilities": {"contextVersion": "form_context.v2", "profileRef": profile.PROFILE_REF}}
                step = SimpleNamespace(inputs="生成学生表", context=creation_context,
                                       native_capability=SimpleNamespace(generate=generate))
                result = asyncio.run(definition.generate_form_proposal(step))
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(set(result["output"]), {"form_proposal"})
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
                assert_action_draft(self, proposal)
                self.assertEqual(len(proposal["actions"]), 1)
                self.assertEqual(proposal["actions"][0]["payload"]["clientRef"], "student_no")
                self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "student_no")
                property_context = {
                    "target": {"schemaId": "form-1", "revision": "rev-1"},
                    "currentSchema": {"fields": [{"id": "reason", "componentName": "Input", "props": {"label": "事由"}}]},
                    "snapshotScope": "full",
                    "capabilities": {"contextVersion": "form_context.v2", "profileRef": profile.PROFILE_REF},
                    "nodePolicies": {"reason": {"canModify": True, "allowedProperties": ["required"]}},
                }
                property_result = compiler.compile_form_proposal({"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "设置必填", "result_kind": "property_changes"}},
                    {"capability": "form.property.change", "slots": {
                        "node_id": "reason", "property": "required", "operation": "set", "value": True,
                    }},
                ]}, property_context)["output"]["form_proposal"]
                self.assertEqual(property_result["status"], "ready", property_result)
                assert_action_draft(self, property_result, "shared.form-change-confirm", property_actions=True)
                self.assertEqual(len(property_result["actions"]), 1)
                self.assertEqual(property_result["actions"][0]["payload"]["value"], True)
                packages.append(bootstrap)
            self.assertIsNot(packages[0].register_agent, packages[1].register_agent)
            self.assertEqual(builder.register.call_count, 2)

    def test_rejects_binary_python_members_including_bootstrap(self):
        for name in ("bootstrap.py", "agent_definition.py", "form_generation/proposal.py"):
            with self.subTest(name=name):
                for content in (b"%TSD-Header-###%encrypted-source", b"\x00", b"\xff"):
                    with self.subTest(content=content):
                        self.write_archive({name: content})
                        with self.assertRaisesRegex(ValueError, name):
                            PACKAGING.validate_archive(self.archive_path)

    def test_rejects_syntax_errors_in_archive_members(self):
        name = "form_generation/properties.py"
        self.write_archive({name: b"def broken(:\n"})
        with self.assertRaisesRegex(ValueError, name):
            PACKAGING.validate_archive(self.archive_path)

    def test_rejects_extra_parent_directory(self):
        self.write_archive(prefix="specialized-agent-package/")
        with self.assertRaisesRegex(ValueError, "root"):
            PACKAGING.validate_archive(self.archive_path)

    def test_rejects_missing_relative_imports(self):
        for name in (
            "form_generation/proposal.py",
            "form_generation/action_rules/component.py",
            "form_generation/components/__init__.py",
            "form_generation/components/definitions/__init__.py",
            "form_generation/components/definitions/NumberPicker.py",
            "form_generation/components/definitions/RangePicker.py",
            "form_generation/components/definitions/CascaderSelect.py",
            "form_generation/components/definitions/Upload.py",
            "form_generation/components/definitions/CustomText.py",
            "form_generation/components/definitions/CustomButton.py",
            "form_generation/components/definitions/Divider.py",
            "form_generation/components/definitions/ImageUpload.py",
            "form_generation/components/definitions/Switch.py",
            "form_generation/components/definitions/CustomParagraph.py",
            "form_generation/components/definitions/CustomSlider.py",
            "form_generation/components/definitions/Rating.py",
            "form_generation/components/definitions/_shared/__init__.py",
            "form_generation/components/definitions/_shared/helper.py",
            "form_generation/components/definitions/_shared/text.py",
            "form_generation/components/definitions/_shared/temporal.py",
            "form_generation/components/definitions/_shared/choice.py",
        ):
            with self.subTest(name=name):
                self.write_archive(omitted=(name,))
                with self.assertRaisesRegex(ValueError, name.removesuffix("/__init__.py").removesuffix(".py")):
                    PACKAGING.validate_archive(self.archive_path)

    def test_source_collection_includes_nested_rules_and_specs_only(self):
        self.write_archive()
        with zipfile.ZipFile(self.archive_path) as archive:
            names = set(archive.namelist())
        self.assertIn("form_generation/action_rules/component.py", names)
        self.assertIn("form_generation/components/__init__.py", names)
        self.assertIn("form_generation/capability_profile.py", names)
        self.assertIn("form_generation/components/definitions/_shared/capability_profiles.py", names)
        self.assertIn("form_generation/components/definitions/_shared/execution_contracts.py", names)
        for module in ("Input", "InputTextArea", "NumberPicker", "DatePicker", "TimePicker", "SelectSingle", "SelectMulti", "RangePicker", "CascaderSelect", "Upload", "CustomText", "CustomButton", "Divider", "ImageUpload", "Switch", "CustomParagraph", "CustomSlider", "Rating"):
            self.assertIn(f"form_generation/components/definitions/{module}.py", names)
        for module in ("text", "temporal", "choice", "helper"):
            self.assertIn(f"form_generation/components/definitions/_shared/{module}.py", names)
        self.assertIn("release_config.json", names)
        self.assertIn("specs/actions.md", names)
        for document in ("temporal", "date-range", "cascader", "attachment", "static-content", "media", "button", "switch-rating"):
            self.assertIn(f"specs/components/{document}.md", names)
        self.assertFalse(any("tests/" in name or "__pycache__/" in name for name in names))


if __name__ == "__main__":
    unittest.main()
