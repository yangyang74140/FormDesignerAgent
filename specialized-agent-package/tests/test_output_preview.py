"""在不安装平台 SDK 的情况下校验页面节点事件协议和完整表单输出。"""

from collections import UserDict
from dataclasses import dataclass
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from test_form_field_list import assert_action_draft
from workflow_fixtures import WorkflowTestCase, creation, item, plan
from test_capability_profile import host


class OutputPreviewTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        package_name = "form_preview_test_package"
        package = ModuleType(package_name)
        package.__path__ = [str(root)]
        sdk = ModuleType("specialized.builder.sdk")
        sdk.create_external_agent = MagicMock()
        cls.modules = patch.dict(sys.modules, {
            package_name: package,
            "specialized": ModuleType("specialized"),
            "specialized.builder": ModuleType("specialized.builder"),
            "specialized.builder.sdk": sdk,
        })
        cls.modules.start()
        cls.addClassCleanup(cls.modules.stop)
        spec = importlib.util.spec_from_file_location(
            f"{package_name}.agent_definition", root / "agent_definition.py"
        )
        cls.agent = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.agent
        spec.loader.exec_module(cls.agent)
        from importlib import import_module
        from compact_context_fixtures import fixture_compiler_module

        cls.compiler = fixture_compiler_module(import_module(package_name + ".form_generation.proposal"))
        cls.model = fixture_compiler_module(import_module(package_name + ".form_generation.model_context"))

    def test_agent_registers_one_final_proposal_pipeline(self):
        builder = MagicMock()
        for method in (
            "use_replace_intent", "use_plan", "output_structured",
            "pipeline_step", "output_pipeline",
        ):
            getattr(builder, method).return_value = builder
        with patch.object(self.agent, "create_external_agent", return_value=builder):
            self.agent.register_agent(SimpleNamespace())
        steps = {call.kwargs["key"]: call.kwargs for call in builder.pipeline_step.call_args_list}
        final_step_key = "form.proposal.generate"
        self.assertEqual(next(iter(steps)), "form_work_plan")
        self.assertEqual(list(steps)[-1], final_step_key)
        self.assertEqual(steps["form_work_plan"]["title"], "梳理本次表单需求")
        self.assertEqual(steps["form_work_process"]["title"], "整理字段配置")
        self.assertEqual(steps["form_work_assemble"]["title"], "检查整份方案")
        self.assertEqual(steps[final_step_key]["title"], "整理方案结果")
        self.assertEqual(steps["form_work_plan"]["running_title"], "正在梳理本次表单需求")
        self.assertEqual(steps["form_work_assemble"]["completed_title"], "方案检查完成")
        self.assertEqual(steps["form_work_plan"]["input_from"], "original_input")
        self.assertIn("form_work_assemble", steps)
        self.assertEqual(list(steps), ["form_work_plan", "form_work_process", "form_work_assemble", "form.proposal.generate"])
        for name in ("analyze_form_requirement", "prepare_form_requirement", "generate_form_proposal",
                     "generate_confirmed_proposal", "compile_platform_proposal"):
            self.assertFalse(hasattr(self.agent, name), name)
        for key, entry in steps.items():
            if key != "form_work_plan":
                self.assertEqual(entry["input_from"], "previous_step")
            if key != final_step_key:
                self.assertEqual(entry["output_type"], "internal")
                self.assertEqual(entry["output_visibility"], "internal")
            self.assertEqual(entry["reasoning_visibility"],
                             "visible" if key in {"form_work_plan", "form_work_process"} else "trace_only")
            self.assertEqual(entry["timeout_ms"], 0 if key in {
                "form_work_plan", "form_work_process", "form_work_assemble"
            } else 120000)
        step = steps[final_step_key]
        self.assertEqual(step["output_visibility"], "final_artifact")
        self.assertEqual(step["reasoning_visibility"], "trace_only")
        self.assertEqual(step["output_contract"], self.agent.FORM_PROPOSAL_CONTRACT)
        builder.output_structured.assert_called_once_with(
            kind="form_proposal", schema=self.agent.FORM_PROPOSAL_CONTRACT, schema_version="1",
        )
        pipelines = {call.kwargs["key"]: call.kwargs for call in builder.output_pipeline.call_args_list}
        pipeline = pipelines[self.agent.FORM_PROPOSAL_PIPELINE]
        self.assertEqual(pipeline["artifact_kind"], "form_proposal")
        self.assertEqual(pipeline["final_contract"], self.agent.FORM_PROPOSAL_CONTRACT)
        self.assertEqual(pipeline["steps"], list(steps))


    def test_bootstrap_uses_revision_package_relative_import(self):
        root = Path(__file__).resolve().parents[1]
        from importlib import import_module

        for package_name in ("form_revision_a", "form_revision_b"):
            package = ModuleType(package_name)
            package.__path__ = [str(root)]
            with patch.dict(sys.modules, {package_name: package}):
                bootstrap = import_module(f"{package_name}.bootstrap")
                definition = import_module(f"{package_name}.agent_definition")
                compiler = import_module(f"{package_name}.form_generation.proposal")
                self.assertIs(bootstrap.register_agent, definition.register_agent)
                workflow = import_module(f"{package_name}.form_generation.component_workflow")
                self.assertIs(definition.register_component_workflow, workflow.register_component_workflow)
                self.assertEqual(compiler.__package__, f"{package_name}.form_generation")
                context = SimpleNamespace()
                with patch.object(bootstrap, "register_agent") as register:
                    bootstrap.register_specialized_agent(context)
                register.assert_called_once_with(context)


    async def test_event_publishers_support_sync_and_async_fallback(self):
        payload = {"block_id": "form_proposal"}
        publisher = MagicMock()
        emitter = AsyncMock()
        await self.agent._publish_event(SimpleNamespace(
            event_publisher=publisher, emit=emitter,
        ), "form.proposal.completed", payload)
        publisher.assert_called_once_with("form.proposal.completed", payload)
        emitter.assert_not_awaited()
        await self.agent._publish_event(SimpleNamespace(emit=emitter), "form.proposal.completed", payload)
        emitter.assert_awaited_once_with("form.proposal.completed", payload)


class RegisteredOutputTests(WorkflowTestCase):
    @classmethod
    def setUpClass(cls):
        OutputPreviewTests.setUpClass.__func__(cls)

    def real_runner(self, work_plan, responses, **kwargs):
        run = self.runner(work_plan, responses, **kwargs)
        builder = MagicMock()
        for method in ("use_replace_intent", "use_plan", "output_structured", "pipeline_step", "output_pipeline"):
            getattr(builder, method).return_value = builder
        with patch.object(self.agent, "create_external_agent", return_value=builder):
            self.agent.register_agent(SimpleNamespace())
        run.registrations = {call.kwargs["key"]: call.kwargs for call in builder.pipeline_step.call_args_list}
        return run

    async def test_registered_handlers_publish_one_unique_complete_confirmation(self):
        context = host()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        context["schemaVersion"] = context["currentSchema"]["schemaVersion"] = "1.1.0"
        run = self.real_runner(plan(item(label="学号", name="student_no"), item(label="性别", component="Radio.Group"),
            intent="form_creation", mode="replace_empty_form", title="学生信息表"),
            [creation("学号", name="student_no", required=True), creation("性别", "Radio.Group", required=False,
                options=[{"label": "男", "value": "male"}, {"label": "女", "value": "female"}])], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        assert_action_draft(self, proposal)
        self.assertEqual(proposal["schemaVersion"], "1.1.0")
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], ["学号", "性别"])
        self.assertEqual(proposal["actions"][1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}])
        self.assertEqual(set(result["output"]), {"form_proposal"})
        run.step.event_publisher.assert_awaited_once_with("form.proposal.completed", {
            "block_id": "form_proposal", "title": "表单设计提案", "status": "ready", "proposal": proposal})

    async def test_registered_student_creation_keeps_basic_props_without_extra_display_metadata(self):
        context = host()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        run = self.real_runner(plan(item(label="姓名", name="xm_fxan"),
            item(label="年龄", component="NumberPicker", name="nl_2uyg"),
            intent="form_creation", mode="replace_empty_form", title="学生信息表"),
            [creation("姓名", name="xm_fxan"), creation("年龄", "NumberPicker", name="nl_2uyg")], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["presentation"], {"kind": "shared.form-create-confirm", "title": "学生信息表"})
        self.assertEqual([action["payload"]["props"] for action in proposal["actions"]],
                         [{"label": "姓名", "name": "xm_fxan"}, {"label": "年龄", "name": "nl_2uyg"}])
        self.assertEqual([action["display"] for action in proposal["actions"]],
                         [{"selectedByDefault": True}, {"selectedByDefault": True}])
        run.step.event_publisher.assert_awaited_once()
        self.assertEqual(run.step.event_publisher.call_args.args[1]["proposal"], proposal)

    async def test_native_envelope_objects_preserve_registered_result(self):
        @dataclass(frozen=True)
        class StepResult:
            status: str
            output: object = None
            diagnostics: object = None
            summary: str = ""
        for result_type in (dict, UserDict, SimpleNamespace, StepResult):
            with self.subTest(result_type=result_type.__name__):
                run = self.real_runner(plan(item()), [creation(required=False)])
                generate = run.step.native_capability.generate.side_effect
                async def envelope(**kwargs):
                    compiled = await generate(**kwargs)
                    return result_type(**compiled)
                run.step.native_capability.generate.side_effect = envelope
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["output"]["form_proposal"]["status"], "ready")
                run.step.event_publisher.assert_awaited_once()

    async def test_failed_native_envelope_never_publishes(self):
        run = self.real_runner(plan(item()), [creation(required=False)])
        run.step.native_capability.generate.side_effect = None
        run.step.native_capability.generate.return_value = SimpleNamespace(status="failed",
            error_code="native_generation_failed", summary="生成失败", diagnostics=[{"code": "NATIVE_FAILED"}])
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "native_generation_failed")
        run.step.event_publisher.assert_not_awaited()

    async def test_delivery_preserves_business_question_without_actions(self):
        step = SimpleNamespace(event_publisher=AsyncMock())
        proposal = {"status": "needs_clarification", "summary": "还需补充信息。", "question": "需要哪些字段？"}
        result = await self.agent._deliver_proposal(step, proposal, [{"code": "BUSINESS_QUESTION"}])
        self.assertEqual(result["display_summary"], "还需补充信息。\n\n需要哪些字段？")
        self.assertEqual(set(result["output"]), {"form_proposal"})
        self.assertNotIn("actions", result["output"]["form_proposal"])
        step.event_publisher.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
