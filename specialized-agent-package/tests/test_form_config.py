"""Production-profile coverage for root form props and mixed confirmation drafts."""

from copy import deepcopy
import unittest

from compiler_package import load_compiler_module
from test_compact_context import compact_host, property_ir

PROPOSAL = load_compiler_module("proposal")
CONFIG = load_compiler_module("form_config")
MODEL = load_compiler_module("model_context")
REQUIREMENTS = load_compiler_module("requirements")


def config_item(prop, value):
    return {"capability": CONFIG.ACTION, "slots": {"payload": {"changes": {prop: value}}}}


def compile_config(items, host=None, kind="form_actions", intent="other"):
    return PROPOSAL.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {
            "summary": "调整表单容器", "request_intent": intent, "result_kind": kind, "mode": "append"}},
        *items,
    ]}, host or compact_host())["output"]["form_proposal"]


class FormConfigTests(unittest.TestCase):
    def test_all_registered_settings_compile_with_real_profile_and_raw_before(self):
        host = compact_host()
        host["currentSchema"]["props"] = {
            "columns": 2, "titlePrefix": {"enabled": False, "symbol": "", "scope": "global", "fieldIds": []},
            "styles": {"paddingTop": 0, "paddingLeft": 8, "borderColor": "#000", "backgroundColor": "transparent",
                       "unrelatedStyle": "keep"},
        }
        before = deepcopy(host)
        values = {
            "columns": 3, "rowHeight": "20px", "labelPosition": "left", "labelWidth": 100, "textAlign": "right",
            "titlePrefix": {"enabled": True, "symbol": "★", "scope": "global", "fieldIds": []},
            "titleSuffix": {"enabled": True, "symbol": "！", "scope": "fields", "fieldIds": ["n1"]},
            "margin": dict.fromkeys(("top", "right", "bottom", "left"), 12),
            "padding": dict.fromkeys(("top", "right", "bottom", "left"), 16),
            "backgroundColor": "#eef6ff",
            "border": {"width": 1, "style": "solid", "color": "#333333", "radius": 8},
        }
        result = compile_config([config_item(prop, value) for prop, value in values.items()], host)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], CONFIG.VERSION)
        self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
        actions = {next(iter(action["payload"]["changes"])): action for action in result["actions"]}
        self.assertEqual(set(actions), set(values))
        self.assertEqual(actions["padding"]["preconditions"]["before"], {
            "exists": True, "value": {"paddingTop": 0, "paddingLeft": 8}})
        self.assertEqual(actions["border"]["preconditions"]["before"], {"exists": True, "value": {"borderColor": "#000"}})
        self.assertEqual(actions["columns"]["preconditions"]["before"], {"exists": True, "value": 2})
        self.assertEqual(actions["rowHeight"]["preconditions"]["before"], {"exists": False})
        self.assertNotIn("nodeId", actions["columns"]["payload"])
        fields = actions["padding"]["display"]["properties"]["padding"]["valueFormat"]["fields"]
        self.assertEqual(fields[0]["storageKey"], "paddingTop")
        self.assertEqual(host, before)

    def test_invalid_values_or_arbitrary_paths_reject_whole_batch(self):
        for prop, value in (
            ("columns", 5), ("columns", True), ("labelWidth", -1), ("labelWidth", 9007199254740992),
            ("rowHeight", "24px"), ("backgroundColor", "url(https://example.invalid)"),
            ("border", {"width": 1, "style": "solid", "color": "#fff"}),
            ("padding", {"top": 1, "right": 1, "bottom": 1, "left": 1, "position": "fixed"}),
            ("styles", {"backgroundColor": "#fff"}), ("styles.backgroundColor", "#fff"),
        ):
            with self.subTest(prop=prop, value=value):
                result = compile_config([config_item("columns", 2), config_item(prop, value)])
                self.assertEqual(result["status"], "unsupported", result)
                self.assertNotIn("actions", result)
        invalid = config_item("columns", 2)
        invalid["slots"]["payload"]["nodeId"] = "n1"
        self.assertEqual(compile_config([invalid])["status"], "unsupported")

    def test_affix_symbols_and_actual_final_range_are_validated(self):
        for enabled, symbol, scope, ids, accepted in (
            (True, "★", "fields", ["n1"], True), (False, "", "global", [], True),
            (True, "", "global", [], False), (False, "A", "global", [], False),
            (True, "★ ", "global", [], False), (True, "★\u200d", "global", [], False),
            (True, "★", "fields", [], False), (True, "★", "fields", ["fake"], False),
            (False, "", "global", ["fake"], False), (True, "★", "fields", ["n1", "n1"], False),
        ):
            result = compile_config([config_item("titlePrefix", {
                "enabled": enabled, "symbol": symbol, "scope": scope, "fieldIds": ids})])
            self.assertEqual(result["status"] == "ready", accepted, result)
        affix = config_item("titlePrefix", {"enabled": True, "symbol": "★", "scope": "fields", "fieldIds": ["n1"]})
        remove = {"capability": "form.remove_component", "slots": {"payload": {"nodeId": "n1"}}}
        result = compile_config([affix, remove])
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)

    def test_duplicate_config_rejected_but_field_property_mix_is_ordered(self):
        result = compile_config([config_item("columns", 2), config_item("列数", 3)])
        self.assertEqual(result["status"], "unsupported", result)
        result = compile_config([config_item("columns", 3), property_ir()["plan_items"][1],
                                 config_item("backgroundColor", "#fff")], kind="form_changes")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual([action["action"] for action in result["actions"]], [
            CONFIG.ACTION, "form.apply_property_change", CONFIG.ACTION])
        self.assertEqual(result["actionVersion"], CONFIG.VERSION)

    def test_semantic_creation_mix_keeps_independent_creation_authorization(self):
        field = {"capability": "form.field.define", "slots": {
            "client_ref": "amount", "component_name": "NumberPicker", "label": "金额", "name": "amount",
            "properties": {"precision": 2}}}
        items = [config_item("columns", 3), field]
        result = compile_config(items, kind="form_changes")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], CONFIG.VERSION)
        self.assertEqual(result["actions"][1]["payload"]["props"]["precision"], 2)
        host = compact_host()
        host["capabilities"]["restrictions"] = {"capabilities": {"componentCreation": {"atomic": False}}}
        result = compile_config(items, host, kind="form_changes")
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)

    def test_profile_restrictions_cannot_bypass_config_scope_schema_or_handler(self):
        mutations = [
            {"formConfig": {"atomic": False}},
            {"formConfig": {"properties": {"columns": None}}},
            {"formConfig": {"properties": {"columns": {"operations": []}}}},
            {"formConfig": {"properties": {"border": {"valueSchema": {"required": []}}}}},
            {"formConfig": {"properties": {"columns": {"handlerId": "unsafe.v1"}}}},
            {"formConfig": {"properties": {"columns": {"storageKeys": []}}}},
            {"actions": []},
            {"supportedActionVersions": ["form_change_actions.v1"]},
        ]
        for restriction in mutations:
            host = compact_host()
            host["capabilities"]["restrictions"] = {"capabilities": restriction}
            result = compile_config([config_item("columns", 3)], host)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)
        for device, layout in (("mobile", "flow"), ("pc", "grid"), ("mobile", "grid")):
            host = compact_host()
            host["canvas"].update(deviceMode=device, layoutMode=layout)
            self.assertEqual(compile_config([config_item("columns", 3)], host)["status"], "unsupported")

    def test_demand_loading_and_scope_guard_include_container_without_selected_field(self):
        host = compact_host()
        scope = REQUIREMENTS.resolve_scope({"components": [], "properties": [], "node_ids": [],
                                           "form_properties": ["列数", "内边距"]}, host)
        self.assertEqual(scope["form_properties"], ["columns", "padding"])
        visible = MODEL.model_host_context(host, scope)
        self.assertEqual(set(visible["capabilities"]["formConfig"]["properties"]), {"columns", "padding"})
        self.assertEqual(visible["capabilities"]["components"], {})
        REQUIREMENTS.validate_ir_scope({"plan_items": [config_item("columns", 3)]}, scope, host)
        with self.assertRaisesRegex(ValueError, "表单属性规则范围"):
            REQUIREMENTS.validate_ir_scope({"plan_items": [config_item("backgroundColor", "#fff")]}, scope, host)
        index = MODEL.requirement_context(host)
        self.assertIn("标题前缀", index["formPropertyIndex"]["titlePrefix"])
        host["currentSchema"]["id"] = "schema-root"
        host["currentSchema"]["props"] = {"titlePrefix": {
            "enabled": True, "symbol": "★", "scope": "fields", "fieldIds": ["n1"]}}
        scope = REQUIREMENTS.resolve_scope({"components": [], "properties": [], "node_ids": [],
                                           "form_properties": ["标题前缀"]}, host)
        self.assertEqual(scope["node_ids"], ["n1"])
        item = config_item("titlePrefix", {**host["currentSchema"]["props"]["titlePrefix"], "symbol": "！"})
        REQUIREMENTS.validate_ir_scope({"plan_items": [item]}, scope, host)
        metadata = CONFIG.display_metadata("titlePrefix", host)
        self.assertEqual(metadata["valueFormat"]["fields"][-1]["options"], [{"value": "n1", "label": "姓名"}])

    def test_blank_schema_config_does_not_trigger_field_creation(self):
        host = compact_host()
        host["currentSchema"] = {"fields": [], "props": {"columns": 2}}
        host["canvas"]["isBlank"] = True
        result = compile_config([config_item("columns", 3)], host)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(len(result["actions"]), 1)
        self.assertNotIn("formCreationGuidance", result)
        for intent, kind in (("field_change", "shared.form-change-confirm"),
                             ("form_creation", "shared.form-create-confirm")):
            mixed = compile_config([config_item("columns", 3), {
                "capability": "form.field.define", "slots": {
                    "client_ref": "name", "component_name": "Input", "label": "姓名", "name": "name"}}],
                host, kind="form_changes", intent=intent)
            self.assertEqual(mixed["status"], "ready", mixed)
            self.assertEqual(mixed["presentation"]["kind"], kind)
            self.assertEqual(mixed["mode"], "append")
            self.assertEqual(mixed["contractVersion"], "form_change_proposal.v1")
            self.assertEqual(mixed["actionVersion"], "form_change_actions.v3")
            self.assertEqual([action["action"] for action in mixed["actions"]],
                             [CONFIG.ACTION, "form.add_component"])


if __name__ == "__main__":
    unittest.main()
