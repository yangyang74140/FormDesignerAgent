"""Current-profile regressions for the audited compiler and component cleanup."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module

PROPOSAL = load_compiler_module("proposal")
PROPERTIES = load_compiler_module("properties")
PROFILE = load_compiler_module("components.definitions._shared.capability_profiles")
HOST = load_compiler_module("host")
CREATION = load_compiler_module("creation")
FORM_CONFIG = load_compiler_module("form_config")
ACTIONS = load_compiler_module("action_rules")
COMPONENT_ACTIONS = load_compiler_module("action_rules.component")
COMPONENTS = load_compiler_module("components")
VALIDATION = load_compiler_module("components.validation")
DATE = load_compiler_module("components.definitions.DatePicker")
TEMPORAL = load_compiler_module("components.definitions._shared.temporal")


def host(component="Input", **props):
    return {
        "requestId": "cleanup-round", "snapshotScope": "full",
        "target": {"schemaId": "cleanup-form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow"},
        "currentSchema": {"fields": [{"id": "existing", "componentName": component,
            "props": {"label": "原字段", "name": "existing_field", **props}}]},
        "nodePolicies": {"existing": {"canRead": True, "canModify": True,
            "allowedProperties": list(COMPONENTS.property_names(component))}},
        "capabilities": {"contextVersion": "form_context.v2", "profileRef": PROFILE.PROFILE_REF},
    }


def begin(kind="property_changes"):
    return {"capability": "proposal.begin", "slots": {
        "result_kind": kind, "summary": "整理配置", "mode": "append"}}


def change(prop="label", value="新字段"):
    return {"capability": "form.property.change", "slots": {
        "node_id": "existing", "property": prop, "operation": "set", "value": value}}


def compile_items(context, *items, kind="property_changes"):
    return PROPOSAL.compile_form_proposal({"plan_items": [begin(kind), *items]}, context)["output"]["form_proposal"]


def options():
    return {"dataSource": [
        {"primaryKey": "p1", "label": "甲", "value": "1", "activeKey": True, "disabled": False},
        {"primaryKey": "p2", "label": "乙", "value": "2", "activeKey": False, "disabled": False},
    ], "nextValueSeed": 7, "isColor": False, "unknown": {"keep": True}}


class RedundancyCompilerCleanupTests(unittest.TestCase):
    def refused(self, proposal, code=None):
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        if code:
            self.assertEqual(proposal["diagnostics"][0]["code"], code, proposal)

    def test_current_property_creation_and_form_container_versions(self):
        context = host()
        before = deepcopy(context)
        result = compile_items(context, change())
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_change_actions.v1")
        field = {"capability": "form.field.define", "slots": {
            "client_ref": "new_note", "component_name": "Input.TextArea", "label": "备注",
            "name": "new_note", "properties": {"rows": 5, "description": "补充说明"}}}
        result = compile_items(context, field, kind="form_fields")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_change_actions.v2")
        self.assertEqual(result["actions"][0]["payload"]["props"]["rows"], 5)
        config = {"capability": "form.update_form_config", "slots": {"payload": {"changes": {"columns": 2}}}}
        result = compile_items(context, config, kind="form_actions")
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_change_actions.v3")
        self.assertEqual(context, before)

    def test_restricted_property_action_or_version_cannot_borrow_global_grant(self):
        action = "form.apply_property_change"
        restrictions = (
            {"capabilities": {"actions": [name for name in PROFILE.CAPABILITY_PROFILES["pc/flow"]["capabilities"]["actions"] if name != action]}},
            {"supportedActionVersions": {action: []}},
            {"supportedActionVersions": {action: None}},
        )
        for restriction in restrictions:
            with self.subTest(restriction=restriction):
                context = host()
                context["capabilities"]["restrictions"] = restriction
                self.refused(compile_items(context, change()), "ACTION_VERSION_UNSUPPORTED")

    def test_legacy_action_and_version_shapes_are_not_network_authority(self):
        action, version = "form.apply_property_change", "form_change_actions.v1"
        restrictions = [
            {"capabilities": {"actions": {action: {"versions": [version]}}}},
            *({"supportedActionVersions": {action: value}}
              for value in (version, {"versions": [version]}, {"schemaVersions": [version]})),
        ]
        for restriction in restrictions:
            with self.subTest(restriction=restriction):
                context = host()
                context["capabilities"]["restrictions"] = restriction
                self.refused(compile_items(context, change()), "INVALID_CAPABILITY_RESTRICTION")

    def test_fixed_shape_helper_rejects_missing_or_legacy_internal_grants(self):
        action, version = "form.add_component", "form_change_actions.v2"
        context = PROPOSAL.normalize_host_context(host())
        HOST.require_action_version(context, action, version)
        variants = []
        for value in (version, {"versions": [version]}, {"schemaVersions": [version]}, []):
            candidate = deepcopy(context)
            candidate["supportedActionVersions"][action] = value
            variants.append(candidate)
        candidate = deepcopy(context)
        candidate["capabilities"]["actions"] = {action: {"versions": [version]}}
        variants.append(candidate)
        candidate = deepcopy(context)
        candidate["supportedActionVersions"].pop(action)
        variants.append(candidate)
        for candidate in variants:
            with self.subTest(candidate=candidate.get("supportedActionVersions", {}).get(action)):
                with self.assertRaises(HOST.CapabilityUnavailable) as error:
                    HOST.require_action_version(candidate, action, version)
                self.assertEqual(error.exception.code, "ACTION_VERSION_UNSUPPORTED")

    def test_creation_and_container_require_every_action_version(self):
        context = PROPOSAL.normalize_host_context(host())
        actions = [{"action": "form.add_component"}, {"action": "form.remove_component"}]
        CREATION.validate_creation_action_versions(actions, context, "append")
        FORM_CONFIG.require_version(context, [*actions, {"action": FORM_CONFIG.ACTION}])
        for version, validate in (
                ("form_change_actions.v2", lambda ctx: CREATION.validate_creation_action_versions(actions, ctx, "append")),
                ("form_change_actions.v3", lambda ctx: FORM_CONFIG.require_version(ctx, [*actions, {"action": FORM_CONFIG.ACTION}]))):
            candidate = deepcopy(context)
            candidate["supportedActionVersions"]["form.remove_component"].remove(version)
            with self.subTest(version=version), self.assertRaises(HOST.CapabilityUnavailable) as error:
                validate(candidate)
            self.assertEqual(error.exception.code, "ACTION_VERSION_UNSUPPORTED")

    def test_property_undo_keeps_independent_v1_negotiation(self):
        context = PROPOSAL.normalize_host_context(host())
        context["capabilities"]["actions"].append("form.undo_property_transaction")
        context["supportedActionVersions"]["form.undo_property_transaction"] = ["form_property_actions.v1"]
        context["history"] = {"current": {"canUndo": True, "transactionId": "tx", "revision": "r1"}}
        request = [begin("property_undo"), {"capability": "form.property.undo", "slots": {"transaction_id": "tx"}}]
        result = PROPERTIES.compile_property_request(request, context, {"proposalId": "undo-proposal"})
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_property_actions.v1")
        context["supportedActionVersions"]["form.undo_property_transaction"] = ["form_change_actions.v1"]
        self.refused(PROPERTIES.compile_property_request(request, context, {}), "ACTION_VERSION_UNSUPPORTED")

    def test_removed_extensions_are_unregistered_and_fail_explicitly(self):
        for action in ("form.set_validation", "form.upsert_linkage", "form.set_formula"):
            with self.subTest(action=action):
                self.assertNotIn(action, ACTIONS.ACTION_KINDS)
                self.assertNotIn(action, {entry["capability"] for entry in ACTIONS.action_capabilities()})
                with self.assertRaises(HOST.CapabilityUnavailable) as error:
                    ACTIONS.validate_action(action, {}, PROPOSAL.normalize_host_context(host()), set())
                self.assertEqual(error.exception.code, "UNSUPPORTED_CAPABILITY")
                self.refused(compile_items(host(), {"capability": action, "slots": {"payload": {}}},
                                           kind="form_actions"), "UNSUPPORTED_CAPABILITY")
        self.assertIn("form.update_form_config", ACTIONS.ACTION_KINDS)

    def test_current_json_diagnostic_keeps_metadata_budget_separate(self):
        context = PROPOSAL.normalize_host_context(host())
        self.assertIsNone(PROPERTIES._input_json_diagnostic([begin(), change()], context))
        value = "leaf"
        for _ in range(31):
            value = {"value": value}
        context["currentSchema"]["fields"][0]["props"]["defaultValue"] = value
        result = PROPERTIES.compile_property_request([begin(), change()], context, {})
        self.refused(result, "INVALID_INPUT")
        self.assertEqual(result["diagnostics"][0]["reason"], "max_depth_exceeded")
        self.assertEqual(result["diagnostics"][0]["source"], "host_context")

    def test_options_patches_preserve_array_and_object_snapshot_shapes(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for object_storage in (False, True):
                with self.subTest(component=component, object_storage=object_storage):
                    raw = options()
                    stored = raw if object_storage else raw["dataSource"]
                    default = ["1"] if component in ("SelectMulti", "CheckboxGroup") else "1"
                    context = host(component, options=stored, defaultValue=default)
                    before = deepcopy(context)
                    result = compile_items(context, change("options", [{"primaryKey": "p2", "label": "新乙"}]))
                    self.assertEqual(result["status"], "ready", result)
                    self.assertEqual(result["actions"][0]["payload"]["value"], [{"primaryKey": "p2", "label": "新乙"}])
                    self.assertEqual(result["actions"][0]["preconditions"]["before"]["value"], stored)
                    self.assertEqual(context, before)
                    self.refused(compile_items(context, change("options", raw)), "INVALID_VALUE")

    def test_option_v2_still_migrates_codes_and_static_default(self):
        raw = options()
        raw["dataSource"][0]["value"] = "old-a"
        raw["dataSource"][1]["value"] = "old-b"
        context = host("SelectSingle", options=raw, defaultValue="old-a")
        result = compile_items(context, change("options", [{"primaryKey": "p2", "label": "新乙"}]))
        self.assertEqual(result["status"], "ready", result)
        action = result["actions"][0]
        self.assertEqual({patch["primaryKey"]: patch["value"] for patch in action["payload"]["value"]}, {"p1": "7", "p2": "8"})
        self.assertIn("原子迁移", action["display"]["effects"][0])
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "saved-choice"
        self.refused(compile_items(context, change("options", [{"primaryKey": "p2", "label": "新乙"}])))

    def test_raw_choice_add_normalizes_once_and_synchronizes_default(self):
        context = PROPOSAL.normalize_host_context(host())
        for semantic in (False, True):
            payload = {"clientRef": "choice", "componentName": "SelectSingle", "target": {"kind": "root"},
                "props": {"label": "分类", "name": "category", "options": [{"label": "甲", "value": "old"}]}}
            if semantic:
                payload["props"]["defaultValue"] = "old"
            with self.subTest(semantic=semantic), patch.object(COMPONENT_ACTIONS, "normalize_field_options", wraps=COMPONENT_ACTIONS.normalize_field_options) as normalize:
                ACTIONS.validate_action("form.add_component", payload, context, set(), semantic_creation=semantic)
                self.assertEqual(normalize.call_count, 1)
            self.assertEqual(payload["props"]["options"], [{"label": "甲", "value": "1"}])
            if semantic:
                self.assertEqual(payload["props"]["defaultValue"], "1")

    def test_date_bounds_validate_once_but_keep_other_bound_and_integer_offset(self):
        minimum = {"enabled": True, "source": "dynamic", "dynamicMode": "before", "dynamicUnit": "day", "offsetValue": 1}
        maximum = {**minimum, "dynamicMode": "after", "offsetValue": 2}
        node = {"id": "date", "componentName": "DatePicker", "props": {
            "format": "YYYY-MM-DD", "minTimeCondition": minimum, "maxTimeCondition": maximum}}
        for prop, value in (("format", "YYYY-MM-DD"), ("minTimeCondition", minimum), ("maxTimeCondition", maximum)):
            with self.subTest(prop=prop), patch.object(TEMPORAL, "validate_schema", wraps=TEMPORAL.validate_schema) as validate:
                DATE.validate_compound(node, prop, value, [node], [node])
                self.assertEqual(validate.call_count, 2)
        for bad in (1.5, True, 10001):
            candidate = deepcopy(node)
            candidate["props"]["maxTimeCondition"]["offsetValue"] = bad
            with self.subTest(bad=bad), self.assertRaises(VALIDATION.Rejected):
                DATE.validate_compound(candidate, "minTimeCondition", minimum, [candidate], [candidate])
        candidate = deepcopy(node)
        candidate["props"]["maxTimeCondition"] = {"enabled": True, "source": "field", "fieldName": "missing"}
        with self.assertRaises(VALIDATION.Rejected) as error:
            DATE.validate_compound(candidate, "minTimeCondition", minimum, [candidate], [candidate])
        self.assertEqual(error.exception.code, "INVALID_REFERENCE")

    def test_inline_group_hooks_preserve_deferred_and_direction_validation(self):
        for component, key in (("Radio.Group", "radioGroupItemDirection"), ("CheckboxGroup", "checkboxGroupItemDirection")):
            context = host(component, **{key: "ver"})
            result = compile_items(context, change("direction", "horizontal"))
            self.assertEqual(result["status"], "needs_clarification", result)
            self.assertEqual(result["diagnostics"][0]["code"], "DIRECTION_SHADOWED")
            self.assertEqual(compile_items(context, change("direction", "vertical"))["status"], "ready")
            rules = COMPONENTS.get_component_rules(component)
            node = context["currentSchema"]["fields"][0]
            with self.subTest(component=component), self.assertRaises(VALIDATION.Rejected) as error:
                rules.after(node, "relatedField", "set", {"value": {}}, {})
            self.assertEqual(error.exception.code, "RELATED_FIELD_DEFERRED")

    def test_formula_deferred_and_safe_html_guards_survive_extension_removal(self):
        self.refused(compile_items(host("RichText"), change("defaultValue", '<script>alert(1)</script>')), "RICHTEXT_UNSAFE_HTML")
        safe = '<p><strong>安全内容</strong></p>'
        result = compile_items(host("RichText"), change("defaultValue", safe))
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["value"], safe)
        self.refused(compile_items(host("DatePicker"), change("defaultValue", {"mode": "formula", "value": "x"})))
        self.refused(compile_items(host("PersonSelect"), change("defaultValue", ["person-id"])))

    def test_creation_rechecks_candidates_after_compound_mutation(self):
        context = PROPOSAL.normalize_host_context(host())
        definition = load_compiler_module("components.definitions.InputTextArea")
        before = deepcopy(context)
        with patch.object(definition, "validate_candidate", wraps=definition.validate_candidate) as validate:
            result = CREATION.validate_creation_properties("Input.TextArea", {"label": "备注", "name": "new_note"},
                {"rows": 5, "description": "补充说明"}, context)
            self.assertEqual(result, {"rows": 5, "description": "补充说明"})
            self.assertEqual([call.args[1] for call in validate.call_args_list],
                             ["rows", "description", "label", "rows", "description"])
        def mutate(candidate, prop, value, original, candidates):
            if prop == "description":
                candidate["props"]["rows"] = 2
        with patch.object(definition, "validate_compound", side_effect=mutate, create=True):
            with self.assertRaises(CREATION.FieldConfigurationError) as error:
                CREATION.validate_creation_properties("Input.TextArea", {"label": "备注", "name": "new_note"},
                    {"rows": 5, "description": "补充说明"}, context)
        self.assertEqual(error.exception.code, "SEMANTIC_CONFLICT")
        self.assertEqual(context, before)


if __name__ == "__main__":
    unittest.main()
