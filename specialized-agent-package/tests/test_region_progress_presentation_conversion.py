"""Source-derived AreaCascader/CustomProgress/PowerPoint public compiler behavior."""
from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change, host
import test_output_preview

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
AREA = load_compiler_module("components.definitions.AreaCascader")
POWER = load_compiler_module("components.definitions.PowerPoint")
COMMON_PANEL = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
}
SOURCE_PROPERTIES = {
    "AreaCascader": {**COMMON_PANEL, "placeholder": "placeholder", "allowClear": "清除按钮", "showSearch": "显示搜索", "multiple": "开启单选", "showCountry": "是否显示国家", "areaLevel": "类型选择", "defaultValue": "默认值", "relatedField": "选择关联表单字段", "functionFormula": "functionFormula", "multipleContentDisplay": "multipleContentDisplay"},
    "CustomProgress": {**COMMON_PANEL, "defaultValue": "defaultValue", "functionFormula": "函数公式", "relatedField": "选择关联表单字段"},
    "PowerPoint": {"label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字", "display": "显示", "titleHidden": "隐藏标题", "imageSource": "图片来源", "images": "图片添加(最多上传20张)", "transitionEffect": "切换动画", "autoplayMode": "轮播设置", "customInterval": "自定义轮播间隔", "lazyLoad": "图片懒加载", "uploadQuantityLimit": "uploadQuantityLimit", "singleImageUpload": "singleImageUpload", "displayMode": "displayMode", "functionFormula": "functionFormula"},
}
LABELS = {"AreaCascader": "国家地区", "CustomProgress": "进度条", "PowerPoint": "幻灯片"}


def fixture(component="AreaCascader"):
    context = host(component)
    props = {"label": LABELS[component], "name": "value", "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False}}
    props.update({
        "AreaCascader": {"multiple": True, "singleSelect": False, "showCountry": False, "areaLevel": "province_city_district"},
        "CustomProgress": {"defaultValue": 0},
        "PowerPoint": {"imageSource": "local", "images": [], "autoplayMode": "none", "customInterval": 2},
    }[component])
    context["currentSchema"]["fields"][0]["props"] = props
    context["currentSchema"]["fields"][0]["componentCategory"] = "helper" if component == "PowerPoint" else "field"
    context["nodePolicies"]["a"].update(canRead=True)
    for prop, definition in context["capabilities"]["components"][component]["properties"].items():
        schema = COMPONENTS.get_component_rules(component).intrinsic_schema(prop)
        definition.update(handlerId="test-only-scalar.v1", allowUnset=True)
        if schema:
            definition["valueSchema"] = schema
    if component == "AreaCascader":
        context["capabilities"]["components"][component]["properties"]["defaultValue"]["handlerId"] = "area-cascader-default.v1"
    if component == "PowerPoint":
        context["capabilities"]["components"][component]["properties"]["images"]["handlerId"] = "power-point-images.v1"
    return context


def compile_requests(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context if context is not None else fixture())


class RegionProgressPresentationTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_source_labels_complete_metadata_and_component_isolation(self):
        for component, expected in SOURCE_PROPERTIES.items():
            rules = COMPONENTS.get_component_rules(component)
            self.assertEqual(COMPONENTS.property_names(component), set(expected))
            context = fixture(component)
            before = deepcopy(context)
            metadata = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            for prop, label in expected.items():
                with self.subTest(component=component, prop=prop):
                    self.assertEqual(rules.canonical_property(label), prop)
                    self.assertEqual(metadata[prop]["label"], label)
            self.assertEqual(context, before)
        self.assertEqual(AREA.LEVEL_OPTIONS, (("province_city_district_street", "省或州/市/区/街道"), ("province_city_district", "省或州/市/区"), ("province_city", "省或州/市"), ("province", "省或州")))
        self.assertEqual(COMPONENTS.get_component_rules("PowerPoint").canonical_property("图片添加(最多选择20张)"), "images")
        self.assertEqual(POWER.TRANSITION_OPTIONS, (("fade", "淡入淡出"), ("slideHorizontal", "左右滑动"), ("slideVertical", "上下滑动"), ("cube3d", "方块"), ("flow3d", "3d流"), ("rotate3d", "3d旋转"), ("multi", "多图展示")))
        for prop in ("required", "edit", "disableManualEdit", "description", "size", "relatedField"):
            self.rejected(compile_requests([change(prop, True)], fixture("PowerPoint")), "UNSUPPORTED_PROPERTY")

    def test_complete_static_catalog_integrity_and_leaf_paths(self):
        catalog, children = AREA._catalog()
        rows = [(identity, parent, label) for identity, (parent, label) in catalog.items()]
        raw = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), "d663133e81396aa0c0b1ef83398d39ee3fc301fe20732addcb361771cdda23b1")
        expected_children = {}
        for identity, parent, _ in rows:
            expected_children.setdefault(parent, []).append(identity)
        self.assertEqual(children, expected_children)
        self.assertEqual(len(rows), 47458)
        self.assertEqual(len({row[0] for row in rows}), 47458)
        records = {identity: parent for identity, parent, _ in rows}
        orphans = {identity for identity, parent in records.items() if parent != "-1" and parent not in records}
        self.assertEqual(len(orphans), 52)
        cyclic = {identity for identity, parent in records.items() if identity == parent}
        self.assertEqual(len(cyclic), 6)
        for identity in records:
            if identity in orphans | cyclic:
                with self.assertRaises(load_compiler_module("components.validation").Rejected):
                    AREA._path(identity)
            else:
                self.assertEqual(AREA._path(identity)[-1], identity)
        context = fixture()
        context["currentSchema"]["fields"][0]["props"]["areaLevel"] = "province_city_district_street"
        action = self.ready(compile_requests([change("默认地区", "110101001")], context))[0]
        self.assertEqual(action["payload"]["value"], "110101001")

    def test_area_default_is_leaf_id_with_atomic_label_before_and_no_mutation(self):
        context = fixture()
        context["currentSchema"]["fields"][0]["props"]["defaultValueLabelSnapshot"] = []
        original = deepcopy(context)
        result = compile_requests([change("默认值", ["110101", "110102"])], context)
        action = self.ready(result)[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": {"defaultValueLabelSnapshot": []}})
        self.assertEqual(action["payload"]["value"], ["110101", "110102"])
        self.assertEqual(context, original)
        node = deepcopy(context["currentSchema"]["fields"][0])
        rules = COMPONENTS.get_component_rules("AreaCascader")
        rules.simulate(node, "defaultValue", {"exists": True, "value": action["payload"]["value"]})
        self.assertEqual(node["props"]["defaultValueLabelSnapshot"], [
            {"value": "110101", "label": "北京市 / 市辖区 / 东城区", "path": ["11", "1101", "110101"]},
            {"value": "110102", "label": "北京市 / 市辖区 / 西城区", "path": ["11", "1101", "110102"]},
        ])
        self.assertNotIn("defaultValueConfig", node["props"])
        self.assertNotIn("value", node)
        for invalid in ("invented", "-1", "11", "1101", 110101, True, {}, [["11", "1101", "110101"]], ["110101", "110101"]):
            self.rejected(compile_requests([change("默认值", invalid)], context))

    def test_area_final_candidate_order_dependency_and_mode_switch_safety(self):
        context = fixture()
        actions = self.ready(compile_requests([change("默认地区", "11"), change("类型选择", "province"), change("是否显示国家", True), change("开启单选", False)], context))
        self.assertEqual(set(actions[0]["dependsOn"]), {item["actionId"] for item in actions[1:]})
        item = change("类型选择", "province", selected=False)
        self.rejected(compile_requests([change("默认地区", "11"), item], context), "SELECTION_DEPENDENCY")
        context["currentSchema"]["fields"][0]["props"].update(defaultValue=["110101", "110102"], defaultValueLabelSnapshot=[{"value": "110101", "label": "旧", "path": ["11", "1101", "110101"]}])
        for prop, value in (("开启单选", False), ("是否显示国家", True), ("类型选择", "province")):
            self.rejected(compile_requests([change(prop, value)], context), "AREA_DEFAULT_CLEAR_REQUIRED")
        context = fixture()
        context["currentSchema"]["fields"][0]["props"]["multiple"] = False
        self.rejected(compile_requests([change("默认地区", ["110101", "110102"])], context), "INVALID_AREA_DEFAULT")
        context["currentSchema"]["fields"][0]["props"]["hasClear"] = True
        self.rejected(compile_requests([change("清除按钮", False)], context), "AREA_CLEAR_SHADOWED")

    def test_area_clear_reset_copy_query_and_stored_existence(self):
        context = fixture()
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(defaultValue="110101", defaultValueLabelSnapshot=[{"value": "110101", "label": "北京市 / 市辖区 / 东城区", "path": ["11", "1101", "110101"]}])
        for operation in ("clear", "reset"):
            action = self.ready(compile_requests([change("默认值", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
            self.assertIn("defaultValueLabelSnapshot", action["preconditions"]["before"]["value"])
        self.rejected(compile_requests([change("默认值", operation="unset")], context), "UNSET_UNSUPPORTED")
        source = deepcopy(context["currentSchema"]["fields"][0])
        source.update(id="b")
        source["props"].update(name="source", defaultValue="110102")
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        action = self.ready(compile_requests([change("默认值", operation="copy", source_node_id="b")], context))[0]
        self.assertEqual(action["payload"]["value"], "110102")
        self.assertIn("defaultValueLabelSnapshot", action["payload"]["sourceSnapshot"]["stored"]["value"])
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_requests([change("默认值", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认地区"}}
        result = compile_requests([query], context, "property_query")
        self.assertEqual(result["presentation"]["items"][0]["resolvedValue"], "110101")
        props.pop("defaultValue")
        props.pop("defaultValueLabelSnapshot")
        result = compile_requests([query], context, "property_query")
        self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": False})
        self.assertIsNone(result["presentation"]["items"][0]["resolvedValue"])

    def test_progress_numbers_zero_reset_and_shadowed_formula(self):
        context = fixture("CustomProgress")
        for value in (10.5, -1, 101):
            action = self.ready(compile_requests([change("默认进度", value)], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": 0})
        for value in (True, "10", None, float("nan"), float("inf"), {"mode": "custom", "value": 0}):
            self.rejected(compile_requests([change("默认进度", value)], context))
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = 10
        for operation in ("clear", "reset"):
            action = self.ready(compile_requests([change("默认进度", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
        for shadow in ({"functionFormula": {"formulaContent": "x"}}, {"defaultValueConfig": "formula"}):
            modified = deepcopy(context)
            modified["currentSchema"]["fields"][0]["props"].update(shadow)
            self.rejected(compile_requests([change("默认进度", 0)], modified), "PROGRESS_DEFAULT_SHADOWED")
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认进度"}}
        context["currentSchema"]["fields"][0]["props"].pop("defaultValue")
        self.rejected(compile_requests([query], context, "property_query"), "MISSING_RESOLVED_PROPERTY")
        context["resolvedProperties"] = {"a": {"defaultValue": {"stored": {"exists": False}, "resolvedValue": 0, "source": "default"}}}
        row = compile_requests([query], context, "property_query")["presentation"]["items"][0]
        self.assertEqual(row["stored"], {"exists": False})
        self.assertEqual(row["resolvedValue"], 0)
        for prop in ("min", "max", "monitoredFields", "monitoredType"):
            self.rejected(compile_requests([change(prop, 1)], context), "UNSUPPORTED_PROPERTY")

    def test_powerpoint_static_options_custom_dependency_and_invalid_candidate(self):
        context = fixture("PowerPoint")
        actions = self.ready(compile_requests([change("自定义轮播间隔", 1.5), change("轮播设置", "custom"), change("切换动画", "cube3d"), change("图片懒加载", True)], context))
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        self.rejected(compile_requests([change("自定义轮播间隔", 3)], context), "PROPERTY_CONDITION_UNMET")
        self.rejected(compile_requests([change("自定义轮播间隔", 3), change("轮播设置", "custom", selected=False)], context), "SELECTION_DEPENDENCY")
        for prop, values in {"自定义轮播间隔": [0, True, "2", float("inf")], "轮播设置": [3, "2", "auto"], "切换动画": ["horizontal", "3d", ""], "图片来源": ["url", "remote"], "图片懒加载": [1, "true"]}.items():
            for value in values:
                self.rejected(compile_requests([change(prop, value)], context))
        for value, _ in POWER.TRANSITION_OPTIONS:
            self.ready(compile_requests([change("切换动画", value)], context))
        context["currentSchema"]["fields"][0]["props"]["customInterval"] = 0
        self.rejected(compile_requests([change("轮播设置", "custom")], context), "INVALID_VALUE")

    def test_powerpoint_existing_local_images_keep_metadata_and_system_only_deletes(self):
        context = fixture("PowerPoint")
        props = context["currentSchema"]["fields"][0]["props"]
        props["images"] = [{"url": "https://files.example/a.png", "name": "甲", "uid": "real-a", "extra": {"keep": True}}, {"url": "https://files.example/b.png", "name": "乙", "uid": "real-b"}]
        before = deepcopy(context)
        value = [{"url": "https://files.example/b.png", "name": "新乙"}]
        action = self.ready(compile_requests([change("图片添加", value)], context))[0]
        node = deepcopy(context["currentSchema"]["fields"][0])
        COMPONENTS.get_component_rules("PowerPoint").simulate(node, "images", {"exists": True, "value": action["payload"]["value"]})
        self.assertEqual(node["props"]["images"], [{"url": "https://files.example/b.png", "name": "新乙", "uid": "real-b"}])
        self.assertEqual(context, before)
        for invalid in ([{"url": "https://new.example/x.png"}], [{"url": "https://files.example/a.png", "uid": "fake"}], [{"url": "https://files.example/a.png"}] * 2):
            self.rejected(compile_requests([change("图片添加", invalid)], context))
        source_action = self.ready(compile_requests([change("图片来源", "system")], context))[0]
        self.assertEqual(source_action["payload"]["value"], "system")
        self.assertEqual(props["images"], before["currentSchema"]["fields"][0]["props"]["images"])
        props["imageSource"] = "system"
        self.ready(compile_requests([change("图片添加(最多选择20张)", [{"url": "https://files.example/b.png"}])], context))
        for invalid in (value, [{"url": "https://files.example/b.png"}, {"url": "https://files.example/a.png"}]):
            self.rejected(compile_requests([change("图片添加", invalid)], context), "POWERPOINT_SYSTEM_EDIT_UNSUPPORTED")
        self.rejected(compile_requests([change("uploadQuantityLimit", 1)], context), "POWERPOINT_IMAGE_LIMIT")
        self.ready(compile_requests([change("uploadQuantityLimit", 1), change("图片添加", [{"url": "https://files.example/a.png"}])], context))

    def test_powerpoint_clear_reset_unset_copy_missing_runtime_source(self):
        context = fixture("PowerPoint")
        context["currentSchema"]["fields"][0]["props"]["images"] = ["https://files.example/a.png"]
        for operation in ("clear", "reset"):
            action = self.ready(compile_requests([change("图片添加", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
        self.rejected(compile_requests([change("图片添加", operation="unset")], context), "UNSET_UNSUPPORTED")
        self.rejected(compile_requests([change("图片添加", operation="copy", source_node_id="a")], context), "POWERPOINT_COPY_UNSUPPORTED")
        context["currentSchema"]["fields"][0]["props"].pop("images")
        context["currentSchema"]["fields"][0]["value"] = ["https://runtime.example/a.png"]
        self.rejected(compile_requests([change("图片添加", [{"url": "https://runtime.example/a.png"}])], context), "POWERPOINT_IMAGE_SOURCE_REQUIRED")
        for prop in ("displayMode", "singleImageUpload"):
            for operation in ("set", "reset", "unset", "copy"):
                self.rejected(compile_requests([change(prop, "stretch", operation, **({"source_node_id": "a"} if operation == "copy" else {}))], context), "POWERPOINT_PROPERTY_IGNORED")

    def test_deferred_interfaces_reject_all_operations_and_handler_schema_bypasses(self):
        for component, props, code in (("AreaCascader", ("relatedField", "functionFormula"), "AREA_CONFIGURATION_DEFERRED"), ("CustomProgress", ("relatedField", "函数公式"), "PROGRESS_CONFIGURATION_DEFERRED"), ("PowerPoint", ("functionFormula",), "POWERPOINT_CONFIGURATION_DEFERRED")):
            for prop in props:
                for operation in ("set", "clear", "unset", "reset", "copy"):
                    context = fixture(component)
                    item = change(prop, {"id": "fake"}, operation, **({"source_node_id": "a"} if operation == "copy" else {}))
                    self.rejected(compile_requests([item], context), code)
        for component, prop in (("AreaCascader", "defaultValue"), ("PowerPoint", "images")):
            for operation in ("set", "clear", "reset", "unset", "copy"):
                context = fixture(component)
                context["capabilities"]["components"][component]["properties"][prop]["handlerId"] = "scalar.v1"
                self.rejected(compile_requests([change(prop, None if component == "AreaCascader" else [], operation, **({"source_node_id": "a"} if operation == "copy" else {}))], context), "MISSING_COMPOUND_HANDLER")
            context = fixture(component)
            context["capabilities"]["components"][component]["properties"][prop]["valueSchema"] = {"type": "object"}
            self.rejected(compile_requests([change(prop, operation="reset")], context), "MISSING_COMPOUND_HANDLER")

    def test_host_schema_intersection_and_generic_action_deferral(self):
        context = fixture("PowerPoint")
        definition = context["capabilities"]["components"]["PowerPoint"]["properties"]["customInterval"]
        definition["valueSchema"] = {"type": "integer", "minimum": 2, "maximum": 5}
        self.rejected(compile_requests([change("轮播设置", "custom"), change("自定义轮播间隔", 1.5)], context))
        context["capabilities"]["components"]["PowerPoint"]["properties"]["images"]["valueSchema"]["maxItems"] = 5
        self.assertEqual(compile_requests([change("图片添加", [])], context)["status"], "no_change")
        for component in SOURCE_PROPERTIES:
            context = fixture(component)
            context["capabilities"]["actions"] = ["form.set_formula", "form.upsert_linkage", "form.update_component", "form.add_component"]
            context["capabilities"]["supportedActionVersions"] = ["1.0", "form_change_actions.v1"]
            context["capabilities"]["components"][component]["writableProps"] = ["functionFormula", "defaultValue", "images", "name"]
            for capability, payload in (("form.set_formula", {"nodeId": "a", "formula": {"formulaContent": "manual"}}), ("form.upsert_linkage", {"nodeId": "a", "linkage": {"formulaContent": "manual"}}), ("form.update_component", {"nodeId": "a", "changes": {"functionFormula": {"formulaContent": "manual"}}})):
                result = compile_items([{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "request_intent": "other"}}, {"capability": capability, "slots": {"payload": payload}}], context)
                self.rejected(result)

    def test_generic_formula_linkage_target_aliases_cannot_bypass_deferral(self):
        for component in SOURCE_PROPERTIES:
            for action in ("form.set_formula", "form.upsert_linkage"):
                for selector in ({"nodeId": "a"}, {"fieldId": "a"}, {"useSelection": True}, {"targetFieldId": "a"}, {"fieldRef": "a"}):
                    with self.subTest(component=component, action=action, selector=selector):
                        context = fixture(component)
                        context["capabilities"]["actions"] = [action]
                        context["capabilities"]["supportedActionVersions"] = ["form_change_actions.v1"]
                        payload = {**selector, "formula": {"formulaContent": "manual"}} if action == "form.set_formula" else {**selector, "linkage": {"source": "manual"}}
                        result = compile_items([{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "request_intent": "other"}}, {"capability": action, "slots": {"payload": payload}}], context)
                        self.rejected(result, "CONFIGURATION_DEFERRED")

    def test_knowledge_mode_permissions_names_identity_nochange_and_no_partial_draft(self):
        for component, label in LABELS.items():
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context = fixture(component)
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                context["nodePolicies"]["a"]["canRead"] = False
                result = compile_requests([{"capability": "form.component.describe", "slots": {"component_name": label}}], context, "component_description")
                self.assertEqual(result["status"], "no_change", result)
                for prop, field_label in SOURCE_PROPERTIES[component].items():
                    self.assertIn(field_label, result["summary"])
                    self.assertIn(f"`{prop}`", result["summary"])
                if (device, layout) != ("pc", "flow"):
                    self.rejected(compile_requests([change("字段标题", "新标题")], context))
            context = fixture(component)
            self.assertEqual(compile_requests([change("字段标题", label)], context)["status"], "no_change")
            for identity in ("name", "id", "identifiers", "数据库字段名称"):
                self.rejected(compile_requests([change(identity, "changed")], context), "FORBIDDEN_PROPERTY")
            self.rejected(compile_requests([change("字段标题", "新标题"), change("unknown", True)], context), "UNSUPPORTED_PROPERTY")
            context["nodePolicies"]["a"]["writable"] = False
            self.rejected(compile_requests([change("字段标题", "新标题")], context), "NODE_READ_ONLY")
            context = fixture(component)
            context["capabilities"]["components"][component]["properties"]["label"]["supported"] = False
            self.rejected(compile_requests([change("字段标题", "新标题")], context), "UNSUPPORTED_PROPERTY")
            context = fixture(component)
            context["capabilities"]["components"][component].pop("properties")
            self.rejected(compile_requests([change("字段标题", "新标题")], context), "MISSING_PROPERTY_CATALOG")


class RegionProgressPresentationPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_original_request_model_metadata_and_single_output(self):
        context = SimpleNamespace(inputs="把幻灯片设为自定义轮播，每1.5秒切换，启用图片懒加载", context=fixture("PowerPoint"), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))
        async def generate(**kwargs):
            self.assertEqual(kwargs["input_data"]["user_input"], "把幻灯片设为自定义轮播，每1.5秒切换，启用图片懒加载")
            definitions = kwargs["input_data"]["host_context"]["capabilities"]["components"]["PowerPoint"]["properties"]
            self.assertEqual(definitions["customInterval"]["label"], "自定义轮播间隔")
            self.assertEqual(definitions["autoplayMode"]["options"], [{"value": value, "label": label} for value, label in POWER.AUTOPLAY_OPTIONS])
            return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("轮播设置", "custom"), change("自定义轮播间隔", 1.5), change("图片懒加载", True)]}, None)
        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        prepared = await self.agent.prepare_form_requirement(context)
        context.inputs = prepared["output"]
        confirmed = await self.agent.collect_guidance(context)
        context.inputs = confirmed["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        self.assertEqual(set(result["output"]), {"form_proposal"})
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        context.clarification.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
