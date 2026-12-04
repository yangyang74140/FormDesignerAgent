"""Button inventory independently transcribed from helper metadata and event setter."""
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

# button.meta.ts keeps five shared semantics, protects name, then adds six button fields.
SOURCE_SEMANTICS = {
    "label": "字段标题", "enableCustomTitle": "自定义标题", "customTitle": "自定义标题文字",
    "display": "显示", "titleHidden": "隐藏标题", "buttonText": "按钮文字", "type": "按钮类型",
    "size": "按钮尺寸", "buttonStatus": "按钮状态", "buttonColor": "按钮颜色", "onClick": "按钮事件",
}
EVENT_EMPTY = {"executeEvent": []}
EVENT_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "executeEvent": {"type": "array", "maxItems": 0, "items": {"type": "object", "additionalProperties": False, "properties": {}}},
}, "required": ["executeEvent"]}
# Independently transcribed event-setter external/customize shape with test-only limits.
STATIC_EVENT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["executeEvent"], "properties": {
    "executeEvent": {"type": "array", "maxItems": 100, "items": {
        "type": "object", "additionalProperties": False, "required": ["type", "actionType", "entity"], "properties": {
            "id": {"type": "string", "minLength": 1, "maxLength": 100},
            "type": {"type": "string", "enum": ["customize"]},
            "actionType": {"type": "string", "enum": ["openPage"]},
            "name": {"type": "string", "maxLength": 50},
            "entity": {"type": "object", "additionalProperties": False, "required": ["linkType", "openMode", "external"], "properties": {
                "isOpen": {"type": "boolean"},
                "linkType": {"type": "string", "enum": ["external"]},
                "openMode": {"type": "string", "enum": ["current", "new", "modal", "drawer"]},
                "width": {"type": "string", "maxLength": 20}, "height": {"type": "string", "maxLength": 20},
                "widthUnit": {"type": "string", "enum": ["px", "%"]}, "heightUnit": {"type": "string", "enum": ["px", "%"]},
                "external": {"type": "object", "additionalProperties": False, "required": ["url"], "properties": {
                    "url": {"type": "string", "maxLength": 2048},
                    "params": {"type": "array", "maxItems": 100, "items": {
                        "type": "object", "additionalProperties": False, "required": ["valueType", "customizeField", "customizeData"], "properties": {
                            "id": {"type": "string", "maxLength": 100}, "valueType": {"type": "string", "enum": ["customize"]},
                            "customizeField": {"type": "string", "maxLength": 100}, "customizeData": {"type": "string", "maxLength": 2000},
                        },
                    }},
                }},
            }},
        },
    }},
}}


def button_host():
    # Test-only authorization. Actual createPropertyDefinitions() has no CustomButton entry.
    definitions = {name: {"operations": ["set", "clear", "reset", "copy", "query"]} for name in SOURCE_SEMANTICS}
    definitions["onClick"].update(handlerId="button-static-event.test-only", valueSchema=deepcopy(STATIC_EVENT_SCHEMA))
    return {
        "target": {"schemaId": "button-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "currentSchema": {"fields": [{"id": "a", "componentName": "CustomButton", "componentCategory": "helper", "props": {
            "label": "按钮", "name": "submit_button", "enableCustomTitle": False, "customTitle": "",
            "buttonText": "按钮", "type": "normal", "size": "large", "buttonStatus": "normal",
            "access": {"required": False, "visible": True, "editable": False, "forbidManualInput": False},
        }}]},
        "selection": {"nodeId": "a"},
        "capabilities": {"catalogVersion": "button-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"], "supportedActionVersions": ["form_change_actions.v1"],
            "components": {"CustomButton": {"properties": definitions}}},
        "nodePolicies": {"a": {"system": False, "saved": False, "disabledName": False, "writable": True}},
    }


def compile_changes(items, context=None, kind="property_changes"):
    return compile_items([{"capability": "proposal.begin", "slots": {"result_kind": kind, "request_intent": "other"}}, *items], button_host() if context is None else context)


def static_event(mode="current", url="https://example.com/docs?lang=zh#guide", **entity_changes):
    # EventSetterPanel + ParamsConfig's actual static external branch, not a new IR.
    entity = {"linkType": "external", "openMode": mode, "isOpen": True, "external": {"url": url, "params": [
        {"id": "p1", "valueType": "customize", "customizeField": "from", "customizeData": "设计器"},
    ]}, **entity_changes}
    return {"executeEvent": [{"id": "event1", "type": "customize", "actionType": "openPage", "name": "查看帮助", "entity": entity}]}


class ButtonConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], {"unsupported", "needs_clarification"}, result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_inventory_names_options_and_excluded_shared_candidates(self):
        self.assertEqual(COMPONENTS.property_names("CustomButton"), set(SOURCE_SEMANTICS))
        rules = COMPONENTS.get_component_rules("CustomButton")
        for prop, label in SOURCE_SEMANTICS.items():
            with self.subTest(prop=prop):
                self.assertEqual(rules.property_metadata(prop)["label"], label)
                self.assertEqual(rules.canonical_property(label), prop)
                for alias in rules.properties[prop].aliases:
                    self.assertEqual(rules.canonical_property(alias), prop)
        self.assertEqual(rules.property_metadata("size")["options"], [{"value": "small", "label": "小"}, {"value": "medium", "label": "中"}, {"value": "large", "label": "大"}])
        self.assertEqual(rules.property_metadata("buttonStatus")["options"], [{"value": "normal", "label": "普通"}, {"value": "disabled", "label": "禁用"}])
        self.assertEqual(rules.property_metadata("type")["options"], [{"value": "primary", "label": ""}, {"value": "normal", "label": ""}, {"value": "text", "label": ""}])
        self.assertEqual(rules.default("size"), (True, "large"))
        for prop in ("required", "edit", "disableManualEdit", "description", "descriptionDisplay", "readOnlyDisplay", "titleAlign", "titlePosition", "relatedField", "placeholder", "defaultValue", "disabled", "readOnly", "style", "className", "value", "functionFormula", "monitoredFields", "monitoredType"):
            self.assertNotIn(prop, COMPONENTS.property_names("CustomButton"))
            self.rejected(compile_changes([change(prop, True)]))
        self.assertNotIn("CustomButton", COMPONENTS.FLOW_COMPONENTS)
        self.assertNotIn("CustomButton", COMPONENTS.OPTION_COMPONENTS)

    def test_scalar_actions_types_defaults_and_original_immutability(self):
        context = button_host()
        original = deepcopy(context)
        for prop, value in (("按钮文字", "继续"), ("按钮类型", "primary"), ("按钮尺寸", "small"), ("按钮状态", "disabled"), ("按钮颜色", "#123456")):
            action = self.ready(compile_changes([change(prop, value)], context))[0]
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["payload"]["componentName"], "CustomButton")
            self.assertNotIn("after", action)
        self.assertEqual(context, original)
        self.assertEqual(compile_changes([change("按钮状态", "normal")])["status"], "no_change")
        query = compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "按钮颜色"}}], button_host(), "property_query")
        self.rejected(query, "MISSING_RESOLVED_PROPERTY")
        for prop, value in (("buttonText", None), ("buttonText", {}), ("type", "secondary"), ("type", "default"), ("size", "middle"), ("buttonStatus", True), ("buttonStatus", "readonly"), ("buttonColor", "url(https://example.invalid/x)"), ("buttonColor", "red"), ("buttonColor", "#12345")):
            self.rejected(compile_changes([change(prop, value)]))
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(buttonText="旧", type="text", size="small", buttonStatus="disabled", buttonColor="#fff")
        rules = COMPONENTS.get_component_rules("CustomButton")
        for prop, value in (("buttonText", "按钮"), ("type", "normal"), ("size", "large"), ("buttonStatus", "normal"), ("buttonColor", "")):
            self.ready(compile_changes([change(prop, operation="reset")], context))
            self.assertEqual(rules.after(context["currentSchema"]["fields"][0], prop, "reset", {}, {}), {"exists": True, "value": value})
        for prop in ("buttonText", "buttonColor"):
            self.ready(compile_changes([change(prop, operation="clear")], context))
        for prop in ("buttonStatus", "size", "type"):
            self.rejected(compile_changes([change(prop, operation="clear")], context), "CLEAR_UNSUPPORTED")
        for value in ("", "#fff", "#ffff", "#123456", "#12345678"):
            self.ready(compile_changes([change("buttonColor", value)]))
        self.rejected(compile_changes([change("buttonStatus", operation="unset")]), "OPERATION_UNSUPPORTED")

    def test_helper_display_uses_panel_access_and_preserves_legacy_gate(self):
        rules = COMPONENTS.get_component_rules("CustomButton")
        context = button_host()
        node = context["currentSchema"]["fields"][0]
        action = self.ready(compile_changes([change("显示", False)], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": True})
        self.assertEqual(rules.property_storage("display"), "access.visible")
        self.assertEqual(rules.snapshot(node, "display"), {"exists": True, "value": True})
        rules.simulate(node, "display", {"exists": True, "value": False})
        self.assertEqual(node["props"]["access"], {"visible": False, "editable": False, "required": False, "forbidManualInput": False})
        self.assertIs(node["props"]["required"], False)
        self.assertNotIn("display", node["props"])
        action = self.ready(compile_changes([change("显示", True)], context))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": False})
        missing = button_host()
        del missing["currentSchema"]["fields"][0]["props"]["access"]["visible"]
        query = compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "显示"}}], missing, "property_query")
        self.assertEqual(query["presentation"]["items"][0]["resolvedValue"], True)
        self.assertEqual(query["presentation"]["items"][0]["source"], "default")
        access = deepcopy(node["props"]["access"])
        rules.simulate(node, "buttonStatus", {"exists": True, "value": "disabled"})
        self.assertEqual(node["props"]["access"], access)
        node["props"]["display"] = False
        self.rejected(compile_changes([change("显示", True)], context))

    def test_custom_title_dependencies_and_identity_protection(self):
        context = button_host()
        actions = self.ready(compile_changes([change("自定义标题", True), change("自定义标题文字", "发送")], context))
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.rejected(compile_changes([change("自定义标题", True, selected=False), change("自定义标题文字", "发送")]), "SELECTION_DEPENDENCY")
        self.rejected(compile_changes([change("自定义标题文字", "发送")]), "PROPERTY_CONDITION_UNMET")
        self.rejected(compile_changes([change("字段标题", "   ")]))
        self.rejected(compile_changes([change("字段标题", "x" * 51)]))
        self.rejected(compile_changes([change("自定义标题文字", "x" * 51), change("自定义标题", True)]))
        for prop in ("name", "数据库字段名称", "id", "identifiers", "access.visible", "__proto__"):
            self.rejected(compile_changes([change(prop, "forged")]))
        self.rejected(compile_changes([change("按钮文字", "一"), change("按钮内容", "二")]), "PROPERTY_CONFLICT")
        context["nodePolicies"]["a"].update(saved=True, disabledName=True)
        self.ready(compile_changes([change("按钮状态", "disabled")], context))
        self.ready(compile_changes([change("按钮尺寸", "small")], context))

    def test_event_clear_is_bounded_for_set_clear_reset_and_copy(self):
        context = button_host()
        old_event = {"executeEvent": [{"id": "existing", "type": "customize", "actionType": "executeJavaScript", "entity": {"javascriptCode": "legacy source never executed"}}]}
        context["currentSchema"]["fields"][0]["props"]["onClick"] = deepcopy(old_event)
        for operation in ("set", "clear", "reset"):
            action = self.ready(compile_changes([change("按钮事件", EVENT_EMPTY, operation)], context))[0]
            self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": old_event})
            self.assertEqual(action["payload"]["property"], "onClick")
            if operation == "set":
                self.assertEqual(action["payload"]["value"], EVENT_EMPTY)
            else:
                self.assertNotIn("value", action["payload"])
        self.assertEqual(context["currentSchema"]["fields"][0]["props"]["onClick"], old_event)
        for bad in ({}, [], "{\"executeEvent\":[]}", {"value": "{}"}, {"executeEvent": [], "headers": {}}, {"executeEvent": [None]}, {"executeEvent": [], "javascriptCode": "no"}):
            self.rejected(compile_changes([change("按钮事件", bad)]))
        context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"].update(operations=["unset"], allowUnset=True)
        self.rejected(compile_changes([change("按钮事件", operation="unset")], context))

    def test_event_handler_and_schema_required_even_for_clear_reset(self):
        for operation in ("set", "clear", "reset"):
            for missing in ("handlerId", "valueSchema"):
                context = button_host()
                del context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"][missing]
                self.rejected(compile_changes([change("按钮事件", EVENT_EMPTY, operation)], context), "MISSING_COMPOUND_HANDLER")
            for handler in ("scalar.v1", "access.v1", "temporal-format.v1", "temporal-bound.v1", "modeled-default.v1", "option-patches.v1", "select-default.v1"):
                context = button_host()
                context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["handlerId"] = handler
                self.rejected(compile_changes([change("按钮事件", EVENT_EMPTY, operation)], context), "MISSING_COMPOUND_HANDLER")
            for schema in ({"type": "object"}, {"type": "string"}, {"type": "object", "additionalProperties": True, "properties": {"executeEvent": {"type": "array", "maxItems": 0}}, "required": ["executeEvent"]}):
                context = button_host()
                context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["valueSchema"] = schema
                self.rejected(compile_changes([change("按钮事件", EVENT_EMPTY, operation)], context), "MISSING_COMPOUND_HANDLER")

    def test_nonempty_events_differentiate_deferred_forbidden_external_and_unimplemented(self):
        for action, entity, code in (
            ("openPage", {"linkType": "systemPage", "systemPage": {"bindMode": "page", "page": {"pageId": ["guessed"]}}}, "BUTTON_CONFIGURATION_DEFERRED"),
            ("openPage", {"linkType": "systemMenu", "systemMenuId": ["guessed"]}, "BUTTON_CONFIGURATION_DEFERRED"),
            ("executeFlow", {"flow": {"appId": "guessed", "flowDefId": "guessed"}}, "BUTTON_CONFIGURATION_DEFERRED"),
            ("openPage", {"linkType": "external", "external": {"url": "file:///unapproved"}, "openMode": "current"}, "BUTTON_URL_UNSUPPORTED"),
            ("executeJavaScript", {"javascriptCode": "alert(1)"}, "EXPRESSION_FORBIDDEN"),
            ("deleteData", {}, "BUTTON_EVENT_UNSUPPORTED"),
            ("createAndSave", {}, "BUTTON_EVENT_UNSUPPORTED"),
            ("alert", {"message": "静态"}, "BUTTON_EVENT_UNSUPPORTED"),
        ):
            value = {"executeEvent": [{"id": "forged", "type": "customize", "actionType": action, "entity": entity}]}
            self.rejected(compile_changes([change("按钮文字", "不能部分成功"), change("按钮事件", value)]), code)
        for operation in ("set", "clear", "reset"):
            context = button_host()
            context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["default"] = {"executeEvent": [{"actionType": "executeJavaScript", "entity": {"javascriptCode": "no"}}]}
            context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["clearValue"] = {"executeEvent": [{"actionType": "executeJavaScript", "entity": {"javascriptCode": "no"}}]}
            if operation != "set":
                self.rejected(compile_changes([change("按钮事件", EVENT_EMPTY, operation)], context))

    def test_static_external_events_compile_without_interface_or_execution(self):
        context = button_host()
        original = deepcopy(context)
        for mode, dimensions in (("current", {}), ("new", {}), ("modal", {"width": "800", "widthUnit": "px", "height": "75", "heightUnit": "%"}), ("drawer", {"width": "60.5", "widthUnit": "%"})):
            value = static_event(mode, **dimensions)
            action = self.ready(compile_changes([change("按钮事件", value)], context))[0]
            self.assertEqual(action["payload"]["property"], "onClick")
            self.assertEqual(action["payload"]["value"], value)
            self.assertEqual(action["preconditions"]["before"], {"exists": False})
            self.assertEqual(action["action"], "form.apply_property_change")
            self.assertNotIn("after", action)
        self.assertEqual(context, original)
        for mode in ("current", "new"):
            value = static_event(mode, width="", widthUnit="px", height="", heightUnit="px")
            self.assertEqual(self.ready(compile_changes([change("按钮事件", value)]))[0]["payload"]["value"], value)
        value = static_event("drawer", width="500", widthUnit="px", height="", heightUnit="px")
        self.ready(compile_changes([change("按钮事件", value)]))
        for url in ("http://example.com/", "https://example.com:8443/path", "https://8.8.8.8/", "https://[2001:4860:4860::8888]/"):
            self.ready(compile_changes([change("点击事件", static_event(url=url))]))
        value = static_event()
        second = deepcopy(value["executeEvent"][0])
        second.update(id="event2", name="第二条")
        value["executeEvent"].append(second)
        context["currentSchema"]["fields"][0]["props"]["onClick"] = deepcopy(value)
        self.assertEqual(compile_changes([change("onClick", value)], context)["status"], "no_change")
        value["executeEvent"].reverse()
        value["executeEvent"][0]["name"] = "改名"
        value["executeEvent"][0]["entity"]["isOpen"] = False
        action = self.ready(compile_changes([change("onclick", value)], context))[0]
        self.assertEqual(action["payload"]["value"], value)
        self.assertEqual(action["preconditions"]["before"]["value"]["executeEvent"][0]["id"], "event1")

    def test_static_event_url_and_parameter_risk_boundaries(self):
        for url in ("javascript:alert(1)", "data:text/html,test", "file:///path", "/relative", "//example.com", "https://user:password@example.com/", "http://localhost/", "http://127.0.0.1/", "http://10.0.0.1/", "http://169.254.169.254/", "http://[::1]/", "http://2130706433/", "http://127.1/", "https://example.com:0/", "https://example.com:99999/", "https://example.com/a\\\\b", "https://example.com/%0aheader", "https://example.com/?access_token=not-a-real-secret", "https://example.com/#token=value", " https://example.com", "https://example.com/${dynamic}"):
            with self.subTest(url=url):
                self.rejected(compile_changes([change("按钮事件", static_event(url=url))]))
        for field, data in (("token", "value"), ("password", "value"), ("Authorization", "value"), ("api_key", "value"), ("from", "${field}"), ("from", "{{formula}}"), ("from", "eval(1)"), ("from", "Bearer not-a-real-secret"), ("from", ""), ("中文", "value")):
            value = static_event()
            value["executeEvent"][0]["entity"]["external"]["params"][0].update(customizeField=field, customizeData=data)
            self.rejected(compile_changes([change("按钮事件", value)]))
        for additional in ({"paramName": "系统参数"}, {"formField": "id"}, {"headers": {}}, {"valueType": "formField"}):
            value = static_event()
            value["executeEvent"][0]["entity"]["external"]["params"][0].update(additional)
            self.rejected(compile_changes([change("按钮事件", value)]))
        value = static_event()
        value["executeEvent"][0]["entity"]["external"]["params"] *= 2
        self.rejected(compile_changes([change("按钮事件", value)]), "BUTTON_PARAM_CONFLICT")
        value = static_event()
        value["executeEvent"] *= 2
        self.rejected(compile_changes([change("按钮事件", value)]), "BUTTON_EVENT_ID_CONFLICT")
        value = static_event()
        value["executeEvent"][0]["entity"]["javascriptCode"] = "forbidden"
        self.rejected(compile_changes([change("按钮事件", value)]), "EXPRESSION_FORBIDDEN")
        value = static_event()
        value["executeEvent"][0]["entity"]["systemPage"] = {}
        self.rejected(compile_changes([change("按钮事件", value)]))
        for action, entity, code in (("openPage", {"linkType": "systemMenu"}, "BUTTON_CONFIGURATION_DEFERRED"), ("executeJavaScript", {"isOpen": False, "javascriptCode": "forbidden"}, "EXPRESSION_FORBIDDEN")):
            value = static_event()
            value["executeEvent"].append({"type": "customize", "actionType": action, "entity": entity})
            self.rejected(compile_changes([change("按钮文字", "不部分成功"), change("按钮事件", value)]), code)

    def test_static_event_limits_optional_identity_and_inert_events(self):
        value = static_event()
        event = value["executeEvent"][0]
        del event["id"]
        del event["name"]
        del event["entity"]["isOpen"]
        del event["entity"]["external"]["params"]
        self.ready(compile_changes([change("按钮事件", value)]))
        value["executeEvent"] = [deepcopy(event) for _ in range(100)]
        self.ready(compile_changes([change("按钮事件", value)]))
        value["executeEvent"].append(deepcopy(event))
        self.rejected(compile_changes([change("按钮事件", value)]))
        value = static_event()
        entity = value["executeEvent"][0]["entity"]
        entity["external"]["params"] = [{"id": "p" + str(i), "valueType": "customize", "customizeField": "p" + str(i), "customizeData": "value"} for i in range(100)]
        self.ready(compile_changes([change("按钮事件", value)]))
        entity["external"]["params"].append({"valueType": "customize", "customizeField": "extra", "customizeData": "value"})
        self.rejected(compile_changes([change("按钮事件", value)]))
        for length in (50, 51):
            value = static_event()
            value["executeEvent"][0]["name"] = "名" * length
            result = compile_changes([change("按钮事件", value)])
            (self.ready if length == 50 else self.rejected)(result)
        for length in (2000, 2001):
            value = static_event()
            value["executeEvent"][0]["entity"]["external"]["params"][0]["customizeData"] = "a" * length
            result = compile_changes([change("按钮事件", value)])
            (self.ready if length == 2000 else self.rejected)(result)
        for length in (2048, 2049):
            prefix = "https://example.com/"
            result = compile_changes([change("按钮事件", static_event(url=prefix + "a" * (length - len(prefix))))])
            (self.ready if length == 2048 else self.rejected)(result)
        value = static_event(url="https://example.com/?from=original")
        self.assertEqual(self.ready(compile_changes([change("按钮事件", value)]))[0]["payload"]["value"], value)
        for url in ("http://localhost./", "http://224.0.0.1/", "https://[ff02::1]/", "https://[2001:4860:4860::8888%zone]/"):
            self.rejected(compile_changes([change("按钮事件", static_event(url=url))]))
        value = static_event()
        value["executeEvent"][0]["entity"].update(isOpen=False)
        value["executeEvent"][0]["actionType"] = "executeJavaScript"
        self.rejected(compile_changes([change("按钮事件", value)]), "EXPRESSION_FORBIDDEN")
        for extra in ({"type": "builtin"}, {"id": "invalid id"}, {"headers": {}}, {"entity": {"linkType": [], "openMode": "current", "external": {"url": "https://example.com/"}}}, {"entity": {"linkType": "external", "openMode": "unknown", "external": {"url": "https://example.com/"}}}):
            value = static_event()
            value["executeEvent"][0].update(extra)
            self.rejected(compile_changes([change("按钮事件", value)]))

    def test_static_event_dimensions_and_bounded_handler_schema(self):
        for mode, dimensions in (("modal", {}), ("modal", {"width": "", "widthUnit": "px", "height": "80", "heightUnit": "%"}), ("drawer", {"width": "0", "widthUnit": "px"}), ("modal", {"width": "10", "widthUnit": "px", "height": "101", "heightUnit": "%"}), ("current", {"width": "1", "widthUnit": "px"}), ("drawer", {"width": "50", "widthUnit": "%", "height": "1", "heightUnit": "px"}), ("modal", {"width": "calc(1)", "widthUnit": "px", "height": "10", "heightUnit": "px"})):
            self.rejected(compile_changes([change("按钮事件", static_event(mode, **dimensions))]))
        for mutate in (
            lambda s: s.update(oneOf=[{}]),
            lambda s: s.update(required=["executeEvent", 3]),
            lambda s: s["properties"]["executeEvent"].update(maxItems=True),
            lambda s: s["properties"]["executeEvent"].pop("maxItems"),
            lambda s: s["properties"]["executeEvent"].update(maxItems=101),
            lambda s: s["properties"]["executeEvent"]["items"]["properties"]["entity"].update(additionalProperties=True),
            lambda s: s["properties"]["executeEvent"]["items"]["properties"]["actionType"].update(enum=["openPage", "executeJavaScript"]),
            lambda s: s["properties"]["executeEvent"]["items"]["properties"]["entity"]["properties"]["external"]["properties"]["url"].pop("maxLength"),
        ):
            for operation in ("set", "clear", "reset"):
                context = button_host()
                mutate(context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["valueSchema"])
                self.rejected(compile_changes([change("按钮事件", static_event(), operation)], context), "MISSING_COMPOUND_HANDLER")
        context = button_host()
        context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["valueSchema"] = deepcopy(EVENT_SCHEMA)
        self.ready(compile_changes([change("按钮事件", EVENT_EMPTY)], context))
        self.rejected(compile_changes([change("按钮事件", static_event())], context))
        context = button_host()
        context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["operations"] = ["query"]
        self.rejected(compile_changes([change("按钮事件", static_event())], context), "OPERATION_UNSUPPORTED")
        for metadata in ({"default": static_event()}, {"clearValue": static_event()}, {"reset": {"source": "inherited"}}):
            context = button_host()
            context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"].update(metadata)
            self.rejected(compile_changes([change("按钮事件", operation="reset")], context), "BUTTON_EVENT_RESET_UNSUPPORTED")

    def test_static_event_copy_and_selected_actions_preserve_whole_configuration(self):
        context = button_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"].update(name="source_button", onClick=static_event("drawer", width="50", widthUnit="%"))
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        action = self.ready(compile_changes([change("按钮事件", operation="copy", source_node_id="b", source_property="onClick", selected=False)], context))[0]
        self.assertEqual(action["payload"]["value"], source["props"]["onClick"])
        self.assertFalse(action["display"]["selectedByDefault"])
        self.assertEqual(action["payload"]["sourceSnapshot"]["stored"]["value"], source["props"]["onClick"])
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_changes([change("按钮事件", operation="copy", source_node_id="b")], context))

    def test_copy_query_preserve_real_sources_and_permissions(self):
        context = button_host()
        source = deepcopy(context["currentSchema"]["fields"][0])
        source["id"] = "b"
        source["props"].update(name="source_button", buttonText="来源", onClick=deepcopy(EVENT_EMPTY))
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
        action = self.ready(compile_changes([change("按钮内容", operation="copy", source_node_id="b", source_property="按钮文字")], context))[0]
        self.assertEqual(action["payload"]["value"], "来源")
        self.ready(compile_changes([change("按钮事件", operation="copy", source_node_id="b", source_property="onclick")], context))
        source["props"]["onClick"] = {"executeEvent": [{"actionType": "executeFlow"}]}
        self.rejected(compile_changes([change("按钮事件", operation="copy", source_node_id="b", source_property="onClick")], context), "BUTTON_CONFIGURATION_DEFERRED")
        context["nodePolicies"]["b"]["canRead"] = False
        self.rejected(compile_changes([change("按钮文字", operation="copy", source_node_id="b")], context))
        legacy = {"value": '{"executeEvent":[{"actionType":"executeFlow"}]}' }
        context["currentSchema"]["fields"][0]["props"]["onClick"] = legacy
        result = compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "按钮事件"}}], context, "property_query")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["items"][0]["stored"]["value"], legacy)

    def test_explicit_unset_and_node_locks_remain_host_authorized(self):
        context = button_host()
        props = context["currentSchema"]["fields"][0]["props"]
        props.update(buttonText="继续", buttonColor="#fff", type="primary", size="small", buttonStatus="disabled")
        rules = COMPONENTS.get_component_rules("CustomButton")
        definitions = context["capabilities"]["components"]["CustomButton"]["properties"]
        for prop in ("buttonText", "buttonColor", "type", "size", "buttonStatus"):
            definitions[prop].update(operations=["unset"], allowUnset=True)
            action = self.ready(compile_changes([change(prop, operation="unset")], context))[0]
            self.assertNotIn("value", action["payload"])
            node = deepcopy(context["currentSchema"]["fields"][0])
            after = rules.after(node, prop, "unset", {}, definitions[prop])
            rules.simulate(node, prop, after)
            self.assertNotIn(prop, node["props"])
        definitions["onClick"].update(operations=["unset"], allowUnset=True)
        self.rejected(compile_changes([change("onClick", operation="unset")], context))
        for closed in ("lockedProperties", "readOnlyProperties"):
            locked = button_host()
            locked["nodePolicies"]["a"][closed] = ["buttonStatus"]
            self.rejected(compile_changes([change("按钮状态", "disabled")], locked))
        context = button_host()
        context["capabilities"]["components"]["CustomButton"]["properties"]["buttonStatus"]["supported"] = False
        self.rejected(compile_changes([change("按钮状态", "disabled")], context))
        context = button_host()
        del context["nodePolicies"]
        self.rejected(compile_changes([change("按钮状态", "disabled")], context))

    def test_model_metadata_filters_without_granting_missing_capabilities(self):
        context = button_host()
        props = context["capabilities"]["components"]["CustomButton"]["properties"]
        props["size"].update(label="旧", valueSchema={"enum": ["small"]})
        del props["buttonColor"]
        original = deepcopy(context)
        visible = MODEL.model_host_context(context)["capabilities"]["components"]["CustomButton"]["properties"]
        self.assertEqual(visible["size"]["label"], "按钮尺寸")
        self.assertEqual(visible["size"]["options"], [{"value": "small", "label": "小"}])
        self.assertNotIn("buttonColor", visible)
        self.assertEqual(context, original)
        self.rejected(compile_changes([change("按钮颜色", "#fff")], context))
        self.rejected(compile_changes([change("按钮尺寸", "large")], context))
        del context["capabilities"]["components"]["CustomButton"]
        self.rejected(compile_changes([change("按钮文字", "继续")], context))

    def test_knowledge_includes_all_known_event_subconfig_without_current_read(self):
        context = button_host()
        context["nodePolicies"]["a"]["canRead"] = False
        context["currentSchema"]["fields"][0]["props"]["buttonText"] = "private-button-current"
        for definition in context["capabilities"]["components"]["CustomButton"]["properties"].values():
            definition.update(readable=False, operations=["set"])
        result = compile_changes([{"capability": "form.component.describe", "slots": {"component_name": "按钮"}}], context, "component_description")
        self.assertEqual(result["status"], "no_change", result)
        assert_non_executable(self, result)
        for prop, label in SOURCE_SEMANTICS.items():
            self.assertIn(f"`{prop}`", result["summary"])
            self.assertIn(label, result["summary"])
        for term in ("executeEvent", "systemPage", "formPage", "systemMenuTarget", "external", "fieldGroups", "valueType", "customizeData", "widthUnit", "heightUnit", "javascriptCode", "batchDelete", "saveAndCopy", "PC Flow", "access.visible", "paramKey", "categoryId", "subTable:ID", "getFormField", "参数名称", "窗口高度", "有界静态HTTP(S)", "静态参数", "不实际访问或跳转"):
            self.assertIn(term, result["summary"])
        self.assertNotIn("private-button-current", result["summary"])
        self.rejected(compile_changes([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "按钮文字"}}], context, "property_query"))

    def test_modes_authorization_and_raw_actions_cannot_bypass_property_rules(self):
        for device, layout in (("pc", "grid"), ("mobile", "flow"), ("mobile", "grid")):
            context = button_host()
            context["canvas"].update(deviceMode=device, layoutMode=layout)
            self.rejected(compile_changes([change("按钮状态", "disabled")], context))
        context = button_host()
        context["nodePolicies"]["a"]["writable"] = False
        self.rejected(compile_changes([change("按钮状态", "disabled")], context))
        for action, payload in (("form.update_component", {"nodeId": "a", "changes": {"onClick": {"executeEvent": []}}}), ("form.add_component", {"clientRef": "newbutton", "componentName": "CustomButton", "props": {"label": "按钮"}, "target": {"kind": "root"}}), ("form.update_component_options", {"nodeId": "a", "options": []})):
            context = button_host()
            context["capabilities"].update(actions=[action])
            context["capabilities"]["components"]["CustomButton"].update(writableProps=["onClick", "label", "options"], create={"writableProps": ["label"]})
            result = compile_items([{"capability": "proposal.begin", "slots": {"result_kind": "form_actions", "mode": "append", "request_intent": "other"}}, {"capability": action, "slots": {"payload": payload}}], context)
            if action == "form.add_component":
                self.assertEqual(result["status"], "ready", result)
            else:
                self.rejected(result)


class ButtonModelPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)

    async def test_user_button_request_reaches_filtered_model_catalog_and_unique_actions(self):
        ir = [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("按钮状态", "disabled")]
        context = SimpleNamespace(inputs="将按钮状态改为禁用", context=button_host(), native_capability=SimpleNamespace(generate=AsyncMock()), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))

        async def generate(**kwargs):
            data = kwargs["input_data"]
            self.assertEqual(data["user_input"], "将按钮状态改为禁用")
            for term in ("按钮状态", "禁用", "按钮尺寸", "small", "medium", "large"):
                self.assertIn(term, str(data))
            return kwargs["compiler"]({"plan_items": deepcopy(ir)}, None)

        context.native_capability.generate.side_effect = generate
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["property"], "buttonStatus")
        self.assertEqual(proposal["actions"][0]["payload"]["value"], "disabled")
        context.event_publisher.assert_awaited_once()
        context.clarification.request.assert_not_awaited()

    async def test_static_link_configuration_reaches_model_and_final_output_without_execution(self):
        value = static_event("new")
        context = SimpleNamespace(inputs="按钮点击后在新页面打开https://example.com/docs，并带静态from参数", context=button_host(), native_capability=SimpleNamespace(generate=AsyncMock()), event_publisher=AsyncMock(), clarification=SimpleNamespace(request=AsyncMock()))

        async def generate(**kwargs):
            properties = kwargs["input_data"]["host_context"]["capabilities"]["components"]["CustomButton"]["properties"]
            on_click = properties["onClick"]
            self.assertNotIn("handlerId", on_click)
            self.assertEqual(on_click["operations"], context.context["capabilities"]["components"]["CustomButton"]["properties"]["onClick"]["operations"])
            self.assertEqual(on_click["valueSchema"]["properties"]["executeEvent"]["maxItems"], 100)
            self.assertEqual(on_click["valueSchema"]["properties"]["executeEvent"]["items"]["properties"]["actionType"]["enum"], ["openPage"])
            return kwargs["compiler"]({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "request_intent": "other"}}, change("按钮事件", deepcopy(value))]}, None)

        context.native_capability.generate.side_effect = generate
        context.inputs = (await self.agent.prepare_form_requirement(context))["output"]
        context.inputs = (await self.agent.collect_guidance(context))["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["value"], value)
        self.assertEqual(proposal["actions"][0]["action"], "form.apply_property_change")
        context.event_publisher.assert_awaited_once()
        context.clarification.request.assert_not_awaited()
