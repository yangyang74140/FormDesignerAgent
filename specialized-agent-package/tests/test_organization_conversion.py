"""Source-derived organization panel expectations, with synthetic host authorization."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_output_preview
from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable, blank_context, compile_fields
from test_form_proposal import compile_items
from test_properties import change

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
REGISTRY = load_compiler_module("components.registry")
DEFINITIONS = {name: load_compiler_module("components.definitions." + name) for name in (
    "PersonSelect", "DepartmentSelect", "CorrespondenceUnit")}
LABELS = {"PersonSelect": "人员选择", "DepartmentSelect": "部门选择", "CorrespondenceUnit": "收发文单位"}
# sharedProperties.ts before device/layout filtering, excluding protected name.
COMMON_SOURCE = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
}
SOURCE = {
    "PersonSelect": {**COMMON_SOURCE, "placeholder": "占位提示", "multiple": "开启单选",
        "multipleContentDisplay": "多选内容显示", "allowClear": "清除按钮", "enableAuditGroupOrigin": "审计数据源",
        "defaultValue": "默认值", "personScope": "人员指定范围", "relatedField": "选择关联表单字段", "functionFormula": "functionFormula"},
    "DepartmentSelect": {**COMMON_SOURCE, "placeholder": "占位提示", "multiple": "开启单选",
        "multipleContentDisplay": "多选显示方式", "allowClear": "清除按钮", "defaultValue": "默认值",
        "departmentSelectRange": "部门选择范围", "relatedField": "选择关联表单字段", "functionFormula": "functionFormula"},
    "CorrespondenceUnit": {**COMMON_SOURCE, "placeholder": "占位提示", "multiple": "开启单选",
        "multipleContentDisplay": "多选内容显示", "enableAdd": "开启新增", "enableDefaultValue": "默认值",
        "defaultValue": "默认单位（默认值）", "treeExpandLevelMode": "树形列表最大级数",
        "enableDataHyperlink": "数据超链接", "functionFormula": "functionFormula"},
}
DEFERRED = {
    "PersonSelect": ("defaultValue", "personScope", "relatedField", "functionFormula"),
    "DepartmentSelect": ("defaultValue", "defaultValueSetting", "departmentSelectRange", "relatedField", "functionFormula"),
    "CorrespondenceUnit": ("defaultValue", "enableDefaultValue", "functionFormula"),
}


def fixture(component="PersonSelect"):
    rules = REGISTRY._compose(DEFINITIONS[component])
    definitions = {prop: {"operations": ["set", "clear", "unset", "reset", "copy", "query"],
        "handlerId": "test-only.organization.v1", "allowUnset": True,
        **({"valueSchema": rules.intrinsic_schema(prop)} if rules.intrinsic_schema(prop) else {"valueSchema": {"type": "object", "properties": {}, "additionalProperties": False}})} for prop in SOURCE[component]}
    return {
        "target": {"schemaId": "organizations", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "props": {
            "label": LABELS[component], "name": "org", "multiple": True,
            "defaultValue": [], "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False},
        }}]}, "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "test-only.organization.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"],
            "components": {component: {"properties": definitions}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def run(items, context, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context)


class OrganizationModuleTests(unittest.TestCase):
    def test_source_names_and_intrinsic_composition(self):
        for component, names in SOURCE.items():
            rules = REGISTRY._compose(DEFINITIONS[component])
            self.assertEqual(set(rules.properties), set(names))
            for prop, label in names.items():
                self.assertEqual(rules.property_metadata(prop)["label"], label)
                self.assertEqual(rules.canonical_property(label), prop)
            self.assertEqual(rules.property_metadata("multiple")["options"], [
                {"value": False, "label": "开启单选"}, {"value": True, "label": "关闭单选（多选）"}])
            self.assertEqual(rules.property_metadata("multipleContentDisplay")["options"], [
                {"value": "wrap", "label": "换行显示"}, {"value": "space", "label": "空格分隔显示"}])
            self.assertEqual(rules.property_metadata("readOnlyDisplay")["options"], [
                {"value": False, "label": "显示输入框"}, {"value": True, "label": "显示文本"}])
            for prop in ("name", "orgType", "value", "monitoredFields", "monitoredType", "treeExpandLevel"):
                self.assertNotIn(prop, rules.properties)
        self.assertNotIn("relatedField", REGISTRY._compose(DEFINITIONS["CorrespondenceUnit"]).properties)


@unittest.skipUnless(all(name in COMPONENTS.PROPERTY_COMPONENTS for name in LABELS), "Main-agent registry integration pending")
class OrganizationCompilerTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_personnel_creation_preserves_identity_and_only_authorized_basic_props(self):
        context = blank_context()
        context["capabilities"]["components"]["PersonSelect"] = {
            "create": {"devices": ["pc", "mobile"], "layouts": ["flow"],
                       "writableProps": ["label", "name", "required", "placeholder", "personScope", "defaultValue"]}}
        field = {"client_ref": "approver", "name": "approver", "label": "审批人",
                 "component_name": "人员类型", "required": True, "placeholder": "请选择审批人"}
        before = deepcopy(context)
        result = compile_fields([field], context)
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result)
        payload = result["actions"][0]["payload"]
        self.assertEqual(payload["componentName"], "PersonSelect")
        self.assertEqual(payload["props"], {"label": "审批人", "name": "approver",
                                           "required": True, "placeholder": "请选择审批人"})
        self.assertEqual(context, before)
        metadata = load_compiler_module("field_clarification")
        self.assertIn("PersonSelect", metadata.available_components(context))
        self.assertEqual(metadata._parse("component_name", "人员类型", ["PersonSelect"]), "PersonSelect")
        self.assertNotIn("defaultValue", MODEL.model_host_context(context)["capabilities"]["components"]["PersonSelect"]["create"]["writableProps"])
        for mutation in ("disabled", "empty", "missing_name", "wrong_device", "wrong_layout", "missing_catalog"):
            blocked = deepcopy(context)
            declaration = blocked["capabilities"]["components"]["PersonSelect"]["create"]
            if mutation == "disabled":
                declaration["supported"] = False
            elif mutation == "empty":
                declaration["writableProps"] = []
            elif mutation == "missing_name":
                declaration["writableProps"] = ["label", "required", "placeholder"]
            elif mutation == "wrong_device":
                declaration["devices"] = ["mobile"]
            elif mutation == "wrong_layout":
                blocked["canvas"]["layoutMode"] = "grid"
            else:
                del blocked["capabilities"]["components"]["PersonSelect"]
            with self.subTest(mutation=mutation):
                self.rejected(compile_fields([field], blocked))
                self.assertNotIn("PersonSelect", metadata.available_components(blocked))

    def test_raw_personnel_creation_cannot_bypass_deferred_configuration(self):
        context = blank_context()
        context["canvas"]["isBlank"] = False
        context["capabilities"]["components"]["PersonSelect"] = {"create": {"writableProps": [
            "label", "name", "personScope", "defaultValue", "multiple", "functionFormula"]}}
        for key, value in (("personScope", {}), ("defaultValue", []), ("multiple", False),
                           ("functionFormula", "unregistered")):
            items = [{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "mode": "append"}},
                     {"capability": "form.add_component", "slots": {"payload": {
                         "clientRef": "approver", "componentName": "PersonSelect",
                         "props": {"label": "审批人", "name": "approver", key: value}, "target": {"kind": "root"}}}}]
            with self.subTest(property=key):
                result = compile_items(items, context)
                if key == "multiple":
                    self.assertEqual(result["status"], "ready", result)
                    self.assertIs(result["actions"][0]["payload"]["props"]["multiple"], False)
                else:
                    self.rejected(result, "UNSUPPORTED_PROPERTY")

    def test_public_static_configuration_and_no_snapshot_mutation(self):
        for component in LABELS:
            context = fixture(component)
            before = deepcopy(context)
            actions = self.ready(run([change("占位提示", "选择对象"), change("开启单选", False)], context))
            self.assertEqual([a["payload"]["property"] for a in actions], ["placeholder", "multiple"])
            self.assertIs(actions[1]["payload"]["value"], False)
            self.assertEqual(context, before)
            for source_field_id in ("stored-organization", 7):
                saved = deepcopy(context)
                saved["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
                self.rejected(run([change("开启单选", False)], saved), "SAVED_PROPERTY_LOCKED")
            legacy = deepcopy(context)
            legacy["nodePolicies"]["a"].update(saved=True, disabledName=True)
            self.ready(run([change("开启单选", False)], legacy))
            for value in (1, "false", None):
                self.rejected(run([change("开启单选", value)], context), "INVALID_VALUE")
            self.rejected(run([change("数据库字段名称", "other")], context), "FORBIDDEN_PROPERTY")
            self.rejected(run([change("multiple", operation="unset")], context), "UNSET_UNSUPPORTED")
            self.rejected(run([change("multiple", operation="clear")], context), "CLEAR_UNSUPPORTED")

    def test_single_selection_conflicts_and_final_dependencies(self):
        for component in LABELS:
            context = fixture(component)
            context["currentSchema"]["fields"][0]["props"]["defaultValue"] = ["real1", "real2"]
            self.rejected(run([change("multiple", False)], context), "ORGANIZATION_SINGLE_VALUE_CONFLICT")
            context["currentSchema"]["fields"][0]["props"]["defaultValue"] = []
            context["currentSchema"]["fields"][0]["value"] = ["real1", "real2"]
            self.rejected(run([change("multiple", False)], context), "ORGANIZATION_SINGLE_VALUE_CONFLICT")
            context["currentSchema"]["fields"][0].pop("value")
            self.rejected(run([change("multiple", False), change("multipleContentDisplay", "wrap")], context), "PROPERTY_CONDITION_UNMET")
            context["currentSchema"]["fields"][0]["props"]["multiple"] = False
            actions = self.ready(run([change("multiple", True), change("multipleContentDisplay", "wrap")], context))
            self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
            self.rejected(run([change("multiple", True, selected=False), change("multipleContentDisplay", "wrap")], context), "SELECTION_DEPENDENCY")
            self.rejected(run([change("multipleContentDisplay", "unknown")], fixture(component)), "INVALID_VALUE")
        context = fixture("DepartmentSelect")
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = '["real1","real2"]'
        self.rejected(run([change("multiple", False)], context), "ORGANIZATION_SINGLE_VALUE_CONFLICT")

    def test_deferred_all_operations_even_host_expands_permissions(self):
        for component, props in DEFERRED.items():
            for prop in props:
                for op in ("set", "clear", "unset", "reset", "copy"):
                    context = fixture(component)
                    source = deepcopy(context["currentSchema"]["fields"][0])
                    source["id"] = "b"
                    source["props"]["name"] = "source"
                    context["currentSchema"]["fields"].append(source)
                    context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
                    self.rejected(run([change(prop, {}, op, **({"source_node_id": "b"} if op == "copy" else {}))], context), "ORGANIZATION_CONFIGURATION_DEFERRED")

    def test_unit_tree_atomic_zero_reset_handler_and_before(self):
        context = fixture("CorrespondenceUnit")
        node = context["currentSchema"]["fields"][0]
        node["props"].update(treeExpandLevelMode="custom", treeExpandLevel=5)
        rules = COMPONENTS.get_component_rules("CorrespondenceUnit")
        action = self.ready(run([change("树形列表最大级数", {"mode": "custom", "level": 0})], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": {"mode": "custom", "level": 5}})
        candidate = deepcopy(node)
        rules.simulate(candidate, "treeExpandLevelMode", {"exists": True, "value": action["payload"]["value"]})
        self.assertEqual((candidate["props"]["treeExpandLevelMode"], candidate["props"]["treeExpandLevel"]), ("custom", 0))
        for op in ("clear", "reset"):
            action = self.ready(run([change("树形列表最大级数", operation=op)], context))[0]
            self.assertNotIn("value", action["payload"])
            after = rules.after(node, "treeExpandLevelMode", op, {}, context["capabilities"]["components"]["CorrespondenceUnit"]["properties"]["treeExpandLevelMode"])
            self.assertEqual(after["value"], {"mode": "system", "level": 2})
        self.ready(run([change("树形列表最大级数", {"mode": "system"})], context))
        for value in ({"mode": "custom"}, {"mode": "custom", "level": -1}, {"mode": "custom", "level": 1.5}, {"mode": "system", "level": 3}, {"mode": "custom", "level": True}, "custom"):
            self.rejected(run([change("树形列表最大级数", value)], context))
        self.rejected(run([change("treeExpandLevel", 0)], context), "UNSUPPORTED_PROPERTY")
        definitions = context["capabilities"]["components"]["CorrespondenceUnit"]["properties"]
        for op in ("set", "clear", "reset"):
            invalid = deepcopy(context)
            invalid["capabilities"]["components"]["CorrespondenceUnit"]["properties"]["treeExpandLevelMode"]["handlerId"] = "scalar.v1"
            self.rejected(run([change("树形列表最大级数", {"mode": "system"}, op)], invalid), "MISSING_COMPOUND_HANDLER")
        self.assertEqual(definitions["treeExpandLevelMode"]["handlerId"], "test-only.organization.v1")

    def test_defaults_copy_query_and_host_gates(self):
        for component in LABELS:
            context = fixture(component)
            source = deepcopy(context["currentSchema"]["fields"][0])
            source.update(id="b")
            source["props"].update(name="source", placeholder="真实来源")
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            action = self.ready(run([change("placeholder", operation="copy", source_node_id="b")], context))[0]
            self.assertEqual(action["payload"]["value"], "真实来源")
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(run([change("placeholder", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")
            result = run([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "multiple"}}], context, "property_query")
            self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": True, "value": True})
            context["capabilities"]["components"][component].pop("properties")
            self.rejected(run([change("字段标题", "新")], context), "MISSING_PROPERTY_CATALOG")
        context = fixture("CorrespondenceUnit")
        self.assertEqual(COMPONENTS.get_component_rules("CorrespondenceUnit").default("readOnlyDisplay"), (True, True))
        self.ready(run([change("只读显示", False), change("开启新增", False), change("数据超链接", False)], context))
        self.ready(run([change("只读显示", True), change("审计数据源", True)], fixture()))

    def test_historical_missing_defaults_are_distinct_from_new_templates(self):
        for component in LABELS:
            context = fixture(component)
            context["currentSchema"]["fields"][0]["props"].pop("multiple")
            result = run([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "multiple"}}], context, "property_query")
            self.assertEqual(result["status"], "ready", result)
            row = result["presentation"]["items"][0]
            self.assertEqual(row["stored"], {"exists": False})
            self.assertIs(row["resolvedValue"], component == "CorrespondenceUnit")
        for component, prop in (("PersonSelect", "multipleContentDisplay"), ("CorrespondenceUnit", "readOnlyDisplay")):
            context = fixture(component)
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": prop}}
            self.rejected(run([query], context, "property_query"), "MISSING_RESOLVED_PROPERTY")
            context["resolvedProperties"] = {"a": {prop: {"stored": {"exists": False}, "resolvedValue": "space" if prop == "multipleContentDisplay" else False, "source": "default"}}}
            self.assertEqual(run([query], context, "property_query")["status"], "ready")

    def test_raw_formula_cannot_bypass_deferred_configuration(self):
        for component, label in LABELS.items():
            for target in ({"nodeId": "a"}, {"fieldId": "a"}, {"targetFieldId": "a"}, {"useSelection": True}):
                with self.subTest(component=component, target=target):
                    context = fixture(component)
                    context["capabilities"]["actions"] = ["form.set_formula"]
                    result = run([{"capability": "form.set_formula", "slots": {"payload": {
                        **target, "formula": {"formulaContent": "manual"}}}}], context, "form_actions")
                    self.rejected(result, "CONFIGURATION_DEFERRED")
                    self.assertIn("接口", result["summary"])
                    self.assertIn(label, result["summary"])

    def test_raw_linkage_cannot_bypass_directory_configuration(self):
        for component, label in LABELS.items():
            for target in ({"nodeId": "a"}, {"fieldId": "a"}, {"targetFieldId": "a"}, {"useSelection": True}):
                with self.subTest(component=component, target=target):
                    context = fixture(component)
                    context["capabilities"]["actions"] = ["form.upsert_linkage"]
                    context["capabilities"]["dataSources"] = {"test-only.organization-directory": {}}
                    result = run([{"capability": "form.upsert_linkage", "slots": {"payload": {
                        **target, "dataSourceId": "test-only.organization-directory"}}}], context, "form_actions")
                    self.rejected(result, "CONFIGURATION_DEFERRED")
                    self.assertIn("接口", result["summary"])
                    self.assertIn(label, result["summary"])

    def test_query_compound_storage_and_partial_existence(self):
        context = fixture("DepartmentSelect")
        node = context["currentSchema"]["fields"][0]
        node["props"]["defaultValueSetting"] = {"type": "1", "list": []}
        result = run([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "默认值"}}], context, "property_query")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["items"][0]["stored"]["value"], {
            "defaultValueSetting": {"type": "1", "list": []}, "defaultValue": []})
        context = fixture("CorrespondenceUnit")
        node = context["currentSchema"]["fields"][0]
        node["props"]["treeExpandLevel"] = 0
        rules = COMPONENTS.get_component_rules("CorrespondenceUnit")
        snapshot = rules.snapshot(node, "treeExpandLevelMode")
        self.assertEqual(snapshot, {"exists": True, "value": {"level": 0}})
        snapshot["value"]["level"] = 9
        self.assertEqual(node["props"]["treeExpandLevel"], 0)
        action = self.ready(run([change("树形列表最大级数", {"mode": "custom", "level": 0})], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": {"level": 0}})
        query = run([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "树形列表最大级数"}}], context, "property_query")
        self.assertEqual(query["presentation"]["items"][0]["resolvedValue"], {"mode": "system", "level": 2})
        self.assertEqual(query["presentation"]["items"][0]["stored"], {"exists": True, "value": {"level": 0}})
        node["props"].update(treeExpandLevelMode="system", treeExpandLevel=2)
        self.assertEqual(run([change("树形列表最大级数", {"mode": "system"})], context)["status"], "no_change")

    def test_batch_rejects_partial_success_and_missing_compound_handler(self):
        context = fixture()
        self.rejected(run([change("字段标题", "新"), change("人员指定范围", {})], context), "ORGANIZATION_CONFIGURATION_DEFERRED")
        context = fixture("CorrespondenceUnit")
        for missing in ("handlerId", "valueSchema"):
            invalid = deepcopy(context)
            invalid["capabilities"]["components"]["CorrespondenceUnit"]["properties"]["treeExpandLevelMode"].pop(missing)
            for op in ("set", "clear", "reset"):
                self.rejected(run([change("树形列表最大级数", {"mode": "system"}, op)], invalid), "MISSING_COMPOUND_HANDLER")

    def test_knowledge_model_names_modes_and_generation_boundaries(self):
        for component, label in LABELS.items():
            context = fixture(component)
            before = deepcopy(context)
            metadata = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            for prop, standard in SOURCE[component].items():
                self.assertEqual(metadata[prop]["label"], standard)
            self.assertEqual(context, before)
            for device, layout in (("pc", "flow"), ("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                context["nodePolicies"]["a"]["canRead"] = False
                result = run([{"capability": "form.component.describe", "slots": {"component_name": label}}], context, "component_description")
                self.assertEqual(result["status"], "no_change", result)
                for prop in SOURCE[component]:
                    self.assertIn("`" + prop + "`", result["summary"])
                self.assertIn("暂缓", result["summary"])
                if (device, layout) != ("pc", "flow"):
                    self.rejected(run([change("字段标题", "新")], context))
            self.assertNotIn(component, COMPONENTS.FLOW_COMPONENTS)
            self.rejected(run([change("orgType", "invented")], fixture(component)), "UNSUPPORTED_PROPERTY")
        self.assertEqual(len(COMPONENTS.FLOW_COMPONENTS), 10)


@unittest.skipUnless(all(name in COMPONENTS.PROPERTY_COMPONENTS for name in LABELS), "Main-agent registry integration pending")
class OrganizationPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_add_approver_uses_personnel_component_without_business_clarification(self):
        host = blank_context()
        host["canvas"]["isBlank"] = False
        host["currentSchema"]["fields"] = [{"id": "existing", "componentName": "Input",
                                             "props": {"label": "姓名", "name": "name"}}]
        host["capabilities"]["components"]["PersonSelect"] = {
            "create": {"writableProps": ["label", "name", "required", "placeholder"]}}
        context = SimpleNamespace(inputs="新增审批人，组件类型为人员类型", context=host,
                                  event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))
        async def generate(**kwargs):
            capabilities = load_compiler_module("proposal").proposal_capabilities(host)
            field = next(item for item in capabilities if item["capability"] == "form.field.define")
            self.assertIn("PersonSelect", field["slots_schema"]["properties"]["component_name"]["enum"])
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {"result_kind": "form_fields", "mode": "append",
                                                           "request_intent": "field_change"}},
                {"capability": "form.field.define", "slots": {"client_ref": "approver", "name": "approver",
                    "label": "审批人", "component_name": "PersonSelect"}},
            ]}, None)
        context.native_capability = SimpleNamespace(generate=generate)
        result = await self.agent.generate_form_proposal(context)
        self.assertEqual(set(result["output"]), {"form_proposal"})
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        assert_action_draft(self, proposal, "shared.form-change-confirm")
        self.assertEqual(proposal["actions"][0]["payload"]["componentName"], "PersonSelect")
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "审批人")
        self.assertEqual(proposal["actions"][0]["payload"]["target"], {"kind": "root", "index": 1})
        context.clarification.request.assert_not_awaited()
        self.assertEqual([node["id"] for node in host["currentSchema"]["fields"]], ["existing"])

    async def test_native_input_receives_standard_names_and_unique_output(self):
        context = SimpleNamespace(inputs="人员选择关闭单选并换行显示", context=fixture(), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))
        async def generate(**kwargs):
            self.assertEqual(kwargs["input_data"]["user_input"], context.inputs)
            names = kwargs["input_data"]["host_context"]["capabilities"]["components"]["PersonSelect"]["properties"]
            self.assertEqual(names["multiple"]["label"], "开启单选")
            self.assertEqual(names["multipleContentDisplay"]["options"], [{"value": "wrap", "label": "换行显示"}, {"value": "space", "label": "空格分隔显示"}])
            return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("multipleContentDisplay", "wrap")]}, None)
        context.native_capability = SimpleNamespace(generate=generate)
        result = await self.agent.generate_form_proposal(context)
        self.assertEqual(set(result["output"]), {"form_proposal"})
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["property"], "multipleContentDisplay")


if __name__ == "__main__":
    unittest.main()
