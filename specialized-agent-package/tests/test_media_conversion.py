"""Independent expectations from ImageUpload/CustomSlider source metadata and setters."""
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
SOURCE_IMAGE = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "description": "描述信息", "descriptionDisplay": "描述显示方式", "required": "必填",
    "requiredMessage": "提示内容（必填）", "edit": "编辑", "display": "显示", "disableManualEdit": "禁止手工编辑",
    "titleHidden": "隐藏标题", "readOnlyDisplay": "只读显示", "titleAlign": "文字对齐方式",
    "titlePosition": "字段标题位置", "size": "组件尺寸", "uploadType": "上传类型",
    "singleImageUpload": "单图片上传", "uploadQuantityLimit": "上传数量限制", "hideImageTitle": "隐藏图片标题",
    "uploadDirectory": "上传目录", "enableDefaultValue": "默认图片", "defaultValue": "默认图片列表（默认图片）",
    "relatedField": "选择关联表单字段",
}
SOURCE_SLIDER = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "display": "显示", "titleHidden": "隐藏标题", "images": "图片添加(最多上传20张)",
    "speed": "切换速度", "effect": "轮播效果",
}
DEFAULT_SELECTION_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {"uid": {"type": "string", "minLength": 1}}, "required": ["uid"], "additionalProperties": False}}
SLIDER_SELECTION_SCHEMA = {"type": "array", "maxItems": 20, "items": {"type": "object", "properties": {"url": {"type": "string", "minLength": 1}, "name": {"type": "string"}}, "required": ["url"], "additionalProperties": False}}
IMAGES = [
    {"uid": "photo-a", "url": "/existing/photo-a.png", "name": "A", "fileName": "A.png", "docId": "real-a", "privateMetadata": {"keep": True}},
    {"uid": "photo-b", "url": "/existing/photo-b.png", "name": "B", "fileName": "B.png", "docId": "real-b"},
]


def media_host(component="ImageUpload"):
    names = SOURCE_IMAGE if component == "ImageUpload" else SOURCE_SLIDER
    # These explicit test-only IDs are absent from the real seven-component host catalog.
    definitions = {key: {"operations": ["set", "clear", "reset", "copy", "query"]} for key in names}
    if component == "ImageUpload":
        definitions["defaultValue"].update(valueSchema=deepcopy(DEFAULT_SELECTION_SCHEMA), handlerId="image-upload-default-list.test-only")
        definitions["enableDefaultValue"].update(valueSchema={"type": "boolean"}, handlerId="image-upload-default-toggle.test-only")
        for key in ("uploadDirectory", "relatedField"):
            definitions[key].update(valueSchema={"type": "string"}, handlerId="deferred.test-only", remoteMetadataAvailable=True)
        props = {"label": "图片上传", "name": "photos", "uploadType": "click", "singleImageUpload": False,
                 "uploadQuantityLimit": 5, "hideImageTitle": False, "enableDefaultValue": True,
                 "defaultValue": deepcopy(IMAGES), "access": {"visible": True, "editable": True, "required": False, "forbidManualInput": False}}
    else:
        definitions["images"].update(valueSchema=deepcopy(SLIDER_SELECTION_SCHEMA), handlerId="custom-slider-images.test-only")
        props = {"label": "轮播图", "name": "carousel", "display": True, "hideTitle": False,
                 "enableCustomTitle": False, "customTitle": "", "speed": 3, "effect": "horizontal", "images": deepcopy(IMAGES)}
    return {
        "target": {"schemaId": "media-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "componentCategory": "field" if component == "ImageUpload" else "helper", "props": props}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "media-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"],
            "components": {component: {"properties": definitions}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], context if context is not None else media_host())


class MediaConversionTests(unittest.TestCase):
    def ready(self, proposal):
        self.assertEqual(proposal["status"], "ready", proposal)
        assert_action_draft(self, proposal, "shared.form-change-confirm", property_actions=True)
        return proposal["actions"]

    def rejected(self, proposal, code=None):
        self.assertIn(proposal["status"], {"unsupported", "needs_clarification"}, proposal)
        assert_non_executable(self, proposal)
        if code:
            self.assertEqual(proposal["diagnostics"][0]["code"], code, proposal)

    def apply_action(self, context, action):
        payload = action["payload"]
        node = deepcopy(context["currentSchema"]["fields"][0])
        rules = COMPONENTS.get_component_rules(node["componentName"])
        prop, op = payload["property"], payload["operation"]
        self.assertEqual(action["preconditions"]["before"], rules.snapshot(node, prop))
        after = {"exists": True, "value": payload["value"]} if op in {"set", "copy"} else rules.after(node, prop, op, {}, context["capabilities"]["components"][node["componentName"]]["properties"][prop])
        rules.simulate(node, prop, after)
        return node

    def test_source_inventory_labels_aliases_options_and_component_isolation(self):
        for component, expected in (("ImageUpload", SOURCE_IMAGE), ("CustomSlider", SOURCE_SLIDER)):
            rules = COMPONENTS.get_component_rules(component)
            self.assertEqual(set(COMPONENTS.property_names(component)), set(expected))
            for name, label in expected.items():
                with self.subTest(component=component, name=name):
                    self.assertEqual(rules.property_metadata(name)["label"], label)
                    self.assertEqual(rules.canonical_property(label), name)
                    for alias in rules.properties[name].aliases:
                        self.assertEqual(rules.canonical_property(alias), name)
            self.assertNotIn(component, COMPONENTS.FLOW_COMPONENTS)
            self.assertNotIn(component, COMPONENTS.OPTION_COMPONENTS)
        self.assertEqual(COMPONENTS.get_component_rules("ImageUpload").property_metadata("uploadType")["options"], [{"value": "click", "label": "点击"}, {"value": "card", "label": "卡片"}, {"value": "drag", "label": "拖拽"}])
        self.assertEqual(COMPONENTS.get_component_rules("CustomSlider").property_metadata("effect")["options"], [{"value": "horizontal", "label": "水平滑动"}, {"value": "vertical", "label": "垂直滚动"}, {"value": "fade", "label": "淡入淡出"}])
        for component, unknown in (("ImageUpload", ("watermark", "width", "height", "accept", "maxCount", "fileList", "value", "images", "uploadFormat")), ("CustomSlider", ("required", "edit", "disableManualEdit", "description", "readOnlyDisplay", "size", "uploadQuantityLimit", "singleImageUpload", "defaultValue", "isLinkageContainer", "uploadDirectory"))):
            for prop in unknown:
                self.rejected(compile_changes([change(prop, {})], media_host(component)))

    def test_model_metadata_enrichment_retains_host_limits(self):
        context = media_host("CustomSlider")
        definitions = context["capabilities"]["components"]["CustomSlider"]["properties"]
        definitions["effect"].update(label="旧名", valueSchema={"enum": ["fade"]})
        del definitions["images"]
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["CustomSlider"]["properties"]
        self.assertEqual(visible["effect"]["label"], "轮播效果")
        self.assertEqual(visible["effect"]["options"], [{"value": "fade", "label": "淡入淡出"}])
        self.assertNotIn("images", visible)
        self.assertEqual(context, original)
        self.rejected(compile_changes([change("图片添加", [])], context))
        self.rejected(compile_changes([change("轮播效果", "vertical")], context))
        del context["capabilities"]["components"]["CustomSlider"]
        self.rejected(compile_changes([change("切换速度", 1)], context))

    def test_knowledge_includes_every_rule_without_read_permission_or_current_data(self):
        for component, names, title in (("ImageUpload", SOURCE_IMAGE, "图片上传"), ("CustomSlider", SOURCE_SLIDER, "轮播图")):
            context = media_host(component)
            context["nodePolicies"]["a"]["canRead"] = False
            context["currentSchema"]["fields"][0]["props"]["label"] = "private-current-media"
            for definition in context["capabilities"]["components"][component]["properties"].values():
                definition.update(readable=False, operations=["set"])
            result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": title}}], context, "component_description")
            self.assertEqual(result["status"], "no_change", result)
            assert_non_executable(self, result)
            for prop, label in names.items():
                self.assertIn(f"`{prop}`", result["summary"])
                self.assertIn(label, result["summary"])
            self.assertIn("接口", result["summary"])
            self.assertNotIn("private-current-media", result["summary"])
            self.assertNotIn("real-a", result["summary"])
            self.rejected(compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "字段标题"}}], context, "property_query"), "QUERY_UNSUPPORTED")

    def test_image_scalar_types_defaults_and_false_snapshot(self):
        context = media_host()
        original = deepcopy(context)
        for prop, value in (("上传类型", "card"), ("单图片上传", True), ("上传数量限制", 2.5), ("隐藏图片标题", True)):
            action = self.ready(compile_changes([change(prop, value)], context))[0]
            self.assertEqual(action["payload"]["value"], value)
        self.assertEqual(context, original)
        for prop, value in (("uploadType", "dragger"), ("singleImageUpload", 1), ("hideImageTitle", "false"), ("uploadQuantityLimit", 0), ("uploadQuantityLimit", False), ("uploadQuantityLimit", float("inf"))):
            self.rejected(compile_changes([change(prop, value)], context))
        action = self.ready(compile_changes([change("单图片上传", True)], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": False})
        for prop in ("uploadType", "uploadQuantityLimit"):
            self.rejected(compile_changes([change(prop, operation="clear")], context), "CLEAR_UNSUPPORTED")
        for source_field_id in (None, "stored-image", []):
            context["nodePolicies"]["a"].update(saved=True, disabledName=True)
            context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source_field_id
            self.ready(compile_changes([change("单图片上传", True), change("上传数量限制", 8)], context))
        self.rejected(compile_changes([change("数据库字段名称", "renamed")], context), "FORBIDDEN_PROPERTY")
        context["nodePolicies"]["a"]["lockedProperties"] = ["singleImageUpload"]
        self.rejected(compile_changes([change("单图片上传", True)], context), "PROPERTY_READ_ONLY")

    def test_default_toggle_is_atomic_and_list_deletion_preserves_original_metadata(self):
        context = media_host()
        for op in ("clear", "reset"):
            action = self.ready(compile_changes([change("默认图片", operation=op)], context))[0]
            applied = self.apply_action(context, action)
            self.assertIs(applied["props"]["enableDefaultValue"], False)
            self.assertEqual(applied["props"]["defaultValue"], [])
            self.assertNotIn("value", action["payload"])
        action = self.ready(compile_changes([change("默认图片列表", [{"uid": "photo-a"}])], context))[0]
        self.assertEqual(action["preconditions"]["before"]["value"], IMAGES)
        applied = self.apply_action(context, action)
        self.assertEqual(applied["props"]["defaultValue"], [IMAGES[0]])
        self.assertTrue(applied["props"]["enableDefaultValue"])
        self.assertEqual(context["currentSchema"]["fields"][0]["props"]["defaultValue"], IMAGES)
        self.assertEqual(compile_changes([change("默认图片列表", [{"uid": "photo-a"}, {"uid": "photo-b"}])], context)["status"], "no_change")
        for value in ([{"uid": "guessed"}], [{"uid": "photo-a", "url": "new"}], [{"uid": "photo-a"}, {"uid": "photo-a"}], [{"uid": "photo-b"}, {"uid": "photo-a"}], "https://new", None):
            self.rejected(compile_changes([change("默认值", value)], context))
        for op in ("clear", "reset"):
            applied = self.apply_action(context, self.ready(compile_changes([change("默认值", operation=op)], context))[0])
            self.assertEqual(applied["props"]["defaultValue"], [])
            self.assertTrue(applied["props"]["enableDefaultValue"])
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = ["/legacy.png"]
        self.rejected(compile_changes([change("默认值", [{"uid": "generated"}])], context))
        self.ready(compile_changes([change("默认值", operation="clear")], context))

    def test_image_default_batch_dependencies_and_hidden_mode_conflicts(self):
        context = media_host()
        context["currentSchema"]["fields"][0]["props"]["enableDefaultValue"] = False
        actions = self.ready(compile_changes([change("默认图片", True), change("默认值", [{"uid": "photo-a"}])], context))
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        self.rejected(compile_changes([change("默认图片", True), change("默认值", [{"uid": "photo-a"}], selected=False)], context), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("默认图片", False), change("默认值", [{"uid": "photo-a"}])], context))
        for mode in ("formula", "undefined"):
            context["currentSchema"]["fields"][0]["props"]["defaultValueConfig"] = mode
            self.rejected(compile_changes([change("默认图片", True)], context), "IMAGE_DEFAULT_SHADOWED")
        context["currentSchema"]["fields"][0]["props"].pop("defaultValueConfig")
        props = context["currentSchema"]["fields"][0]["props"]
        props["singleImageUpload"] = True
        self.rejected(compile_changes([change("默认值", [{"uid": "photo-a"}, {"uid": "photo-b"}])], context), "IMAGE_DEFAULT_LIMIT")
        actions = self.ready(compile_changes([change("默认值", [{"uid": "photo-a"}]), change("上传数量限制", 1)], context))
        self.assertEqual(actions[0]["dependsOn"], [actions[1]["actionId"]])
        self.rejected(compile_changes([change("默认值", [{"uid": "photo-a"}]), change("上传数量限制", 1, selected=False)], context), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("上传类型", "card"), change("上传目录", "guessed-id")], context), "IMAGE_CONFIGURATION_DEFERRED")
        self.rejected(compile_changes([change("选择关联表单字段", {})], context), "IMAGE_CONFIGURATION_DEFERRED")

    def test_carousel_images_rename_reorder_remove_clear_without_uploading(self):
        context = media_host("CustomSlider")
        selected = [{"url": IMAGES[1]["url"], "name": "新名称"}, {"url": IMAGES[0]["url"]}]
        action = self.ready(compile_changes([change("轮播图片", selected)], context))[0]
        self.assertEqual(action["payload"]["value"], selected)
        applied = self.apply_action(context, action)
        self.assertEqual(applied["props"]["images"], [{**IMAGES[1], "name": "新名称"}, IMAGES[0]])
        self.assertEqual(applied["props"]["images"][1]["privateMetadata"], {"keep": True})
        self.assertEqual(compile_changes([change("轮播图片", [{"url": item["url"]} for item in IMAGES])], context)["status"], "no_change")
        renamed = self.ready(compile_changes([change("轮播图片", [{"url": IMAGES[0]["url"], "name": ""}])], context))[0]
        self.assertEqual(renamed["payload"]["value"], [{"url": IMAGES[0]["url"], "name": "A.png"}])
        self.assertEqual(self.apply_action(context, renamed)["props"]["images"][0]["name"], "A.png")
        for op in ("clear", "reset"):
            applied = self.apply_action(context, self.ready(compile_changes([change("图片添加", operation=op)], context))[0])
            self.assertEqual(applied["props"]["images"], [])
        for value in ([{"url": "https://new/image.png"}], [{"url": IMAGES[0]["url"], "headers": {}}], [{"url": IMAGES[0]["url"]}] * 2, None, "url"):
            self.rejected(compile_changes([change("轮播图片", value)], context))
        context["currentSchema"]["fields"][0]["props"]["images"] = [IMAGES[0], IMAGES[0]]
        self.rejected(compile_changes([change("轮播图片", [{"url": IMAGES[0]["url"]}])], context))
        self.ready(compile_changes([change("轮播图片", operation="clear")], context))
        context["currentSchema"]["fields"][0]["props"]["images"] = "/legacy-image.png"
        self.ready(compile_changes([change("轮播图片", [{"url": "/legacy-image.png", "name": "已存图片"}])], context))

    def test_carousel_speed_effect_helper_storage_and_defaults(self):
        context = media_host("CustomSlider")
        props = context["currentSchema"]["fields"][0]["props"]
        props["access"] = {"visible": True, "editable": True, "required": True}
        for prop, value in (("切换速度", 0.1), ("轮播效果", "vertical"), ("隐藏标题", True)):
            action = self.ready(compile_changes([change(prop, value)], context))[0]
            applied = self.apply_action(context, action)
            self.assertEqual(applied["props"]["access"], props["access"])
        action = self.ready(compile_changes([change("显示", False)], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": True})
        applied = self.apply_action(context, action)
        self.assertEqual(applied["props"]["access"], {"visible": False, "editable": False, "required": False, "forbidManualInput": False})
        self.assertIs(applied["props"]["display"], True)
        self.assertIs(applied["props"]["required"], False)
        rules = COMPONENTS.get_component_rules("CustomSlider")
        self.assertEqual(rules.property_storage("display"), "access.visible")
        for prop, value in (("speed", 0), ("speed", 0.09), ("speed", False), ("speed", "3"), ("speed", float("nan")), ("effect", "slide")):
            self.rejected(compile_changes([change(prop, value)], context))
        props.update(speed=1, effect="fade", display=False)
        props["access"]["visible"] = False
        for prop in ("speed", "effect", "display"):
            action = self.ready(compile_changes([change(prop, operation="reset")], context))[0]
            self.assertNotIn("value", action["payload"])
        actions = self.ready(compile_changes([change("自定义标题", True), change("自定义标题文字", "新闻")], context))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(compile_changes([change("自定义标题", True, selected=False), change("自定义标题文字", "新闻")], context), "SELECTION_DEPENDENCY")

    def test_compound_handlers_and_schema_required_even_clear_reset_wrong_families(self):
        for component, prop, value in (("ImageUpload", "defaultValue", []), ("ImageUpload", "enableDefaultValue", False), ("CustomSlider", "images", [])):
            for op in ("set", "clear", "reset"):
                for missing in ("handlerId", "valueSchema"):
                    context = media_host(component)
                    del context["capabilities"]["components"][component]["properties"][prop][missing]
                    self.rejected(compile_changes([change(prop, value, op)], context), "MISSING_COMPOUND_HANDLER")
                for handler in ("scalar.v1", "option-patches.v1", "attachment-default.test-only", "image-upload-default-list.test-only" if component == "CustomSlider" else "custom-slider-images.test-only", "image-upload-default-toggle.test-only" if prop == "defaultValue" else "image-upload-default-list.test-only" if prop == "enableDefaultValue" else "image-upload-default-toggle.test-only"):
                    context = media_host(component)
                    context["capabilities"]["components"][component]["properties"][prop]["handlerId"] = handler
                    self.rejected(compile_changes([change(prop, value, op)], context), "MISSING_COMPOUND_HANDLER")
                for schema in ({"type": "string"}, {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": None, "required": None}}):
                    context = media_host(component)
                    context["capabilities"]["components"][component]["properties"][prop]["valueSchema"] = schema
                    self.rejected(compile_changes([change(prop, value, op)], context), "MISSING_COMPOUND_HANDLER")

    def test_query_copy_permissions_missing_false_zero_empty_stored(self):
        for component, prop, source_value in (("ImageUpload", "uploadQuantityLimit", 7), ("CustomSlider", "speed", 1)):
            context = media_host(component)
            source = deepcopy(context["currentSchema"]["fields"][0])
            source.update(id="b")
            source["props"].update(name="source", **{prop: source_value})
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            action = self.ready(compile_changes([change(prop, operation="copy", source_node_id="b", source_property=prop)], context))[0]
            self.assertEqual(action["payload"]["value"], source_value)
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(compile_changes([change(prop, operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")
            context["nodePolicies"]["b"].pop("canRead")
            list_prop = "defaultValue" if component == "ImageUpload" else "images"
            self.rejected(compile_changes([change(list_prop, operation="copy", source_node_id="b")], context))
            props = context["currentSchema"]["fields"][0]["props"]
            for key, value in ((prop, 0), ("titleHidden" if component == "CustomSlider" else "hideImageTitle", False), (list_prop, [])):
                props["hideTitle" if key == "titleHidden" else key] = value
                query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": key}}
                row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
                self.assertEqual(row["stored"], {"exists": True, "value": value})
                self.assertEqual(row["resolvedValue"], value)
            if component == "CustomSlider":
                props["display"] = False
                props["access"] = {}
                query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "显示"}}
                row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
                self.assertEqual(row["stored"], {"exists": False})
                self.assertIs(row["resolvedValue"], True)
                props["access"]["visible"] = False
                row = compile_changes([query], context, "property_query")["presentation"]["items"][0]
                self.assertEqual(row["stored"], {"exists": True, "value": False})

    def test_four_modes_generation_raw_actions_and_batch_failure_are_bounded(self):
        for component, prop, value in (("ImageUpload", "hideImageTitle", True), ("CustomSlider", "speed", 0.5)):
            self.ready(compile_changes([change(prop, value)], media_host(component)))
            for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
                context = media_host(component)
                context["canvas"].update(deviceMode=device, layoutMode=layout)
                self.rejected(compile_changes([change(prop, value)], context))
                query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": prop}}
                self.rejected(compile_changes([query], context, "property_query"))
                self.rejected(compile_changes([change(prop, operation="copy", source_node_id="a")], context))
                context["history"] = {"current": {"canUndo": True, "transactionId": "media-tx", "revision": "r1"}}
                undo = {"capability": "form.property.undo", "slots": {"transaction_id": "media-tx"}}
                self.rejected(compile_changes([undo], context, "property_undo"))
            context = media_host(component)
            for key in ("supported",):
                context["capabilities"]["components"][component][key] = False
                self.rejected(compile_changes([change(prop, value)], context))
                del context["capabilities"]["components"][component][key]
            self.rejected(compile_changes([change(prop, value), change("watermark", True)], context))
            context["capabilities"]["supportedActions"] = ["form.update_component"]
            context["capabilities"]["components"][component]["writableProps"] = [prop]
            raw = {"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {prop: value}}}}
            result = compile_changes([raw], context, "form_actions")
            self.rejected(result)


class MediaConversionModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_real_request_passes_model_catalog_and_compiler_without_upload_service(self):
        for component, request, items in (("ImageUpload", "图片上传改为卡片，隐藏图片标题", [change("上传类型", "card"), change("隐藏图片标题", True)]), ("CustomSlider", "轮播图切换速度改为0.5秒，轮播效果改为淡入淡出", [change("切换速度", 0.5), change("轮播效果", "fade")])):
            context = SimpleNamespace(inputs=request, context=media_host(component), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))
            async def generate(**kwargs):
                data = kwargs["input_data"]
                self.assertEqual(data["user_input"], request)
                for item in items:
                    self.assertIn(item["slots"]["property"], str(data))
                return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, *items]}, None)
            context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
            context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
            context.inputs = (await self.agent.collect_guidance(context))["output"]
            proposal = (await self.agent.generate_confirmed_proposal(context))["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "ready", proposal)
            self.assertEqual(len(proposal["actions"]), 2)
            context.clarification.request.assert_not_awaited()
