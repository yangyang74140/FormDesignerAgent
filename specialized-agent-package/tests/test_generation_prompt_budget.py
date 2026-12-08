"""Budget the complete native model request, not only its input_data snapshot."""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest

import test_compact_context as fixtures
from test_compact_context import compact_host, property_ir
from test_capability_profile import saved_dropdown_context, change, property_ir as changes_ir


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


class GenerationPromptBudgetTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.RealDemandPipelineTests.setUpClass.__func__(cls)
        cls.maxDiff = 1000

    def test_scoped_creation_and_blank_guidance_keep_requested_semantics(self):
        host = compact_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        menu = self.agent.proposal_capabilities(host, components=["Input"], properties=[
            {"component_name": "Input", "property": "descriptionDisplay"}])
        by_name = {item["capability"]: item["slots_schema"] for item in menu}
        expected = {"descriptionDisplay"}
        self.assertEqual(set(by_name["form.field.define"]["properties"]["properties"]["properties"]), expected)
        for name in ("proposal.begin", "proposal.needs_clarification", "proposal.unsupported", "proposal.no_change"):
            schema = by_name[name]
            self.assertIn("request_intent", schema["required"])
            field = schema["properties"]["field_requirements"]["properties"]["fields"]["items"]
            self.assertEqual(set(field["properties"]["properties"]["properties"]), expected)
        menu[0]["slots_schema"]["properties"].clear()
        regenerated = self.agent.proposal_capabilities(host, components=["Input"], properties=[])
        self.assertIn("summary", regenerated[0]["slots_schema"]["properties"])

    async def test_existing_property_request_does_not_load_creation_schemas(self):
        host = compact_host()
        original = deepcopy(host)
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}
        requests = []

        async def generate(**kwargs):
            requests.append(kwargs)
            if kwargs["output_type"] == "internal":
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            menu = kwargs["allowed_capabilities"]
            serialized = json.dumps(menu, ensure_ascii=False)
            self.assertFalse("customAllowedTypes" in serialized, "Unrelated Upload creation schema leaked into Input edit")
            self.assertFalse("field_requirements" in serialized, "No-form creation requirements leaked into existing edit")
            self.assertLess(encoded_size(menu), 16000)
            return kwargs["compiler"](property_ir(), None)

        result = await self.agent.prepare_form_requirement(SimpleNamespace(
            inputs="把姓名标题改为学生姓名", context=host, native_capability=SimpleNamespace(generate=generate)))
        self.assertEqual(len(requests), 2)
        self.assertEqual(result["output"]["proposal"]["status"], "ready", result)
        self.assertEqual(host, original)

    async def test_full_dropdown_batch_budgets_the_complete_request_and_preserves_dependencies(self):
        host = saved_dropdown_context("SelectMulti")
        values = {
            "label": "采购物品类别", "enableCustomTitle": True, "customTitle": "请选择采购物品类别",
            "description": "请选择采购物品类别，最多选择2项", "descriptionDisplay": "text",
            "placeholder": "请选择采购物品类别，最多2项", "options": [
                {"primaryKey": "pk-a", "label": "办公用品", "disabled": False, "color": "#1677FF"},
                {"primaryKey": "pk-b", "label": "电子设备", "disabled": False, "color": "#52C41A"}],
            "enableColor": True, "defaultValue": ["a", "b"], "popupMatchSelectWidth": True,
            "showSearch": True, "selectAll": True, "supportReverseSelect": True,
            "selectionLimit": {"count": 2, "message": "最多只能选择2项采购物品类别"},
            "required": True, "requiredMessage": "请至少选择1项采购物品类别",
            "edit": True, "display": True, "disableManualEdit": False, "titleHidden": False,
            "readOnlyDisplay": True, "titleAlign": "right", "titlePosition": "left", "size": "large",
        }
        scope = {"components": ["SelectMulti"], "properties": [
            {"component_name": "SelectMulti", "property": prop} for prop in values], "node_ids": ["existing"]}
        ir = changes_ir(*(change(prop, value) for prop, value in values.items()))
        original = deepcopy(host)

        async def generate(**kwargs):
            if kwargs["output_type"] == "internal":
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            request = {key: value for key, value in kwargs.items() if key != "compiler"}
            self.assertLess(encoded_size(kwargs["allowed_capabilities"]), 30000)
            self.assertLess(encoded_size(request), 105000)
            self.assertFalse("customAllowedTypes" in json.dumps(request, ensure_ascii=False))
            return kwargs["compiler"](ir, None)

        context = SimpleNamespace(inputs="修改测试下拉复选的24项配置", context=host,
                                  native_capability=SimpleNamespace(generate=generate))
        context.inputs = (await self.agent.analyze_form_requirement(context))["output"]
        result = await self.agent.prepare_form_requirement(context)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 24)
        actions = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertIn(actions["options"]["actionId"], actions["enableColor"]["dependsOn"])
        self.assertIn(actions["options"]["actionId"], actions["defaultValue"]["dependsOn"])
        self.assertEqual(host, original)

    async def test_runtime_envelope_is_not_duplicated_as_user_input(self):
        host = compact_host()
        text = "把姓名标题改为学生姓名"
        envelope = {"user_input": text, "intent_context": {"context": deepcopy(host)},
                    "specialized_context": {"rules": "internal"}, "specialized_slot_state": {},
                    "task_plan": {"steps": ["内部计划不是用户要求"]}, "tool_requirement_summary": {}}
        original = deepcopy(envelope)
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}

        async def generate(**kwargs):
            self.assertEqual(kwargs["input_data"]["user_input"], text)
            ir = ({"capability": "form.requirements.analyze", "slots": scope}
                  if kwargs["output_type"] == "internal" else property_ir())
            return kwargs["compiler"](ir, None)

        result = await self.agent.prepare_form_requirement(SimpleNamespace(
            inputs=envelope, context=host, native_capability=SimpleNamespace(generate=generate)))
        self.assertEqual(result["output"]["proposal"]["status"], "ready", result)
        self.assertEqual(result["output"]["original_input"], text)
        self.assertEqual(envelope, original)


if __name__ == "__main__":
    unittest.main()
