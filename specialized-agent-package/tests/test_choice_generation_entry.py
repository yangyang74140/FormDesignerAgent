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

    async def test_complete_radio_batch_survives_sdk_gate_and_confirmation_pipeline(self):
        snapshot = group_host()
        props = snapshot["currentSchema"]["fields"][0]["props"]
        props["label"] = "测试单选框"
        options = props["options"]["dataSource"]
        options.append({"primaryKey": "pk-third", "value": "business-third", "label": "保留第三项",
                        "activeKey": False, "disabled": True, "associateDirectory": "keep-directory"})
        patches = [{"primaryKey": option["primaryKey"], "disabled": False,
                    "color": "#1677FF" if index == 0 else "#52C41A",
                    **({"label": ["普通审批", "加急审批"][index]} if index < 2 else {})}
                   for index, option in enumerate(options)]
        items = [change(prop, value) for prop, value in (
            ("字段标题", "审批类型"), ("自定义标题", True), ("自定义标题文字", "请选择审批类型"),
            ("描述信息", "请选择一项审批类型，默认选择普通审批。"), ("描述显示方式", "text"),
            ("必填", True), ("提示内容（必填）", "请选择审批类型"), ("编辑", True), ("显示", True),
            ("禁止手工编辑", False), ("隐藏标题", False), ("只读显示", True), ("文字对齐方式", "right"),
            ("字段标题位置", "left"), ("组件尺寸", "large"), ("排列方向", "vertical"),
            ("自定义选项", patches), ("默认值", options[0]["value"]), ("颜色", True),
        )]
        for item in items:
            item["slots"].pop("node_id")
            item["slots"]["node_label"] = "测试单选框"
        original = deepcopy(snapshot)
        context = self.context(snapshot, items)
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        context.inputs = (await self.agent.prepare_confirmed_requirement(context))["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 19)
        actions = {action["payload"]["property"]: action for action in proposal["actions"]}
        self.assertEqual({a["payload"]["nodeId"] for a in actions.values()}, {"a"})
        self.assertEqual(actions["options"]["payload"]["value"], patches)
        self.assertEqual(actions["options"]["preconditions"]["before"]["value"], props["options"])
        self.assertEqual(actions["defaultValue"]["payload"]["value"], "red")
        for child, parent in (("customTitle", "enableCustomTitle"), ("requiredMessage", "required"),
                              ("defaultValue", "options"), ("enableColor", "options")):
            self.assertEqual(actions[child]["dependsOn"], [actions[parent]["actionId"]])
        rules = COMPONENTS.get_component_rules("Radio.Group")
        candidate = deepcopy(snapshot["currentSchema"]["fields"][0])
        for action in proposal["actions"]:
            payload = action["payload"]
            rules.simulate(candidate, payload["property"], {"exists": True, "value": payload["value"]})
        after_options = candidate["props"]["options"]
        self.assertEqual(after_options["relatedParentField"], props["options"]["relatedParentField"])
        self.assertEqual(after_options["nextValueSeed"], props["options"]["nextValueSeed"])
        self.assertEqual([o["value"] for o in after_options["dataSource"]], [o["value"] for o in options])
        self.assertEqual(after_options["dataSource"][2]["label"], "保留第三项")
        self.assertEqual(after_options["dataSource"][2]["associateDirectory"], "keep-directory")
        self.assertTrue(all(o["disabled"] is False for o in after_options["dataSource"]))
        self.assertEqual([o["color"] for o in after_options["dataSource"]], ["#1677FF", "#52C41A", "#52C41A"])
        self.assertTrue(after_options["isColor"])
        self.assertTrue(candidate["props"]["enableColor"])
        self.assertEqual([o["activeKey"] for o in after_options["dataSource"]], [True, False, False])
        self.assertEqual(snapshot, original)
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    async def test_all_four_choice_families_allow_only_real_existing_patch_identity(self):
        for component in ("Radio.Group", "CheckboxGroup", "SelectSingle", "SelectMulti"):
            snapshot = group_host(component) if component in {"Radio.Group", "CheckboxGroup"} else option_context(component)
            context = self.context(snapshot, [change("options", [{"primaryKey": "pk-a", "label": "普通审批"}])])
            proposal = (await self.agent.generate_form_proposal(context))["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "ready", proposal)
            context = self.context(snapshot, [change("options", [{"primaryKey": "invented", "label": "普通审批"}])])
            proposal = (await self.agent.generate_form_proposal(context))["output"]["form_proposal"]
            self.assertEqual(proposal["diagnostics"][0]["code"], "INVALID_OPTIONS", proposal)
            self.assertNotIn("actions", proposal)

    def test_bad_patch_reports_property_path_and_keys_not_missing_snapshot(self):
        for patch, missing, extra in (({"label": "普通审批"}, "primaryKey", None),
                                      ({"primaryKey": "pk-a", "label": "普通审批", "value": "PRIVATE_BUSINESS_VALUE"}, None, "value")):
            proposal = compile_changes([change("options", [patch])], group_host())
            self.assertEqual(proposal["status"], "unsupported", proposal)
            diagnostic = proposal["diagnostics"][0]
            if extra:
                self.assertEqual(diagnostic["code"], "OPTION_IDENTITY_CHANGED")
                self.assertIn("option-patches.v2", diagnostic["message"])
            else:
                self.assertEqual(diagnostic["code"], "INVALID_VALUE")
                for token in ("Radio.Group", "自定义选项", "options", "$[0]", missing):
                    self.assertIn(token, diagnostic["message"])
                self.assertIn("缺少必需字段", diagnostic["message"])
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

    async def test_new_option_identity_stays_rejected_after_sdk_gate(self):
        from test_component_creation import context_for, field_for
        snapshot = context_for("Radio.Group")
        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {"request_intent": "form_creation", "result_kind": "form_fields", "mode": "replace_empty_form"}},
            {"capability": "form.field.define", "slots": field_for("Radio.Group", options=[
                {"label": "普通审批", "value": "business-a", "primaryKey": "invented"},
            ])},
        ]}
        context = SimpleNamespace(inputs="生成表单", context=snapshot, event_publisher=AsyncMock())

        async def generate(**kwargs):
            assert_allowed_fields(self, ir, set(kwargs["forbidden_fields"]))
            return kwargs["compiler"](ir, context)

        context.native_capability = SimpleNamespace(generate=generate)
        proposal = (await self.agent.generate_form_proposal(context))["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
