"""Independent source inventory and public compiler tests for five advanced fields."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import assert_action_draft, assert_non_executable
from test_form_proposal import compile_items
from test_properties import change
import test_output_preview

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
LABELS = {"AssociateProcess": "关联流程", "AssociateForm": "关联表单", "AssociateDocument": "关联文档", "AssociateData": "关联数据", "ProjectId": "项目ID"}
# Actual sharedProperties.ts subset, with each advanced meta's independent additions.
COMMON = {"label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字", "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填", "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示", "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示", "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸"}
ASSOCIATION_COMMON = {"multiple": "开启单选", "multipleContentDisplay": "多选内容显示", "enableCreate": "开启新增", "enableDataHyperlink": "数据超链接", "enableDefaultValue": "默认值", "defaultValue": "默认值内容（默认值）"}
SOURCE = {
    "AssociateProcess": {**COMMON, **ASSOCIATION_COMMON, "associateProcess": "关联流程", "relatedField": "选择关联表单字段", "displayColumnConfig": "显示列设置", "sortConfig": "排序设置", "dataFilterConfig": "数据过滤", "align": "内容对齐方式"},
    "AssociateForm": {**COMMON, **ASSOCIATION_COMMON, "associateForm": "关联表单", "titleBar": "标题栏", "displayColumnConfig": "显示列设置", "sortConfig": "排序设置", "dataFilterConfig": "数据过滤", "relatedField": "选择关联表单字段", "modalProps": "新建弹框显示设置"},
    "AssociateDocument": {**COMMON, **{key: value for key, value in ASSOCIATION_COMMON.items() if key not in {"multiple", "enableCreate"}}, "single": "开启单选", "enableAdd": "开启新增", "relatedField": "选择关联表单字段", "defaultFolderWhenAdd": "新增时默认文件夹"},
    "AssociateData": {**COMMON, **{key: value for key, value in ASSOCIATION_COMMON.items() if key != "enableCreate"}, "enableAdd": "开启新增", "placeholder": "占位提示", "dataType": "数据类型", "optionType": "类型", "meetingRoomUsage": "会议室使用情况", "meetingStartTime": "会议开始时间", "meetingEndTime": "会议结束时间", "modalProps": "浏览弹框显示设置"},
    "ProjectId": {"label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字", "display": "显示", "titleHidden": "隐藏标题", "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸", "isAuditGroup": "审计组ID"},
}
DEFERRED = {"AssociateProcess": ("associateProcess", "relatedField"), "AssociateForm": ("associateForm", "titleBar", "displayColumnConfig", "sortConfig", "dataFilterConfig", "relatedField"), "AssociateDocument": ("relatedField", "defaultFolderWhenAdd"), "AssociateData": ("dataType", "optionType"), "ProjectId": ()}
FORM_MODAL = {"width": 1440, "widthUnit": "px", "height": 70, "heightUnit": "%"}
DATA_MODAL = {"title": "", "width": 1000, "widthUnit": "px", "height": 560}


def association_host(component="AssociateForm"):
    # Test-only authorization: real createPropertyDefinitions() has none of these five components.
    props = {key: {"operations": ["set", "clear", "unset", "reset", "copy", "query"]} for key in SOURCE[component]}
    for key in DEFERRED[component]:
        props[key].update(handlerId="deferred.test-only", valueSchema={"type": "string"}, allowUnset=True, default="source-id", remoteMetadataAvailable=True)
    if component != "ProjectId":
        props["enableDefaultValue"].update(handlerId="association-default-toggle.test-only", valueSchema={"type": "boolean"})
        props["defaultValue"].update(handlerId="association-default-clear.test-only", valueSchema={"type": "array", "items": {"type": "string"}, "maxItems": 0})
    if "modalProps" in props:
        rules = COMPONENTS.get_component_rules(component)
        props["modalProps"].update(handlerId="association-modal.test-only", valueSchema=rules.intrinsic_schema("modalProps"), allowUnset=True)
        if component == "AssociateForm":
            props["modalProps"]["reset"] = {"source": "inherited"}
    if component == "AssociateProcess":
        rules = COMPONENTS.get_component_rules(component)
        for key in ("displayColumnConfig", "sortConfig", "dataFilterConfig"):
            props[key].update(handlerId="association-fixed-fields.test-only", valueSchema=rules.intrinsic_schema(key), allowUnset=True)
        for key in ("displayColumnConfig", "dataFilterConfig"):
            props[key]["reset"] = {"source": "inherited"}
    if component == "AssociateData":
        for key in ("meetingRoomUsage", "meetingStartTime", "meetingEndTime"):
            props[key].update(handlerId="association-meeting.test-only", valueSchema={"type": "boolean" if key == "meetingRoomUsage" else "string"}, allowUnset=True)
    values = {"label": LABELS[component], "name": "association", "identifiers": {"name": "association"}, "enableCustomTitle": False, "customTitle": "", "hideTitle": False, "size": "medium", "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False}}
    if component != "ProjectId":
        values.update(multiple=True, multipleContentDisplay="space", enableDefaultValue=False, defaultValue=[], enableDataHyperlink=component != "AssociateData", enableCreate=True)
    if component == "AssociateProcess":
        values["associateProcess"] = {"processDefId": "existing-flow", "flowName": "真实流程"}
    if component == "AssociateDocument":
        values.pop("multiple")
        values.update(single=False, enableAdd=True)
    if component == "AssociateData":
        values.update(placeholder="请输入", enableAdd=False, dataType="MEETING", optionType="MEETING_ROOM", meetingRoomUsage=False)
    if component == "ProjectId":
        values["isAuditGroup"] = False
    return {
        "target": {"schemaId": "association-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "props": values}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "association-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"], "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"], "components": {component: {"properties": props}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other", **({"mode": "append"} if kind == "form_fields" else {})}}, *items], context or association_host())


class AssociationConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_source_labels_all_names_options_and_isolation(self):
        for component, expected in SOURCE.items():
            rules = COMPONENTS.get_component_rules(component)
            self.assertEqual(COMPONENTS.property_names(component), set(expected), component)
            self.assertNotIn(component, COMPONENTS.FLOW_COMPONENTS)
            for key, label in expected.items():
                self.assertEqual(rules.property_metadata(key)["label"], label)
                self.assertEqual(rules.canonical_property(label), key)
            for key in ("value", "id", "name", "identifiers", "defaultValueRows", "appId", "hasOptionTypes", "optionTypeOptions", "functionFormula", "monitoredFields", "style", "disabled"):
                self.assertNotIn(key, COMPONENTS.property_names(component))
            if component != "ProjectId":
                self.assertEqual(rules.property_metadata("multipleContentDisplay")["options"], [{"value": "wrap", "label": "换行显示"}, {"value": "space", "label": "空格分隔显示"}])
                self.assertEqual(rules.canonical_property("默认值"), "enableDefaultValue")
                single = "single" if component == "AssociateDocument" else "multiple"
                self.assertEqual(rules.property_metadata(single)["options"][0]["value"], component == "AssociateDocument")
        for prop in ("required", "requiredMessage", "edit", "disableManualEdit", "description", "readOnlyDisplay", "defaultValue", "placeholder", "relatedField"):
            self.rejected(compile_changes([change(prop, True)], association_host("ProjectId")), "UNSUPPORTED_PROPERTY")
        self.assertNotIn("isAuditGroup", COMPONENTS.property_names("AssociateForm"))
        self.assertNotIn("relatedField", COMPONENTS.property_names("AssociateData"))

    def test_public_scalar_actions_before_and_input_immutability(self):
        for component in LABELS:
            context = association_host(component)
            original = deepcopy(context)
            action = self.ready(compile_changes([change("字段标题", "新标题")], context))[0]
            self.assertEqual(action["payload"]["componentName"], component)
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": LABELS[component]})
            self.assertNotIn("after", action)
            self.assertEqual(context, original)
            self.assertEqual(compile_changes([change("字段标题", LABELS[component])], context)["status"], "no_change")
            self.rejected(compile_changes([change("数据库字段名称", "new")], context), "FORBIDDEN_PROPERTY")
            self.rejected(compile_changes([change("组件尺寸", "middle")], context))
        for component in ("AssociateForm", "AssociateProcess", "AssociateDocument", "AssociateData"):
            context = association_host(component)
            self.ready(compile_changes([change("多选内容显示", "wrap")], context))
            self.rejected(compile_changes([change("多选内容显示", "row")], context))
            self.rejected(compile_changes([change("开启单选", 1)], context))
        action = self.ready(compile_changes([change("审计组ID", True)], association_host("ProjectId")))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": False})

    def test_remote_configuration_all_operations_including_reset_unset_copy(self):
        for component, keys in DEFERRED.items():
            for key in keys:
                for operation in ("set", "clear", "unset", "reset", "copy"):
                    context = association_host(component)
                    source = deepcopy(context["currentSchema"]["fields"][0])
                    source["id"] = "b"
                    source["props"].update(name="source", **{key: "real-source"})
                    context["currentSchema"]["fields"].append(source)
                    context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
                    with self.subTest(component=component, key=key, operation=operation):
                        result = compile_changes([change("字段标题", "不得部分成功"), change(key, "guessed-id", operation, **({"source_node_id": "b"} if operation == "copy" else {}))], context)
                        self.rejected(result, "ASSOCIATION_CONFIGURATION_DEFERRED")
                        self.assertIn("依赖接口", result["summary"])

    def test_default_clear_toggle_compound_snapshots_and_no_remote_mutation(self):
        for component in ("AssociateProcess", "AssociateForm", "AssociateDocument", "AssociateData"):
            context = association_host(component)
            props = context["currentSchema"]["fields"][0]["props"]
            if component == "AssociateData":
                props["optionType"] = "OTHER"
            props.update(enableDefaultValue=True, defaultValue=["existing"], defaultValueConfig="custom", businessValue=["keep"])
            if component == "AssociateProcess":
                props["defaultValueRows"] = [{"flowInstanceId": "existing", "flowTitle": "Existing"}]
            original = deepcopy(context)
            rules = COMPONENTS.get_component_rules(component)
            for operation in ("set", "clear", "reset"):
                action = self.ready(compile_changes([change("defaultValue", [], operation)], context))[0]
                self.assertEqual(action["preconditions"]["before"], rules.snapshot(context["currentSchema"]["fields"][0], "defaultValue"))
                node = deepcopy(context["currentSchema"]["fields"][0])
                rules.simulate(node, "defaultValue", {"exists": True, "value": []})
                self.assertEqual(node["props"].get("defaultValue", []), [])
                self.assertTrue(node["props"]["enableDefaultValue"])
                self.assertEqual(node["props"]["businessValue"], ["keep"])
                if component == "AssociateProcess":
                    self.assertEqual(node["props"]["defaultValueRows"], [])
            action = self.ready(compile_changes([change("默认值", False)], context))[0]
            self.assertEqual(action["payload"]["property"], "enableDefaultValue")
            self.assertEqual(context, original)
            for value in (["forged-id"], {"id": "forged"}, "id", None):
                self.rejected(compile_changes([change("defaultValue", value)], context))
            context["currentSchema"]["fields"][0]["props"]["defaultValueConfig"] = "formula"
            self.rejected(compile_changes([change("默认值", False)], context), "ASSOCIATION_FORMULA_DEFERRED")

    def test_default_copy_refused_query_preserves_real_shape(self):
        context = association_host("AssociateProcess")
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(defaultValue=["existing"], defaultValueConfig="custom", defaultValueRows=[{"flowInstanceId": "existing", "flowTitle": "Title"}])
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"]["name"] = "other"
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        self.rejected(compile_changes([change("defaultValue", operation="copy", source_node_id="b")], context), "ASSOCIATION_DEFAULT_DEFERRED")
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "defaultValue"}}
        result = compile_changes([query], context, "property_query")
        self.assertEqual(result["status"], "ready", result)
        stored = result["presentation"]["items"][0]["stored"]["value"]
        self.assertEqual(stored["defaultValueRows"], props["defaultValueRows"])
        context["nodePolicies"]["a"]["canRead"] = False
        self.rejected(compile_changes([query], context, "property_query"), "QUERY_UNSUPPORTED")

    def test_multiple_dependencies_saved_lock_and_no_default_truncation(self):
        for component in ("AssociateForm", "AssociateProcess", "AssociateData"):
            context = association_host(component)
            props = context["currentSchema"]["fields"][0]["props"]
            props["defaultValue"] = ["one", "two"]
            self.rejected(compile_changes([change("开启单选", False)], context), "ASSOCIATION_DEFAULT_CLEAR_REQUIRED")
            if component == "AssociateData":
                props["optionType"] = "OTHER"
            actions = self.ready(compile_changes([change("defaultValue", []), change("开启单选", False)], context))
            self.assertIn(actions[0]["actionId"], actions[1]["dependsOn"])
            self.rejected(compile_changes([change("defaultValue", [], selected=False), change("开启单选", False)], context), "SELECTION_DEPENDENCY")
            context["nodePolicies"]["a"]["saved"] = True
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-association"
            self.rejected(compile_changes([change("开启单选", False)], context), "SAVED_PROPERTY_LOCKED")
        context = association_host("AssociateDocument")
        context["nodePolicies"]["a"]["saved"] = True
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-document"
        self.ready(compile_changes([change("开启单选", True)], context))
        context["currentSchema"]["fields"][0]["props"]["single"] = True
        self.rejected(compile_changes([change("多选内容显示", "wrap")], context), "PROPERTY_CONDITION_UNMET")

    def test_local_modal_schemas_clear_reset_dependencies_and_handlers(self):
        for component, value in (("AssociateForm", FORM_MODAL), ("AssociateData", DATA_MODAL)):
            context = association_host(component)
            action = self.ready(compile_changes([change("modalProps", value)], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["preconditions"]["before"], {"exists": False})
            context["currentSchema"]["fields"][0]["props"]["modalProps"] = value
            action = self.ready(compile_changes([change("modalProps", operation="clear")], context))[0]
            self.assertNotIn("value", action["payload"])
            for op in ("set", "clear", "reset", "unset"):
                for missing in ("handlerId", "valueSchema"):
                    broken = deepcopy(context)
                    del broken["capabilities"]["components"][component]["properties"]["modalProps"][missing]
                    self.rejected(compile_changes([change("modalProps", value, op)], broken), "MISSING_COMPOUND_HANDLER")
            for bad in ({**value, "script": "x"}, {**value, "width": 0}, {**value, "width": True}, {**value, "height": float("inf")}, {**value, "widthUnit": "vw"}):
                self.rejected(compile_changes([change("modalProps", bad)], context))
        context = association_host("AssociateForm")
        self.rejected(compile_changes([change("modalProps", {**FORM_MODAL, "height": 101})], context), "INVALID_VALUE")
        context["currentSchema"]["fields"][0]["props"]["enableCreate"] = False
        actions = self.ready(compile_changes([change("开启新增", True), change("modalProps", FORM_MODAL)], context))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(compile_changes([change("开启新增", True, selected=False), change("modalProps", FORM_MODAL)], context), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("modalProps", {**FORM_MODAL, "title": "forbidden"})], context))
        self.rejected(compile_changes([change("modalProps", {**DATA_MODAL, "heightUnit": "%"})], association_host("AssociateData")))

    def test_meeting_local_configuration_and_cross_node_limits(self):
        context = association_host("AssociateData")
        self.rejected(compile_changes([change("会议室使用情况", True)], context), "PROPERTY_CONDITION_UNMET")
        actions = self.ready(compile_changes([change("开启单选", False), change("会议室使用情况", True)], context))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(compile_changes([change("开启单选", False, selected=False), change("会议室使用情况", True)], context), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("会议开始时间", "missing")], context), "INVALID_MEETING_FIELD")
        date = {"id": "date", "componentName": "DatePicker", "props": {"name": "start", "label": "开始", "format": "YYYY-MM-DD HH:mm", "placeholder": "年-月-日 时:分", "access": {"required": True}}}
        context["currentSchema"]["fields"].append(date)
        self.ready(compile_changes([change("会议开始时间", "start")], context))
        context["currentSchema"]["fields"][1]["props"]["format"] = "YYYY-MM-DD"
        self.rejected(compile_changes([change("会议开始时间", "start")], context), "ASSOCIATION_CROSS_NODE_REQUIRED")
        context["currentSchema"]["fields"][0]["props"]["meetingStartTime"] = "start"
        for op in ("clear", "unset", "reset"):
            context["capabilities"]["components"]["AssociateData"]["properties"]["meetingStartTime"]["reset"] = {"source": "inherited"}
            self.rejected(compile_changes([change("会议开始时间", operation=op)], context), "ASSOCIATION_CROSS_NODE_REQUIRED")
        context["currentSchema"]["fields"][0]["props"].update(meetingStartTime="", optionType="OTHER")
        self.rejected(compile_changes([change("会议室使用情况", True)], context), "PROPERTY_CONDITION_UNMET")
        self.rejected(compile_changes([change("默认值", True)], association_host("AssociateData")), "PROPERTY_CONDITION_UNMET")

    def test_process_fixed_columns_sort_and_constant_filters_are_local(self):
        context = association_host("AssociateProcess")
        columns = {"columns": [{"fieldId": "flowTitle", "tableName": "", "tableType": ""}, {"fieldId": "flowState", "tableName": "", "tableType": ""}]}
        item = {"name": "flowState", "type": "select", "conditionType": "selectSingle", "operator": "equals", "value": "0", "valueSourceType": "constant"}
        filters = {"conditions": "AND", "items": [item]}
        actions = self.ready(compile_changes([change("显示列设置", columns), change("数据过滤", filters)], context))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(compile_changes([change("显示列设置", columns, selected=False), change("数据过滤", filters)], context), "SELECTION_DEPENDENCY")
        sort = [{"fieldId": "startTime", "sortOrder": 0, "sortOrderBy": "DESC"}]
        self.ready(compile_changes([change("排序设置", sort)], context))
        self.rejected(compile_changes([change("排序设置", [{**sort[0], "sortOrder": 1}])], context), "INVALID_VALUE")
        self.rejected(compile_changes([change("排序设置", sort * 2)], context), "INVALID_VALUE")
        self.rejected(compile_changes([change("显示列设置", {"columns": [{"fieldId": "invented", "tableName": "", "tableType": ""}]})], context))
        self.rejected(compile_changes([change("数据过滤", {"conditions": "OR", "items": [{**item, "valueSourceType": "sql", "value": "SELECT x"}]})], context))
        remote = {**item, "name": "startUser", "type": "personSelect", "conditionType": "personSelect", "value": "guessed-id"}
        self.rejected(compile_changes([change("数据过滤", {"conditions": "AND", "items": [remote]})], context), "ASSOCIATION_CONFIGURATION_DEFERRED")
        context["currentSchema"]["fields"][0]["props"]["displayColumnConfig"] = columns
        self.rejected(compile_changes([change("显示列设置", {"columns": []}), change("数据过滤", filters)], context), "PROPERTY_CONDITION_UNMET")
        context["currentSchema"]["fields"][0]["props"]["dataFilterConfig"] = filters
        for operation in ("clear", "reset", "unset"):
            action = self.ready(compile_changes([change("数据过滤", operation=operation)], context))[0]
            self.assertNotIn("value", action["payload"])
        context["currentSchema"]["fields"][0]["props"]["designerFilter"] = filters
        self.rejected(compile_changes([change("数据过滤", filters)], context), "ASSOCIATION_FILTER_SHADOWED")

    def test_generic_handler_cannot_authorize_compounds_or_mobile_only_align(self):
        for component in ("AssociateProcess", "AssociateForm", "AssociateDocument", "AssociateData"):
            context = association_host(component)
            for prop in ("enableDefaultValue", "defaultValue"):
                context["capabilities"]["components"][component]["properties"][prop]["handlerId"] = "scalar.v1"
                self.rejected(compile_changes([change(prop, operation="reset")], context), "MISSING_COMPOUND_HANDLER")
        self.rejected(compile_changes([change("内容对齐方式", "center")], association_host("AssociateProcess")), "ASSOCIATION_MOBILE_ONLY")

    def test_knowledge_without_read_authority_and_current_value_privacy(self):
        for component, label in LABELS.items():
            context = association_host(component)
            context["nodePolicies"]["a"]["canRead"] = False
            context["currentSchema"]["fields"][0]["props"]["label"] = "private-current-value"
            result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": label}}], context, "component_description")
            self.assertEqual(result["status"], "no_change", result)
            assert_non_executable(self, result)
            for key, title in SOURCE[component].items():
                self.assertIn(f"`{key}`", result["summary"])
                self.assertIn(title, result["summary"])
            self.assertNotIn("private-current-value", result["summary"])
            self.assertIn("PC Flow", result["summary"])
        self.assertIn("未消费", compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "ProjectId", "property": "审计组ID"}}], {}, "component_description")["summary"])

    def test_generic_extensions_cannot_bypass_source_deferral_with_target_aliases(self):
        selectors = ({"nodeId": "a"}, {"fieldId": "a"}, {"useSelection": True}, {"targetFieldId": "a"}, {"fieldRef": "a"})
        for component in LABELS:
            for action in ("form.set_formula", "form.upsert_linkage"):
                for selector in selectors:
                    context = association_host(component)
                    context["capabilities"]["actions"] = [action]
                    context["capabilities"]["dataSources"] = [{"id": "registered-source"}]
                    payload = {**selector, **({"formula": {"formulaContent": "manual"}} if action == "form.set_formula" else {"dataSourceId": "registered-source"})}
                    self.rejected(compile_changes([{"capability": action, "slots": {"payload": payload}}], context, "form_actions"), "CONFIGURATION_DEFERRED")

    def test_raw_create_update_and_field_ir_cannot_bypass_intrinsic_scope(self):
        for component in LABELS:
            context = association_host(component)
            context["capabilities"]["actions"] = ["form.add_component", "form.update_component"]
            context["capabilities"]["components"][component]["writableProps"] = ["label", "name", "defaultValue", "associateForm", "isAuditGroup"]
            for action, payload in (("form.update_component", {"nodeId": "a", "changes": {"defaultValue": ["forged"]}}), ("form.add_component", {"clientRef": "new-association", "componentName": component, "props": {"label": "New", "name": "new_association", "defaultValue": ["forged"]}})):
                self.rejected(compile_changes([{"capability": action, "slots": {"payload": payload}}], context, "form_actions"))
            field = {"capability": "form.field.define", "slots": {"client_ref": "new-association", "component_name": component, "label": "New", "name": "new_association", "required": False}}
            self.rejected(compile_changes([field], context, "form_fields"))

    def test_undo_stays_on_authorized_current_transaction_path(self):
        for component in LABELS:
            context = association_host(component)
            context["history"] = {"current": {"canUndo": True, "transactionId": "tx1", "revision": "r1"}}
            context["supportedActionVersions"] = {"form.undo_property_transaction": ["form_property_actions.v1"]}
            item = {"capability": "form.property.undo", "slots": {"transaction_id": "tx1"}}
            result = compile_changes([item], context, "property_undo")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["actions"][0]["payload"], {"transactionId": "tx1", "revision": "r1"})
            self.assertEqual(result["presentation"]["kind"], "component_property_undo")
            context["history"]["current"]["revision"] = "old"
            self.rejected(compile_changes([item], context, "property_undo"), "UNDO_UNAVAILABLE")
            context["canvas"]["layoutMode"] = "grid"
            self.rejected(compile_changes([item], context, "property_undo"))

    def test_modes_missing_catalog_and_model_metadata_never_grant_authority(self):
        for component in LABELS:
            context = association_host(component)
            original = deepcopy(context)
            visible = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            self.assertEqual(visible["label"]["label"], "字段标题")
            self.assertEqual(context, original)
            del context["capabilities"]["components"][component]
            self.rejected(compile_changes([change("字段标题", "新")], context))
            for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context = association_host(component)
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                self.rejected(compile_changes([change("字段标题", "新")], context))
                result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": component}}], context, "component_description")
                self.assertEqual(result["status"], "no_change", result)

    def test_common_candidate_dependencies_copy_and_query(self):
        for component in LABELS:
            context = association_host(component)
            actions = self.ready(compile_changes([change("自定义标题", True), change("自定义标题文字", "自定义")], context))
            self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
            self.rejected(compile_changes([change("自定义标题", True, selected=False), change("自定义标题文字", "自定义")], context), "SELECTION_DEPENDENCY")
            source = deepcopy(context["currentSchema"]["fields"][0])
            source["id"] = "b"
            source["props"].update(name="other", label="来源标题")
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            action = self.ready(compile_changes([change("字段标题", operation="copy", source_node_id="b")], context))[0]
            self.assertEqual(action["payload"]["value"], "来源标题")
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(compile_changes([change("字段标题", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")


class AssociationConversionModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_public_pipeline_uses_real_metadata_without_remote_service(self):
        request = "把项目ID的审计组ID开启"
        context = SimpleNamespace(inputs=request, context=association_host("ProjectId"), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))

        async def generate(**kwargs):
            data = kwargs["input_data"]
            self.assertEqual(data["user_input"], request)
            self.assertIn("审计组ID", str(data))
            return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("审计组ID", True)]}, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        proposal = (await self.agent.generate_confirmed_proposal(context))["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["property"], "isAuditGroup")
        context.clarification.request.assert_not_awaited()
