"""Property-only registrations never expand field creation or raw props mutation."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview

from compiler_package import load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_non_executable, blank_context, compile_fields
from test_form_proposal import compile_items

COMPONENTS = load_compiler_module("components")
PROPOSAL = load_compiler_module("proposal")
REFERENCE = load_compiler_module("reference")

PROPERTY_ONLY = {"RangePicker": "日期区间", "CascaderSelect": "级联选择", "Upload": "附件",
                 "CustomText": "文本", "CustomButton": "按钮", "Divider": "分割线", "ImageUpload": "图片上传",
                 "CustomParagraph": "描述文本", "CustomSlider": "轮播图", "Rating": "评分"}


class PropertyOnlyComponentTests(unittest.TestCase):
    def test_index_and_explanations_keep_generation_separate(self):
        index = {item["componentName"]: item for item in REFERENCE.component_reference_index()}
        for name, label in PROPERTY_ONLY.items():
            self.assertIn(name, COMPONENTS.PROPERTY_COMPONENTS)
            self.assertNotIn(name, COMPONENTS.FLOW_COMPONENTS)
            self.assertEqual(index[name]["label"], label)
            self.assertTrue(index[name]["propertyRulesRegistered"])
            result = PROPOSAL.compile_form_proposal(describe(component_name=label), {})["output"]["form_proposal"]
            self.assertEqual(result["status"], "no_change", result)
            self.assertIn(f"`{name}`", result["summary"])
            self.assertIn("不能通过 form.field.define 新增", result["summary"])
            assert_non_executable(self, result)

    def test_image_alias_resolves_to_source_component_identity(self):
        result = PROPOSAL.compile_form_proposal(describe(component_name="图片"), {})["output"]["form_proposal"]
        self.assertEqual(result["status"], "no_change", result)
        self.assertIn("ImageUpload", result["summary"])
        self.assertIn("图片上传", result["summary"])
        assert_non_executable(self, result)

    def test_host_create_authorization_does_not_expand_local_field_ir(self):
        for name, label in PROPERTY_ONLY.items():
            context = deepcopy(blank_context())
            context["capabilities"]["components"][name] = {"writableProps": ["label", "name", "required", "placeholder"]}
            result = compile_fields([{"client_ref": "new_field", "component_name": name, "label": label, "name": "new_field"}], context)
            self.assertEqual(result["status"], "unsupported", result)
            assert_non_executable(self, result)

    def test_raw_updates_cannot_bypass_semantic_rules(self):
        for name, label in PROPERTY_ONLY.items():
            context = deepcopy(blank_context())
            context["canvas"]["isBlank"] = False
            context["currentSchema"]["fields"] = [{"id": "a", "componentName": name, "props": {"label": label, "name": "field"}}]
            context["capabilities"]["components"][name] = {"writableProps": ["label", "options", "maxCount", "relatedField"]}
            items = [{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "mode": "append", "request_intent": "other"}},
                     {"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {"label": "新标题"}}}}]
            result = compile_items(items, context)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertIn("form.property.change", result["summary"])
            assert_non_executable(self, result)


class PropertyOnlyPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_source_names_are_available_to_the_model_and_explanations_do_not_need_host_access(self):
        for name, label in PROPERTY_ONLY.items():
            request = f"告诉我{label}有哪些属性规则"
            context = SimpleNamespace(inputs=request, context={}, event_publisher=AsyncMock(),
                                      clarification=SimpleNamespace(request=AsyncMock()))

            async def generate(**kwargs):
                self.assertEqual(kwargs["input_data"]["user_input"], request)
                index = {item["componentName"]: item for item in kwargs["input_data"]["component_reference"]}
                self.assertEqual(index[name]["label"], label)
                return kwargs["compiler"](describe(component_name=name), None)

            context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
            prepared = await self.agent.prepare_form_requirement(context)
            context.inputs = prepared["output"]
            confirmed = await self.agent.collect_guidance(context)
            context.inputs = confirmed["output"]
            result = await self.agent.generate_confirmed_proposal(context)
            proposal = result["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "no_change", proposal)
            assert_non_executable(self, proposal)
            self.assertIn(label, proposal["summary"])
            context.clarification.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
