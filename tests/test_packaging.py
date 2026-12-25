"""Validate the uploaded bytes, not only source files before packaging."""

import asyncio
from copy import deepcopy
import importlib
import importlib.abc
import importlib.util
import os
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


ROOT = Path(__file__).resolve().parents[1]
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

    def test_archive_matches_plaintext_source_without_zip_encryption(self):
        self.write_archive()
        PACKAGING.validate_archive(self.archive_path, self.contents)
        with zipfile.ZipFile(self.archive_path) as archive:
            self.assertTrue(all(not member.flag_bits & 1 for member in archive.infolist()))

    def test_standard_compression_has_no_size_gate_or_external_process(self):
        contents = {"large.bin": os.urandom(1024 * 1024 + 1)}
        with patch("subprocess.run", side_effect=AssertionError("Unexpected external compressor")):
            PACKAGING.write_archive(self.archive_path, contents)
            PACKAGING.validate_archive(self.archive_path, contents)
        self.assertGreater(self.archive_path.stat().st_size, 1024 * 1024)

    def test_rejects_zip_encryption_flag(self):
        self.write_archive()
        data = bytearray(self.archive_path.read_bytes())
        flags = data.index(b"PK\x01\x02") + 8
        data[flags] |= 1
        self.archive_path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "ZIP member is encrypted"):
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
                self.assertIs(bootstrap.register_agent, definition.register_agent)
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
                    if kwargs["allowed_capabilities"][0]["capability"] == "form.work.plan":
                        ir = {"capability": "form.work.plan", "slots": {
                            "summary": "生成学号字段。", "request_intent": "form_creation",
                            "mode": "replace_empty_form", "clarification_required": False, "items": [{
                                "operation": "create", "label": "学号", "name": "student_no", "component_name": "Input", "node_id": None,
                                "requirements": "新增学号字段", "properties": [], "confirmed": [],
                            }]}}
                    else:
                        ir = {"plan_items": [{"capability": "form.field.define", "slots": {
                            "component_name": "Input", "label": "学号", "name": "student_no", "required": False,
                        }}]}
                    return SimpleNamespace(**kwargs["compiler"](ir, None))

                profile = importlib.import_module(f"{name}.form_generation.components.definitions._shared.capability_profiles")
                creation_context = {"snapshotScope": "full", "currentSchema": {"fields": []},
                    "target": {"schemaId": "form-1", "revision": "rev-1"}, "canvas": {"isBlank": True},
                    "capabilities": {"contextVersion": "form_context.v2", "profileRef": profile.PROFILE_REF}}
                checkpoints = {}
                async def save(**kwargs):
                    ref = str(len(checkpoints) + 1)
                    checkpoints[ref] = deepcopy(kwargs["output"])
                    return {"ref_id": ref, "step_key": kwargs["step_key"], "schema_version": "v1"}
                async def load(**kwargs):
                    return deepcopy(checkpoints[kwargs["checkpoint"]["ref_id"]])
                step = SimpleNamespace(inputs="生成学生表", context=creation_context, run_id="archive-test",
                                       checkpoint_store=SimpleNamespace(save=save, load=load),
                                       native_capability=SimpleNamespace(generate=generate))
                async def finish():
                    for entry in steps:
                        result = await entry["handler"](step)
                        if result["status"] != "completed":
                            return result
                        step.inputs = result["output"]
                    return result
                result = asyncio.run(finish())
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(set(result["output"]), {"form_proposal"})
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
                assert_action_draft(self, proposal)
                self.assertEqual(len(proposal["actions"]), 1)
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

    def test_does_not_check_python_syntax(self):
        name = "form_generation/properties.py"
        self.write_archive({name: b"def broken(:\n"})
        PACKAGING.validate_archive(self.archive_path)

    def test_rejects_extra_parent_directory(self):
        self.write_archive(prefix="specialized-agent-package/")
        with self.assertRaisesRegex(ValueError, "entries do not match"):
            PACKAGING.validate_archive(self.archive_path, self.contents)

    def test_does_not_check_relative_imports(self):
        self.write_archive(omitted=("form_generation/proposal.py",))
        PACKAGING.validate_archive(self.archive_path)

    def test_rejects_archive_content_differing_from_read_source(self):
        self.write_archive({"bootstrap.py": b"# different plaintext\n"})
        with self.assertRaisesRegex(ValueError, "bootstrap.py: ZIP content does not match"):
            PACKAGING.validate_archive(self.archive_path, self.contents)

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
