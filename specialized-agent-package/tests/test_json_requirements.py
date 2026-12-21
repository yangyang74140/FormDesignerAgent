"""JSON attachment extraction and whole-batch safety."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module
import test_compact_context as compact


module = load_compiler_module("json_requirements")


def source(document, **changes):
    value = {"status": "ready", "request_intent": "field_change", "file_name": "字段.json",
             "complete": True, "content": json.dumps(document, ensure_ascii=False)}
    value.update(changes)
    return value


class JsonRequirementsTests(unittest.TestCase):
    def test_extracts_fields_and_builds_existing_ir(self):
        result = module.extract_json_requirements(source({"fields": [
            {"componentName": "Input", "props": {"label": "姓名", "name": "person_name", "required": True}},
            {"componentName": "TimePicker", "props": {"label": "时间", "name": "time"}},
        ]}))
        self.assertEqual(result["status"], "ready")
        items = module.json_proposal_ir(result, compact.compact_host())["plan_items"]
        self.assertEqual(items[1]["slots"]["name"], "person_name")
        self.assertEqual(items[1]["slots"]["required"], True)
        self.assertEqual(items[2]["slots"]["component_name"], "TimePicker")

    def test_empty_canvas_preserves_attachment_intent_and_mode(self):
        host = compact.compact_host()
        host["canvas"]["isBlank"] = True
        host["currentSchema"]["fields"] = []
        document = {"fields": [{"componentName": "Input", "props": {"label": "姓名", "name": "n"}}]}
        for intent, mode in (("field_change", "append"), ("form_creation", "replace_empty_form")):
            for complete in (True, False):
                result = module.extract_json_requirements(source(document, request_intent=intent, complete=complete))
                items = module.json_proposal_ir(result, host)["plan_items"]
                self.assertEqual(items[0]["slots"]["request_intent"], intent)
                if complete:
                    self.assertEqual(items[0]["slots"]["mode"], mode)
                else:
                    self.assertEqual(items[0]["capability"], "proposal.unsupported")
                    self.assertEqual(len(items), 1)

    def test_incomplete_unknown_configuration_and_duplicate_json_keys_block(self):
        item = {"fields": [{"componentName": "Input", "props": {"label": "姓名", "name": "n", "custom": 1}}]}
        self.assertEqual(module.extract_json_requirements(source(item))["status"], "unsupported")
        self.assertEqual(module.extract_json_requirements(source(item, complete=False))["status"], "unavailable")
        invalid = module.extract_json_requirements(source(item, content='{"fields":[],"fields":[]}'))
        self.assertEqual(invalid["status"], "unsupported")
        self.assertEqual(invalid["code"], "JSON_INVALID")
        empty = module.extract_json_requirements(source({"fields": []}))
        self.assertEqual(empty["status"], "unsupported")
        self.assertEqual(empty["code"], "JSON_FIELDS_EMPTY")

    def test_nested_fields_require_explicit_flattening(self):
        document = {"fields": [{"componentName": "SectionGroup", "componentCategory": "container",
                                "children": [{"componentName": "Input", "props": {"label": "姓名", "name": "n"}}]}]}
        self.assertEqual(module.extract_json_requirements(source(document))["status"], "needs_clarification")
        self.assertEqual(module.extract_json_requirements(source(document, flatten_nested=True))["status"], "ready")


class JsonPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        compact.RealDemandPipelineTests.setUpClass.__func__(cls)

    async def test_json_source_reaches_whole_batch_proposal(self):
        raw = source({"fields": [{"componentName": "Input",
                                   "props": {"label": "姓名", "name": "person_name"}}]})

        async def generate(**kwargs):
            self.assertIn("json_source", kwargs["allowed_capabilities"][0]["slots_schema"]["properties"])
            return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                "components": [], "properties": [], "node_ids": [], "knowledge_only": False,
                "json_source": raw,
            }}, None)

        context = SimpleNamespace(inputs="根据上传的 JSON 添加字段", context=compact.compact_host(),
                                  event_publisher=AsyncMock(),
                                  clarification=SimpleNamespace(request=AsyncMock()),
                                  native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        proposal = prepared["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["name"], "person_name")
        self.assertEqual(prepared["output"]["original_input"]["json_source"], raw)


if __name__ == "__main__":
    unittest.main()
