"""Budget real per-group model requests rather than an obsolete batch builder."""
from copy import deepcopy
import json

from compiler_package import load_compiler_module
from workflow_fixtures import WorkflowTestCase, fragment, item, plan
from test_capability_profile import host, saved_dropdown_context


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


class GenerationPromptBudgetTests(WorkflowTestCase):
    def test_scoped_creation_menu_has_one_field_schema_without_legacy_field_draft(self):
        proposal = load_compiler_module("proposal")
        menu = proposal.proposal_capabilities(host(), components=["Input"], properties=[
            {"component_name": "Input", "property": "descriptionDisplay"}])
        by_name = {item["capability"]: item["slots_schema"] for item in menu}
        self.assertEqual(set(by_name["form.field.define"]["properties"]["properties"]["properties"]), {"descriptionDisplay"})
        self.assertTrue(all("field_draft" not in schema["properties"] and "field_requirements" not in schema["properties"]
                            for name, schema in by_name.items() if name.startswith("proposal.")))

    async def test_existing_property_group_does_not_load_creation_or_unrelated_rules(self):
        def response(request):
            serialized = json.dumps(request["allowed_capabilities"])
            for forbidden in ("customAllowedTypes", "field_requirements", "form.field.define", "field_draft"):
                self.assertNotIn(forbidden, serialized)
            self.assertLess(encoded_size(request["allowed_capabilities"]), 16000)
            self.assertLess(encoded_size({k: v for k, v in request.items() if k != "compiler"}), 45000)
            return fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")
        result, run = await self.run_workflow(plan(item("property_changes", label=None, node="existing", properties=["label"])), [response])
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(len(run.calls), 2)

    async def test_runtime_envelope_projects_original_user_text_without_internal_plan(self):
        text = "把姓名标题改为学生姓名"
        context = host()
        envelope = {"user_input": text, "intent_context": {"context": deepcopy(context)},
                    "specialized_context": {"rules": "internal"}, "specialized_slot_state": {},
                    "task_plan": {"steps": ["内部计划不是用户要求"]}, "tool_requirement_summary": {}}
        before = deepcopy(envelope)
        def response(request):
            self.assertEqual(request["input_data"]["user_input"], text)
            return fragment("form.property.change", node_id="existing", property="label", operation="set", value="学生姓名")
        result, run = await self.run_workflow(plan(item("property_changes", label=None, node="existing", properties=["label"])),
            [response], context=context, user_input=envelope)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertEqual(run.calls[0]["input_data"]["user_input"], text)
        self.assertEqual(envelope, before)
