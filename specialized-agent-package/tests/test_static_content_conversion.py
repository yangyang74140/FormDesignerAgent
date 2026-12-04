"""Independent source inventory: three helper metas, setters and four render paths."""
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
PARAGRAPH = load_compiler_module("components.definitions.CustomParagraph")
COMMON = {"label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字", "display": "显示", "titleHidden": "隐藏标题"}
# Authored from BASE/LAYOUT candidates filtered by the three helper meta files.
SOURCE = {
    "CustomText": {**COMMON, "content": "内容", "textAlign": "文字对齐方式"},
    "Divider": {**COMMON, "dividerType": "分割线类型", "dividerColor": "分割线颜色"},
    "CustomParagraph": {**COMMON, "content": "段落内容", "paragraphType": "段落样式", "backgroundColor": "背景颜色", "fontColor": "文字颜色", "borderColor": "兼容文字颜色"},
}
LABELS = {"CustomText": "文本", "Divider": "分割线", "CustomParagraph": "描述文本"}
DEFAULTS = {
    "CustomText": {"label": "文本", "content": "文本", "textAlign": "left", "display": True},
    "Divider": {"label": "分割线", "dividerType": "solid", "dividerColor": "#DFE2E7", "display": True},
    "CustomParagraph": {"label": "描述文字", "content": "描述文字", "paragraphType": "blue"},
}
EXCLUDED = ("description", "descriptionDisplay", "required", "requiredMessage", "edit", "disableManualEdit", "readOnlyDisplay", "titleAlign", "titlePosition", "size", "relatedField", "defaultValue", "value", "functionFormula", "monitoredFields", "monitoredType")


def static_host(component="CustomText"):
    # Test-only authorization. Real createPropertyDefinitions() has none of these helpers.
    definitions = {name: {"operations": ["set", "clear", "unset", "reset", "copy", "query"], "allowUnset": True} for name in SOURCE[component]}
    if component == "CustomParagraph":
        definitions["paragraphType"].update(valueSchema={"type": "string", "enum": ["blue", "green", "red", "orange", "darkBlue", "grey"]}, handlerId="paragraph-theme.test-only")
    props = {**DEFAULTS[component], "enableCustomTitle": False, "customTitle": "", "hideTitle": False,
             "name": "display_helper", "access": {"visible": False, "editable": True, "required": True, "forbidManualInput": True}}
    return {
        "target": {"schemaId": "static-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": component, "componentCategory": "helper", "props": props}], "props": {"textAlign": "right"}},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "static-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"], "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"], "components": {component: {"properties": definitions}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_static(items, context=None, component="CustomText", kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], static_host(component) if context is None else context)


def describe(component, prop=None, context=None):
    slots = {"component_name": LABELS[component]}
    if prop is not None:
        slots["property"] = prop
    return compile_static([{"capability": "form.component.describe", "slots": slots}], context=context or {}, kind="component_description")


class StaticContentConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def apply(self, component, node, action, context):
        payload = action["payload"]
        rules = COMPONENTS.get_component_rules(component)
        definition = context["capabilities"]["components"][component]["properties"][payload["property"]]
        after = {"exists": True, "value": payload["value"]} if payload["operation"] in {"set", "copy"} else rules.after(node, payload["property"], payload["operation"], {}, definition)
        rules.simulate(node, payload["property"], after)
        return node

    def test_source_inventory_and_every_registered_name(self):
        for component, expected in SOURCE.items():
            self.assertEqual(COMPONENTS.property_names(component), set(expected))
            self.assertNotIn(component, COMPONENTS.FLOW_COMPONENTS)
            self.assertEqual(COMPONENTS.COMPONENT_LABELS[component], LABELS[component])
            rules = COMPONENTS.get_component_rules(component)
            for prop, label in expected.items():
                with self.subTest(component=component, prop=prop):
                    self.assertEqual(rules.property_metadata(prop)["label"], label)
                    self.assertEqual(rules.canonical_property(prop), prop)
                    self.assertEqual(rules.canonical_property(label), prop)
                    for alias in rules.properties[prop].aliases:
                        self.assertEqual(rules.canonical_property(alias), prop)
            for prop in EXCLUDED:
                self.assertNotIn(prop, rules.properties)
                self.rejected(compile_static([change(prop, True)], component=component))
        divider = COMPONENTS.get_component_rules("Divider")
        self.assertEqual(divider.property_metadata("dividerType")["options"], [{"value": value, "label": label} for value, label in [("solid", "实线"), ("dashed", "虚线"), ("dotted", "点线"), ("double", "双实线"), ("double-dashed", "双虚线"), ("solid-2", "实线2"), ("solid-3", "实线3")]])
        self.assertEqual(COMPONENTS.get_component_rules("CustomText").property_metadata("textAlign")["options"], [{"value": "left", "label": "左对齐"}, {"value": "center", "label": "居中"}, {"value": "right", "label": "右对齐"}])
        self.assertEqual(COMPONENTS.get_component_rules("CustomParagraph").property_metadata("paragraphType")["options"], [{"value": value, "label": value} for value in ["blue", "green", "red", "orange", "darkBlue", "grey"]])
        self.assertEqual(len(COMPONENTS.FLOW_COMPONENTS), 10)

    def test_helper_display_uses_access_authority_and_preserves_legacy_gate(self):
        for component in SOURCE:
            context = static_host(component)
            node = context["currentSchema"]["fields"][0]
            before = deepcopy(context)
            actions = self.ready(compile_static([change("显示", True)], context))
            self.assertEqual(actions[0]["preconditions"]["before"], {"exists": True, "value": False})
            candidate = self.apply(component, deepcopy(node), actions[0], context)
            self.assertTrue(candidate["props"]["access"]["visible"])
            self.assertEqual(candidate["props"].get("display"), node["props"].get("display"))
            self.assertEqual(context, before)
            self.assertEqual(COMPONENTS.get_component_rules(component).property_storage("display"), "access.visible")
            context["currentSchema"]["fields"][0]["props"]["access"].pop("visible")
            query = compile_static([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "显示"}}], context, kind="property_query")
            self.assertEqual(query["presentation"]["items"][0]["resolvedValue"], True)
            self.assertEqual(query["presentation"]["items"][0]["stored"], {"exists": False})

    def test_helper_old_display_gate_is_not_silently_removed(self):
        for component in ("CustomText", "CustomParagraph"):
            context = static_host(component)
            context["currentSchema"]["fields"][0]["props"]["display"] = False
            self.rejected(compile_static([change("显示", True)], context), "HELPER_DISPLAY_SHADOWED")
            context["currentSchema"]["fields"][0]["props"]["access"]["visible"] = True
            action = self.ready(compile_static([change("显示", False)], context))[0]
            candidate = self.apply(component, deepcopy(context["currentSchema"]["fields"][0]), action, context)
            self.assertFalse(candidate["props"]["display"])
            self.assertEqual(candidate["props"]["access"], {"visible": False, "editable": False, "required": False, "forbidManualInput": False})

    def test_common_names_write_reset_and_title_dependencies(self):
        for component in SOURCE:
            context = static_host(component)
            items = [change("字段标题", "新标题"), change("自定义标题", True), change("自定义标题文字", "显示标题"), change("隐藏标题", True)]
            actions = self.ready(compile_static(items, context))
            self.assertEqual([action["payload"]["property"] for action in actions], ["label", "enableCustomTitle", "customTitle", "titleHidden"])
            self.assertEqual(actions[2]["dependsOn"], [actions[1]["actionId"]])
            items[1]["slots"]["selected"] = False
            self.rejected(compile_static(items, context), "SELECTION_DEPENDENCY")
            context["currentSchema"]["fields"][0]["props"]["label"] = "旧标题"
            action = self.ready(compile_static([change("字段标题", operation="reset")], context))[0]
            candidate = self.apply(component, deepcopy(context["currentSchema"]["fields"][0]), action, context)
            self.assertEqual(candidate["props"]["label"], DEFAULTS[component]["label"])
            self.rejected(compile_static([change("数据库字段名称", "new")], context), "FORBIDDEN_PROPERTY")

    def test_shared_helper_users_keep_field_access_semantics_separate(self):
        for component in ("CustomButton", "CustomSlider"):
            rules = COMPONENTS.get_component_rules(component)
            node = {"props": {"display": False, "access": {"visible": True, "editable": True}}}
            self.assertEqual(rules.snapshot(node, "display"), {"exists": True, "value": True})
            rules.simulate(node, "display", {"exists": True, "value": False})
            self.assertFalse(node["props"]["display"])
            self.assertEqual(node["props"]["access"], {"visible": False, "editable": False, "required": False, "forbidManualInput": False})
        rules = COMPONENTS.get_component_rules("Input")
        node = {"props": {"display": False, "access": {"visible": True, "editable": True}}}
        self.assertEqual(rules.snapshot(node, "display"), {"exists": True, "value": True})
        rules.simulate(node, "display", {"exists": True, "value": False})
        self.assertFalse(node["props"]["access"]["visible"])
        self.assertFalse(node["props"]["access"]["editable"])

    def test_custom_text_align_is_content_not_title_and_conflicts_normalize(self):
        context = static_host()
        for name in ("textAlign", "文字对齐方式", "正文对齐", "内容对齐"):
            actions = self.ready(compile_static([change(name, "center")], context))
            self.assertEqual(actions[0]["payload"]["property"], "textAlign")
        self.rejected(compile_static([change("textAlign", "center"), change("文字对齐方式", "right")]), "PROPERTY_CONFLICT")
        self.rejected(compile_static([change("titleAlign", "left")]))
        self.rejected(compile_static([change("文字对齐方式", "justify")]))
        node = context["currentSchema"]["fields"][0]
        node["props"].pop("textAlign")
        result = compile_static([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "文字对齐方式"}}], context, kind="property_query")
        row = result["presentation"]["items"][0]
        self.assertEqual((row["stored"], row["source"], row["resolvedValue"]), ({"exists": False}, "default", "left"))

    def test_content_is_bounded_and_html_rejects_active_resources(self):
        safe = ["普通文本\n第二行", "", "<p><br></p>", '<p style="text-align: center; color: #123456"><strong>标题</strong></p>', '<table><tbody><tr><td colspan="2">表格</td></tr></tbody></table>', '<pre><code class="language-js">alert(&quot;仅作代码文字&quot;)</code></pre>', '<p><a href="https://example.com/docs" target="_blank" rel="noopener noreferrer">资料</a></p>']
        for content in safe:
            self.assertEqual(self.ready(compile_static([change("内容", content)]))[0]["payload"]["value"], content)
        unsafe = ['<script>alert(1)</script>', '<img src="https://x/a.png">', '<svg onload="alert(1)"></svg>', '<p onclick="alert(1)">文字</p>', '<a href="java&#115;cript:alert(1)">链接</a>', '<a href="data:text/html,x">链接</a>', '<a href="//x">链接</a>', '<p style="background-image:url(https://x)">文字</p>', '<p style="color:expression(x)">文字</p>', '<iframe src="https://x"></iframe>', '<p><strong>不闭合</p>', '<!--comment-->', '<!DOCTYPE html>', '<p data-unknown="x">未知</p>']
        unsafe.extend(['<p>正文</p><img src=x onerror=alert(1)', '<p>正文</p><script', '<ul><li><input type="checkbox">交互待办</li></ul>', '<div data-w-e-type="todo">未核验序列化</div>'])
        for content in unsafe:
            with self.subTest(content=content):
                self.rejected(compile_static([change("内容", content)]), "UNSAFE_RICH_TEXT")
        for invalid in ({"formulaContent": "x"}, ["x"], None, True):
            self.rejected(compile_static([change("内容", invalid)]))
        self.ready(compile_static([change("段落内容", "😀" * 100)], component="CustomParagraph"))
        self.rejected(compile_static([change("段落内容", "😀" * 101)], component="CustomParagraph"))
        self.rejected(compile_static([change("段落内容", "字" * 201)], component="CustomParagraph"))
        self.ready(compile_static([change("段落内容", "<script>只是文字</script>")], component="CustomParagraph"))

    def test_color_values_line_types_and_invalid_types(self):
        for prop, component in (("dividerColor", "Divider"), ("backgroundColor", "CustomParagraph"), ("fontColor", "CustomParagraph"), ("borderColor", "CustomParagraph")):
            for color in ("#123", "#1234", "#123456", "#12345678", ""):
                self.ready(compile_static([change(prop, color)], component=component))
            for color in ("red", "url(x)", "var(--x)", "javascript:x", {}, None, 0, "#12", " #fff "):
                self.rejected(compile_static([change(prop, color)], component=component))
        for value in ("solid", "dashed", "dotted", "double", "double-dashed", "solid-2", "solid-3"):
            context = static_host("Divider")
            context["currentSchema"]["fields"][0]["props"]["dividerType"] = "old"
            self.ready(compile_static([change("分割线类型", value)], context))
        for invalid in (1, None, "solid2", "dashed-2"):
            self.rejected(compile_static([change("dividerType", invalid)], component="Divider"))

    def test_clear_reset_unset_copy_and_no_change_keep_distinct_states(self):
        for component, prop, old, expected in (("CustomText", "content", "旧", "文本"), ("Divider", "dividerColor", "#123", "#DFE2E7"), ("CustomParagraph", "content", "旧", "描述文字")):
            context = static_host(component)
            node = context["currentSchema"]["fields"][0]
            node["props"][prop] = old
            for operation, value in (("clear", ""), ("reset", expected)):
                action = self.ready(compile_static([change(prop, operation=operation)], context))[0]
                self.assertNotIn("value", action["payload"])
                self.assertEqual(self.apply(component, deepcopy(node), action, context)["props"][prop], value)
            action = self.ready(compile_static([change(prop, operation="unset")], context))[0]
            self.assertNotIn(prop, self.apply(component, deepcopy(node), action, context)["props"])
            other = deepcopy(node)
            other["id"] = "b"
            other["props"][prop] = "副本" if prop == "content" else "#456"
            context["currentSchema"]["fields"].append(other)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            action = self.ready(compile_static([change(prop, operation="copy", source_node_id="b")], context))[0]
            self.assertEqual(action["payload"]["value"], other["props"][prop])
            self.assertEqual(action["payload"]["sourceSnapshot"]["stored"], {"exists": True, "value": other["props"][prop]})
            context["nodePolicies"]["b"]["canRead"] = False
            self.rejected(compile_static([change(prop, operation="copy", source_node_id="b")], context), "QUERY_UNSUPPORTED")
        self.assertEqual(compile_static([change("content", "文本")])["status"], "no_change")
        self.rejected(compile_static([change("字段标题", "   ")]))
        self.rejected(compile_static([change("字段标题", operation="clear")]), "TITLE_REQUIRED")

    def test_theme_clears_colors_atomically_and_color_overrides_depend_on_it(self):
        context = static_host("CustomParagraph")
        node = context["currentSchema"]["fields"][0]
        node["props"].update(backgroundColor="#111", fontColor="#222", borderColor="#333")
        action = self.ready(compile_static([change("段落样式", "green")], context))[0]
        candidate = self.apply("CustomParagraph", deepcopy(node), action, context)
        for key in ("backgroundColor", "fontColor", "borderColor"):
            self.assertNotIn(key, candidate["props"])
        self.assertEqual(candidate["props"]["paragraphType"], "green")
        batch = [change("段落样式", "green"), change("文字颜色", "#123")]
        actions = self.ready(compile_static(batch, context))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        batch[0]["slots"]["selected"] = False
        self.rejected(compile_static(batch, context), "SELECTION_DEPENDENCY")
        self.rejected(compile_static([change("文字颜色", "#123"), change("段落样式", "green")], context), "SEMANTIC_CONFLICT")
        definition = context["capabilities"]["components"]["CustomParagraph"]["properties"]["paragraphType"]
        for invalid in ({}, {"handlerId": "scalar.v1", "valueSchema": {"type": "string"}}):
            context["capabilities"]["components"]["CustomParagraph"]["properties"]["paragraphType"] = {"operations": ["set", "reset"], **invalid}
            self.rejected(compile_static([change("段落样式", "green")], context), "MISSING_COMPOUND_HANDLER")
        context["capabilities"]["components"]["CustomParagraph"]["properties"]["paragraphType"] = definition
        self.rejected(compile_static([change("段落样式", "pink")], context))
        # Re-selecting the current theme still executes the panel's color-clearing linkage.
        for operation in ("set", "reset", "unset"):
            same_theme = static_host("CustomParagraph")
            same_theme["currentSchema"]["fields"][0]["props"]["fontColor"] = "#123"
            item = change("段落样式", "blue", operation=operation)
            action = self.ready(compile_static([item], same_theme))[0]
            candidate = self.apply("CustomParagraph", deepcopy(same_theme["currentSchema"]["fields"][0]), action, same_theme)
            self.assertNotIn("fontColor", candidate["props"])
            self.assertEqual(candidate["props"].get("paragraphType", "blue"), "blue")

    def test_every_theme_uses_real_background_and_font_defaults(self):
        expected = {"blue": ("#e5f7ff", "#00a4ee"), "green": ("#e0f7f0", "#1ab081"), "red": ("#fdf4f3", "#f8544b"), "orange": ("#fff1e3", "#fa8c16"), "darkBlue": ("#e3ecfb", "#002fa7"), "grey": ("#f6f7f8", "#dfe2e7")}
        for theme, colors in expected.items():
            context = static_host("CustomParagraph")
            node = context["currentSchema"]["fields"][0]
            node["props"]["paragraphType"] = "old"
            action = self.ready(compile_static([change("段落样式", theme)], context))[0]
            candidate = self.apply("CustomParagraph", deepcopy(node), action, context)
            self.assertEqual(candidate["props"]["paragraphType"], theme)
            for prop, color in zip(("backgroundColor", "fontColor"), colors):
                self.assertEqual(PARAGRAPH.resolve(candidate, prop, context), {"stored": {"exists": False}, "source": "default", "resolvedValue": color})
            context["currentSchema"]["fields"][0] = candidate
            for op in ("clear", "reset", "unset"):
                context["currentSchema"]["fields"][0]["props"]["fontColor"] = "#123"
                action = self.ready(compile_static([change("文字颜色", operation=op)], context))[0]
                result = self.apply("CustomParagraph", deepcopy(context["currentSchema"]["fields"][0]), action, context)
                self.assertEqual(PARAGRAPH.resolve(result, "fontColor", context)["resolvedValue"], colors[1])

    def test_theme_color_resolved_fallback_preserves_missing_and_empty(self):
        context = static_host("CustomParagraph")
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(paragraphType="green", fontColor="", borderColor="#345")
        queries = [{"capability": "form.property.query", "slots": {"node_id": "a", "property": prop}} for prop in ("backgroundColor", "fontColor", "borderColor")]
        result = compile_static(queries, context, kind="property_query")
        self.assertEqual(result["status"], "ready", result)
        rows = result["presentation"]["items"]
        self.assertEqual(rows[0]["stored"], {"exists": False})
        self.assertEqual((rows[0]["source"], rows[0]["resolvedValue"]), ("default", "#e0f7f0"))
        self.assertEqual(rows[1]["stored"], {"exists": True, "value": ""})
        self.assertEqual((rows[1]["source"], rows[1]["resolvedValue"]), ("inherited", "#345"))
        props["fontColor"] = "#456"
        rows = compile_static(queries, context, kind="property_query")["presentation"]["items"]
        self.assertEqual(rows[1]["resolvedValue"], "#456")
        props["borderColor"] = ""
        props["fontColor"] = ""
        rows = compile_static(queries, context, kind="property_query")["presentation"]["items"]
        self.assertEqual(rows[1]["resolvedValue"], "#1ab081")
        context["resolvedProperties"] = {"a": {"fontColor": {"stored": {"exists": True, "value": ""}, "source": "inherited", "resolvedValue": "#123456"}}}
        rows = compile_static(queries, context, kind="property_query")["presentation"]["items"]
        self.assertEqual(rows[1]["resolvedValue"], "#123456")
        context.pop("resolvedProperties")
        other = deepcopy(context["currentSchema"]["fields"][0])
        other["id"] = "b"
        other["props"]["paragraphType"] = "red"
        context["currentSchema"]["fields"].append(other)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        action = self.ready(compile_static([change("fontColor", operation="copy", source_node_id="b")], context))[0]
        self.assertEqual(action["payload"]["value"], "#f8544b")
        self.assertEqual(action["payload"]["sourceSnapshot"]["stored"], {"exists": True, "value": ""})

    def test_knowledge_does_not_read_values_or_require_query_and_labels_are_complete(self):
        for component in SOURCE:
            context = static_host(component)
            context["nodePolicies"]["a"]["canRead"] = False
            for definition in context["capabilities"]["components"][component]["properties"].values():
                definition.update(operations=["set"], readable=False)
            context["currentSchema"]["fields"][0]["props"]["label"] = "private-static-current"
            result = describe(component, context=context)
            self.assertEqual(result["status"], "no_change", result)
            assert_non_executable(self, result)
            for prop, label in SOURCE[component].items():
                self.assertIn(f"`{prop}`", result["summary"])
                self.assertIn(label, result["summary"])
                self.assertEqual(describe(component, label)["status"], "no_change")
            self.assertNotIn("private-static-current", result["summary"])
            self.rejected(compile_static([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "label"}}], context, kind="property_query"), "QUERY_UNSUPPORTED")
        text = describe("CustomParagraph")["summary"]
        for term in ("fontColor", "borderColor", "清除", "UTF-16", "PC Flow"):
            self.assertIn(term, text)

    def test_model_names_do_not_create_permissions_and_modes_stay_restricted(self):
        for component in SOURCE:
            context = static_host(component)
            props = context["capabilities"]["components"][component]["properties"]
            props["label"]["label"] = "旧标题"
            props["display"]["valueSchema"] = {"type": "boolean", "enum": [False]}
            original = deepcopy(context)
            visible = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]
            self.assertEqual(visible["label"]["label"], "字段标题")
            self.assertEqual(context, original)
            del props["label"]
            self.rejected(compile_static([change("字段标题", "新")], context), "UNSUPPORTED_PROPERTY")
            for mode in (("mobile", "flow"), ("pc", "grid"), ("mobile", "grid")):
                blocked = static_host(component)
                blocked["canvas"].update(deviceMode=mode[0], layoutMode=mode[1])
                self.rejected(compile_static([change("显示", False)], blocked))
            blocked = static_host(component)
            del blocked["capabilities"]["components"][component]
            self.rejected(compile_static([change("显示", False)], blocked))
            blocked = static_host(component)
            blocked["capabilities"]["components"][component]["properties"]["display"]["supported"] = False
            self.rejected(compile_static([change("显示", False)], blocked))
            blocked = static_host(component)
            blocked["nodePolicies"]["a"]["writable"] = False
            self.rejected(compile_static([change("显示", False)], blocked))


class StaticContentModelTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_normal_handler_model_path_exposes_static_catalog_and_compiles_chinese_name(self):
        request = "把文本的内容改成更新的正文"
        context = SimpleNamespace(inputs=request, context=static_host(), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))
        generated = []

        async def generate(**kwargs):
            generated.append(kwargs["input_data"])
            self.assertEqual(kwargs["input_data"]["user_input"], request)
            return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("内容", "更新的正文")]}, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        output = await self.agent.generate_confirmed_proposal(context)
        proposal = output["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["property"], "content")
        self.assertIn("内容", str(generated))
        self.assertIn("CustomText", str(generated))
        context.clarification.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
