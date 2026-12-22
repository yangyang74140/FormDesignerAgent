"""Exercise choice patches through the documented recursive SDK field gate."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import test_output_preview
from test_choice_group_conversion import COMPONENTS, compile_changes, group_host
from test_choice_patch_compatibility import option_context
from test_properties import change


def assert_allowed_fields(test, value, forbidden, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            test.assertNotIn(key, forbidden, f"native_capability_forbidden_field: {path}.{key}")
            assert_allowed_fields(test, child, forbidden, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            assert_allowed_fields(test, child, forbidden, f"{path}[{index}]")


class ChoiceGenerationEntryTests(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    def context(self, snapshot, items):
        ir = {"plan_items": [{"capability": "proposal.begin", "slots": {
            "result_kind": "property_changes", "summary": "调整审批类型",
        }}, *items]}
        context = SimpleNamespace(inputs="修改测试单选框，生成确认草稿，不应用、不保存",
                                  context=snapshot, event_publisher=AsyncMock())

        async def generate(**kwargs):
            assert_allowed_fields(self, ir, set(kwargs["forbidden_fields"]))
            return kwargs["compiler"](ir, context)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        return context


    def test_bad_patch_reports_property_path_and_keys_not_missing_snapshot(self):
        for patch, missing, extra in (({"label": "普通审批"}, "primaryKey", None),
                                      ({"primaryKey": "pk-a", "label": "普通审批", "value": "PRIVATE_BUSINESS_VALUE"}, None, "value")):
            proposal = compile_changes([change("options", [patch])], group_host())
            self.assertEqual(proposal["status"], "unsupported", proposal)
            diagnostic = proposal["diagnostics"][0]
            self.assertEqual(diagnostic["code"], "INVALID_VALUE")
            for token in ("Radio.Group", "自定义选项", "options", "$[0]", missing or extra):
                self.assertIn(token, diagnostic["message"])
            self.assertIn("缺少必需字段" if missing else "不支持字段", diagnostic["message"])
            self.assertNotIn("PRIVATE_BUSINESS_VALUE", diagnostic["message"])
            self.assertNotIn("actions", proposal)

    def test_host_schema_mismatch_names_the_rejected_property(self):
        snapshot = group_host()
        snapshot["capabilities"]["components"]["Radio.Group"]["properties"]["options"]["valueSchema"]["items"]["required"].append("value")
        proposal = compile_changes([change("options", [{"primaryKey": "pk-a", "label": "普通审批"}])], snapshot)
        diagnostic = proposal["diagnostics"][0]
        self.assertEqual(diagnostic["code"], "INVALID_VALUE")
        for token in ("Radio.Group", "自定义选项", "options", "$[0]", "缺少必需字段：value"):
            self.assertIn(token, diagnostic["message"])
        self.assertEqual(proposal["summary"], diagnostic["message"])
        self.assertNotIn("actions", proposal)

    def test_missing_snapshot_and_node_authority_keep_distinct_errors(self):
        for missing, expected in (("options", "MISSING_OPTIONS"), ("policy", "MISSING_NODE_POLICY")):
            snapshot = group_host()
            if missing == "options":
                snapshot["currentSchema"]["fields"][0]["props"].pop("options")
            else:
                snapshot["nodePolicies"].pop("a")
            proposal = compile_changes([change("options", [{"primaryKey": "pk-a", "label": "普通审批"}])], snapshot)
            self.assertEqual(proposal["diagnostics"][0]["code"], expected, proposal)
            self.assertNotIn("actions", proposal)
