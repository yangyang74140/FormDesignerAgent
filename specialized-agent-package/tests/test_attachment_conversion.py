"""Source inventory is authored from Upload meta/setters/runtime, never target registry iteration."""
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

# sharedProperties.ts + upload.meta.ts (blank child labels are explicitly parent-qualified).
SOURCE_SEMANTICS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示",
    "disableManualEdit": "禁止手工编辑", "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示",
    "titleAlign": "文字对齐方式", "titlePosition": "字段标题位置", "size": "组件尺寸",
    "relatedField": "选择关联表单字段", "uploadType": "上传类型", "buttonText": "按钮内容",
    "uploadDirectory": "上传目录", "uploadFormat": "上传格式", "customAllowedTypes": "自定义格式",
    "uploadSizeLimit": "上传大小", "customUploadSizeLimit": "自定义上传大小（上传大小）",
    "displaySettings": "显示设置", "showUploadButton": "显示上传按钮", "singleFileUpload": "单文件上传",
    "uploadFileLimit": "上传文件数量", "enableDefaultValue": "默认附件", "defaultValue": "默认附件列表（默认附件）",
}
FORMAT_OPTIONS = [("all", "全部"), ("document", "文档类"), ("image", "图片类"), ("video", "视频类"), ("audio", "音频类"), ("compressed", "压缩包"), ("custom", "自定义")]
DISPLAY_DEFAULT = {"hiddenActions": [], "visibleFields": ["uploader", "uploadTime", "fileSize"], "showAttachmentTip": True}
DISPLAY_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "hiddenActions": {"type": "array", "items": {"type": "string", "enum": ["sort", "batchDownload", "download", "preview", "edit", "rename", "delete"]}, "uniqueItems": True, "maxItems": 7},
    "visibleFields": {"type": "array", "items": {"type": "string", "enum": ["uploader", "uploadTime", "fileSize"]}, "uniqueItems": True, "maxItems": 3},
    "showAttachmentTip": {"type": "boolean"},
}, "required": ["hiddenActions", "visibleFields", "showAttachmentTip"]}


def attachment_host():
    # Test-only authorization: actual designer createPropertyDefinitions() has no Upload entry.
    props = {name: {"operations": ["set", "clear", "reset", "copy", "query"]} for name in SOURCE_SEMANTICS}
    props["displaySettings"].update(valueSchema=deepcopy(DISPLAY_SCHEMA), handlerId="attachment-display.test-only")
    props["enableDefaultValue"].update(valueSchema={"type": "boolean"}, handlerId="attachment-default-toggle.test-only")
    props["defaultValue"].update(valueSchema={"type": "array", "items": {"type": "string"}, "maxItems": 0}, handlerId="attachment-default-clear.test-only")
    for prop in ("relatedField", "uploadDirectory"):
        props[prop].update(valueSchema={"type": "string"}, handlerId="deferred.test-only", remoteMetadataAvailable=True)
    return {
        "target": {"schemaId": "attachment-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": "Upload", "props": {
            "label": "附件", "name": "attachment", "uploadType": "click", "buttonText": "上传附件",
            "uploadFormat": "all", "uploadSizeLimit": "10", "singleFileUpload": False, "uploadFileLimit": 5,
            "showUploadButton": True, "enableDefaultValue": False, "defaultValue": [],
            "displaySettings": deepcopy(DISPLAY_DEFAULT),
            "access": {"required": False, "visible": True, "editable": True, "forbidManualInput": False},
        }}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "attachment-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"],
            "components": {"Upload": {"properties": props}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context or attachment_host())


class AttachmentConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_source_side_inventory_labels_aliases_and_no_unsupported_props(self):
        self.assertEqual(COMPONENTS.property_names("Upload"), set(SOURCE_SEMANTICS))
        rules = COMPONENTS.get_component_rules("Upload")
        for semantic, label in SOURCE_SEMANTICS.items():
            with self.subTest(semantic=semantic):
                self.assertEqual(rules.property_metadata(semantic)["label"], label)
                self.assertEqual(rules.canonical_property(label), semantic)
                for alias in rules.properties[semantic].aliases:
                    self.assertEqual(rules.canonical_property(alias), semantic)
        self.assertEqual(rules.property_metadata("uploadFormat")["options"], [{"value": value, "label": label} for value, label in FORMAT_OPTIONS])
        self.assertEqual(rules.property_metadata("uploadSizeLimit")["options"], [{"value": value, "label": label} for value, label in [("1", "1MB"), ("5", "5MB"), ("10", "10MB"), ("20", "20MB"), ("50", "50MB"), ("100", "100MB"), ("custom", "自定义")]])
        self.assertEqual(rules.property_metadata("uploadType")["options"], [{"value": "click", "label": "点击"}, {"value": "drag", "label": "拖拽"}])
        display_rule = rules.properties["displaySettings"]
        for value, label in (("sort", "排序"), ("batchDownload", "批量下载"), ("download", "下载"), ("preview", "预览"), ("edit", "编辑"), ("rename", "重命名"), ("delete", "删除"), ("uploader", "附件上传人"), ("uploadTime", "上传时间"), ("fileSize", "附件大小"), ("showAttachmentTip", "附件提示语")):
            self.assertIn(value + label if value != "showAttachmentTip" else value + " " + label, display_rule.description)
        for prop in ("placeholder", "watermark", "waterMark", "displayText", "defaultAttachment", "value", "fileList", "headers", "action", "accept", "multiple"):
            self.assertNotIn(prop, COMPONENTS.property_names("Upload"))
            self.rejected(compile_changes([change(prop, {})]))
        self.assertNotIn("uploadType", COMPONENTS.property_names("Input"))
        self.assertNotIn("Upload", COMPONENTS.FLOW_COMPONENTS)

    def test_metadata_does_not_grant_missing_host_permissions(self):
        context = attachment_host()
        definitions = context["capabilities"]["components"]["Upload"]["properties"]
        definitions["uploadFormat"].update(label="旧名", valueSchema={"enum": ["document"]})
        del definitions["customAllowedTypes"]
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["Upload"]["properties"]
        self.assertEqual(visible["uploadFormat"]["label"], "上传格式")
        self.assertEqual(visible["uploadFormat"]["options"], [{"value": "document", "label": "文档类"}])
        self.assertNotIn("customAllowedTypes", visible)
        self.assertEqual(context, original)
        self.rejected(compile_changes([change("自定义格式", ".pdf")], context), "UNSUPPORTED_PROPERTY")
        del context["capabilities"]["components"]["Upload"]
        self.rejected(compile_changes([change("按钮内容", "提交文件")], context))

    def test_knowledge_lists_all_rules_without_reading_current_values(self):
        context = attachment_host()
        context["nodePolicies"]["a"]["canRead"] = False
        for definition in context["capabilities"]["components"]["Upload"]["properties"].values():
            definition.update(operations=["set"], readable=False)
        context["currentSchema"]["fields"][0]["props"]["buttonText"] = "private-upload-current"
        result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "附件"}}], context, "component_description")
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertIn(f"`{prop}`", result["summary"])
            self.assertIn(label, result["summary"])
        for term in ("依赖接口", "默认附件", "MB", "hiddenActions", "showAttachmentTip", "PC Flow", "不自动上传"):
            self.assertIn(term, result["summary"])
        self.assertNotIn("private-upload-current", result["summary"])
        self.rejected(compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "按钮内容"}}], context, "property_query"), "QUERY_UNSUPPORTED")

    def test_scalar_values_actions_operations_and_snapshot_immutability(self):
        context = attachment_host()
        original = deepcopy(context)
        for prop, value in (("上传类型", "drag"), ("按钮内容", "提交附件"), ("上传格式", "document"), ("上传大小", "20"), ("单文件上传", True), ("上传文件数量", 2.5), ("显示上传按钮", False)):
            action = self.ready(compile_changes([change(prop, value)], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["payload"]["nodeId"], "a")
            self.assertNotIn("after", action)
        self.assertEqual(context, original)
        self.assertEqual(compile_changes([change("上传类型", "click")])["status"], "no_change")
        for prop, value in (("上传类型", "dragger"), ("上传格式", "pdf"), ("上传大小", 10), ("单文件上传", 1), ("按钮内容", {}), ("上传文件数量", 0), ("上传文件数量", True), ("上传文件数量", float("inf"))):
            self.rejected(compile_changes([change(prop, value)]))
        context["currentSchema"]["fields"][0]["props"].update(uploadType="drag", buttonText="X", showUploadButton=False)
        for prop in ("uploadType", "buttonText", "showUploadButton"):
            action = self.ready(compile_changes([change(prop, operation="reset")], context))[0]
            self.assertNotIn("value", action["payload"])
        self.ready(compile_changes([change("按钮内容", operation="clear")]))
        self.rejected(compile_changes([change("上传格式", operation="clear")]), "CLEAR_UNSUPPORTED")
        self.rejected(compile_changes([change("上传文件数量", operation="unset")]), "OPERATION_UNSUPPORTED")

    def test_format_and_size_dependencies_validate_final_candidate(self):
        items = [change("上传格式", "custom"), change("自定义格式", ".PDF， .tar.gz\n.docx")]
        context = attachment_host()
        actions = self.ready(compile_changes(items, context))
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        self.assertEqual(actions[1]["payload"]["value"], ".pdf,.tar.gz,.docx")
        items[1]["slots"]["selected"] = False
        self.rejected(compile_changes(items), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("上传格式", "custom")]), "UPLOAD_FORMAT_REQUIRED")
        for value in ("image/*", "application/pdf", "pdf", "*", ".pdf;alert(1)", "../pdf", "https://x/a.pdf", {}):
            self.rejected(compile_changes([change("自定义格式", value)]))
        context["currentSchema"]["fields"][0]["props"].update(uploadFormat="custom", customAllowedTypes=".pdf")
        self.rejected(compile_changes([change("自定义格式", operation="clear")], context), "UPLOAD_FORMAT_REQUIRED")
        self.ready(compile_changes([change("自定义格式", operation="clear"), change("上传格式", "all")], context))
        actions = self.ready(compile_changes([change("上传大小", "custom"), change("customUploadSizeLimit", 0.25)]))
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        for value in (0, -1, True, "10", float("nan"), float("inf"), None):
            self.rejected(compile_changes([change("customUploadSizeLimit", value)]))
        self.rejected(compile_changes([change("上传大小", "custom")]))
        self.rejected(compile_changes([change("customUploadSizeLimit", operation="clear")]), "CLEAR_UNSUPPORTED")

    def test_display_settings_bounded_structure_and_handler_for_all_operations(self):
        value = {"hiddenActions": ["delete", "rename"], "visibleFields": ["fileSize"], "showAttachmentTip": False}
        self.ready(compile_changes([change("显示设置", value)]))
        for bad in ({**value, "headers": {}}, {**value, "hiddenActions": ["execute"]}, {**value, "hiddenActions": ["delete", "delete"]}, {**value, "visibleFields": ["url"]}, {"hiddenActions": []}, "", None):
            self.rejected(compile_changes([change("显示设置", bad)]))
        context = attachment_host()
        context["currentSchema"]["fields"][0]["props"]["displaySettings"] = value
        for op in ("clear", "reset"):
            action = self.ready(compile_changes([change("显示设置", operation=op)], context))[0]
            self.assertNotIn("value", action["payload"])
        for op in ("set", "clear", "reset"):
            for missing in ("handlerId", "valueSchema"):
                context = attachment_host()
                del context["capabilities"]["components"]["Upload"]["properties"]["displaySettings"][missing]
                self.rejected(compile_changes([change("显示设置", value, op)], context), "MISSING_COMPOUND_HANDLER")

    def test_generic_handlers_cannot_authorize_attachment_compounds(self):
        for prop, value in (("displaySettings", DISPLAY_DEFAULT), ("enableDefaultValue", True), ("defaultValue", [])):
            for op in ("set", "clear", "reset"):
                for handler in ("scalar.v1", "option-patches.v1", "select-default.v1"):
                    context = attachment_host()
                    context["capabilities"]["components"]["Upload"]["properties"][prop]["handlerId"] = handler
                    self.rejected(compile_changes([change(prop, value, op)], context), "MISSING_COMPOUND_HANDLER")

    def test_default_toggle_clear_and_files_are_never_open_props(self):
        context = attachment_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(enableDefaultValue=True, defaultValue=[{"uid": "real-existing", "name": "文件.pdf", "url": "existing-only"}])
        rules = COMPONENTS.get_component_rules("Upload")
        for prop in ("enableDefaultValue", "defaultValue"):
            for op in ("clear", "reset"):
                action = self.ready(compile_changes([change(prop, operation=op)], context))[0]
                self.assertNotIn("value", action["payload"])
                node = deepcopy(context["currentSchema"]["fields"][0])
                after = rules.after(node, prop, op, {}, context["capabilities"]["components"]["Upload"]["properties"][prop])
                rules.simulate(node, prop, after)
                self.assertEqual(node["props"]["defaultValue"], [])
                self.assertIs(node["props"]["enableDefaultValue"], prop != "enableDefaultValue")
        for value in ([{"uid": "forged", "url": "https://x"}], {"headers": {"Authorization": "forged"}}, "url", None):
            self.rejected(compile_changes([change("默认值", value)]))
        self.ready(compile_changes([change("默认值", [])], context))
        props["defaultAttachment"] = True
        self.rejected(compile_changes([change("默认附件", False)], context), "UPLOAD_DEFAULT_SHADOWED")
        self.rejected(compile_changes([change("按钮内容", "新"), change("上传目录", "guessed-id")]), "UPLOAD_CONFIGURATION_DEFERRED")
        self.rejected(compile_changes([change("选择关联表单字段", "guessed-id")]), "UPLOAD_CONFIGURATION_DEFERRED")

    def test_copy_query_source_permissions_and_before_false(self):
        context = attachment_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"].update(name="other_attachment", buttonText="来源按钮", defaultValue=[{"uid": "private"}])
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        action = self.ready(compile_changes([change("按钮内容", operation="copy", source_node_id="b", source_property="buttonText")], context))[0]
        self.assertEqual(action["payload"]["value"], "来源按钮")
        self.assertEqual(action["payload"]["sourceNodeId"], "b")
        query = {"capability": "form.property.query", "slots": {"node_id": "b", "property": "默认值"}}
        row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
        self.assertEqual(row["stored"], {"exists": True, "value": [{"uid": "private"}]})
        self.assertEqual(row["resolvedValue"], [{"uid": "private"}])
        self.rejected(compile_changes([change("默认值", operation="copy", source_node_id="b")], context), "UPLOAD_DEFAULT_DEFERRED")
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_changes([change("按钮内容", operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")
        query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "单文件上传"}}
        row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
        self.assertEqual(row["stored"], {"exists": True, "value": False})
        self.assertIs(row["resolvedValue"], False)

    def test_saved_fields_do_not_invent_upload_locks_and_node_locks_still_apply(self):
        for source_field_id in (None, "stored-upload", []):
            context = attachment_host()
            context["nodePolicies"]["a"].update(saved=True, disabledName=True)
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
            self.ready(compile_changes([change("上传大小", "20"), change("单文件上传", True)], context))
        context["nodePolicies"]["a"]["lockedProperties"] = ["uploadSizeLimit"]
        self.rejected(compile_changes([change("上传大小", "20")], context), "PROPERTY_READ_ONLY")
        self.rejected(compile_changes([change("数据库字段名称", "new_name")]), "FORBIDDEN_PROPERTY")
        context = attachment_host()
        context["capabilities"]["components"]["Upload"]["properties"]["buttonText"]["supported"] = False
        self.rejected(compile_changes([change("按钮内容", "新")], context), "UNSUPPORTED_PROPERTY")

    def test_four_modes_and_public_common_dependencies(self):
        self.ready(compile_changes([change("描述信息", "说明")]))
        for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
            context = attachment_host()
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            self.rejected(compile_changes([change("上传格式", "document")], context))
        actions = self.ready(compile_changes([change("自定义标题", True), change("自定义标题文字", "资料")]))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(compile_changes([change("自定义标题", True, selected=False), change("自定义标题文字", "资料")]), "SELECTION_DEPENDENCY")
        self.ready(compile_changes([change("必填", True), change("必填提示", "请上传")]))
        self.rejected(compile_changes([change("必填提示", "请上传")]), "PROPERTY_CONDITION_UNMET")


class AttachmentConversionModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_request_catalog_and_public_pipeline_without_upload_service(self):
        request = "把附件上传格式设为文档类，上传大小改成20MB"
        context = SimpleNamespace(inputs=request, context=attachment_host(), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))

        async def generate(**kwargs):
            data = kwargs["input_data"]
            self.assertEqual(data["user_input"], request)
            for term in ("附件", "上传格式", "文档类", "20MB"):
                self.assertIn(term, str(data))
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}},
                change("上传格式", "document"), change("上传大小", "20"),
            ]}, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        proposal = (await self.agent.generate_confirmed_proposal(context))["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([action["payload"]["property"] for action in proposal["actions"]], ["uploadFormat", "uploadSizeLimit"])
        context.clarification.request.assert_not_awaited()
