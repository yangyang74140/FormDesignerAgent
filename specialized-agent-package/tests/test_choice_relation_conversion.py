"""Static parent-choice rules use real node/value identities and explicit fixture grants."""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_component_reference import describe
from test_form_field_list import assert_action_draft, assert_non_executable
from test_properties import change

COMPONENTS = load_compiler_module("components")
MODEL = load_compiler_module("model_context")
PROPOSAL = load_compiler_module("proposal")
RELATIONS = load_compiler_module("components.definitions._shared.choice_relations")
CHOICE = load_compiler_module("components.definitions._shared.choice")
# Fields transcribed from RelatedParentFieldValue, not a registry-derived list.
SOURCE_FIELDS = {"parentFieldName", "parentFieldLabel", "parentComponentId", "relations"}
SOURCE_ROW_FIELDS = {"parentOptionValue", "parentOptionLabel", "childOptionValues"}


def relation(parent="parent", child_values=None):
    return {"parentFieldName": parent + "_choice", "parentFieldLabel": "父选择", "parentComponentId": parent,
            "relations": [{"parentOptionValue": "parent-a", "parentOptionLabel": "父甲",
                           "childOptionValues": ["child-a"] if child_values is None else child_values}]}


def choice_node(node_id, component="SelectSingle", values=("child-a", "child-b")):
    return {"id": node_id, "componentName": component, "props": {
        "name": node_id + "_choice", "label": node_id, "identifiers": {"name": node_id + "_choice"},
        "defaultValueConfig": "undefined", "enableColor": False,
        "options": {"dataSource": [{"primaryKey": "pk-" + value, "value": value, "label": value,
                                     "activeKey": False, "disabled": False, "color": None,
                                     "opaqueItem": {"keep": True}} for value in values],
                    "isColor": False, "nextValueSeed": 5, "opaqueOuter": {"keep": True}},
        "access": {"required": False, "editable": True, "visible": True, "forbidManualInput": False},
    }}


def relation_host(component="SelectSingle"):
    definitions = {
        "relatedParentField": {"operations": ["set", "clear", "reset", "unset", "copy", "query"],
                               "handlerId": "fixture-static-choice-parent.v1", "valueSchema": deepcopy(RELATIONS.RELATION_SCHEMA), "default": None},
        "options": {"operations": ["set", "query"], "handlerId": "option-patches.v1", "valueSchema": deepcopy(CHOICE.PATCH_SCHEMA)},
        "defaultValue": {"operations": ["set", "query"]},
    }
    return {
        "target": {"schemaId": "form", "revision": "r1"}, "canvas": {"deviceMode": "pc", "layoutMode": "flow"},
        "currentSchema": {"fields": [choice_node("a", component), choice_node("parent", values=("parent-a", "parent-b"))], "props": {}},
        "selection": {"nodeId": "a"},
        "nodePolicies": {key: {"system": False, "saved": False, "disabledName": False, "writable": True} for key in ("a", "parent")},
        "capabilities": {"catalogVersion": "local-parent-rule-test.v1", "supportedProposalContracts": ["form_change_proposal.v1"],
                         "supportedPresentationKinds": ["shared.form-change-confirm"],
                         "components": {name: {"properties": deepcopy(definitions)} for name in (component, "SelectSingle")}},
        "supportedActionVersions": {"form_change_actions.v1": True},
    }


def compile_relation(items, context, kind="property_changes"):
    return PROPOSAL.compile_form_proposal({"plan_items": [{"capability": "proposal.begin", "slots": {"result_kind": kind}}, *items]}, context)["output"]["form_proposal"]


class ChoiceRelationConversionTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        assert_action_draft(self, result, "shared.form-change-confirm", property_actions=True)
        return result["actions"]

    def rejected(self, result, code=None):
        self.assertIn(result["status"], ("unsupported", "needs_clarification"), result)
        assert_non_executable(self, result)
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def applied(self, context, result):
        nodes = deepcopy(context["currentSchema"]["fields"])
        for action in self.ready(result):
            payload = action["payload"]
            node = next(node for node in nodes if node["id"] == payload["nodeId"])
            rules = COMPONENTS.get_component_rules(node["componentName"])
            prop, operation = payload["property"], payload["operation"]
            definition = context["capabilities"]["components"][node["componentName"]]["properties"][prop]
            after = {"exists": True, "value": deepcopy(payload["value"])} if operation in {"set", "copy"} else rules.after(node, prop, operation, {}, definition)
            rules.simulate(node, prop, after)
        return nodes[0]

    def test_source_schema_label_metadata_model_and_knowledge(self):
        schema = RELATIONS.RELATION_SCHEMA["oneOf"][1]
        self.assertEqual(set(schema["properties"]), SOURCE_FIELDS)
        self.assertEqual(set(schema["properties"]["relations"]["items"]["properties"]), SOURCE_ROW_FIELDS)
        self.assertEqual(RELATIONS.RELATION_SCHEMA["oneOf"][0], {"type": "null"})
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            with self.subTest(component=component):
                rules = COMPONENTS.get_component_rules(component)
                self.assertEqual(rules.canonical_property("关联父字段"), "relatedParentField")
                self.assertFalse(rules.properties["relatedParentField"].saved_lock)
                self.assertTrue(rules.properties["relatedParentField"].editable_after_save)
                self.assertTrue(rules.properties["relatedParentField"].handler_required)
                context = relation_host(component)
                metadata = MODEL.model_host_context(context)["capabilities"]["components"][component]["properties"]["relatedParentField"]
                self.assertEqual(metadata["label"], "关联父字段")
                text = PROPOSAL.compile_form_proposal(describe(component_name=component, property="关联父字段"), context)["output"]["form_proposal"]
                self.assertEqual(text["status"], "no_change", text)
                self.assertIn("relatedParentField", text["summary"])
                self.assertIn("静态", text["summary"])

    def test_public_set_preserves_identities_and_syncs_source_side_effects(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            context = relation_host(component)
            node = context["currentSchema"]["fields"][0]
            node["props"]["options"]["dataSource"][0].update(activeKey=True, disabled=True, color="#123456")
            before = deepcopy(context)
            result = compile_relation([change("关联父字段", relation())], context)
            action = self.ready(result)[0]
            self.assertEqual(action["preconditions"]["before"], {"exists": False})
            props = self.applied(context, result)["props"]
            self.assertEqual(props["options"]["relatedParentField"], relation())
            self.assertEqual(props["options"]["opaqueOuter"], {"keep": True})
            item = props["options"]["dataSource"][0]
            self.assertEqual(item["primaryKey"], "pk-child-a")
            self.assertFalse(item["disabled"])
            self.assertIsNone(item["color"])
            self.assertEqual(item["opaqueItem"], {"keep": True})
            self.assertEqual(props["defaultValue"], ["child-a"] if component in {"SelectMulti", "CheckboxGroup"} else "child-a")
            self.assertEqual(props["defaultValueConfig"], "custom")
            self.assertEqual(context, before)

    def test_clear_reset_null_and_unset_have_distinct_controlled_semantics(self):
        for operation, value in (("clear", None), ("reset", None), ("set", None)):
            context = relation_host()
            context["currentSchema"]["fields"][0]["props"]["options"]["relatedParentField"] = relation()
            result = compile_relation([change("关联父字段", value, operation)], context)
            action = self.ready(result)[0]
            if operation != "set":
                self.assertNotIn("value", action["payload"])
            self.assertNotIn("relatedParentField", self.applied(context, result)["props"]["options"])
        context = relation_host()
        context["capabilities"]["components"]["SelectSingle"]["properties"]["relatedParentField"]["allowUnset"] = True
        self.rejected(compile_relation([change("关联父字段", operation="unset")], context), "UNSET_UNSUPPORTED")

    def test_query_preserves_missing_null_false_and_uses_read_authorization(self):
        for exists, value in ((False, None), (True, None), (True, False)):
            context = relation_host()
            if exists:
                context["currentSchema"]["fields"][0]["props"]["options"]["relatedParentField"] = value
            query = {"capability": "form.property.query", "slots": {"node_id": "a", "property": "关联父字段"}}
            result = compile_relation([query], context, "property_query")
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["presentation"]["items"][0]["stored"], {"exists": True, "value": value} if exists else {"exists": False})
            context["nodePolicies"]["a"]["canRead"] = False
            self.rejected(compile_relation([query], context, "property_query"), "QUERY_UNSUPPORTED")

    def test_copy_uses_target_values_without_label_or_value_migration(self):
        context = relation_host()
        source = choice_node("source")
        source["props"]["options"]["relatedParentField"] = relation()
        context["currentSchema"]["fields"].append(source)
        context["nodePolicies"]["source"] = deepcopy(context["nodePolicies"]["a"])
        request = change("关联父字段", operation="copy", source_node_id="source")
        self.ready(compile_relation([request], context))
        context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"][0]["value"] = "different-child"
        self.rejected(compile_relation([request], context), "RELATION_OPTION_NOT_FOUND")

    def test_handler_required_after_save_and_missing_authorization_still_reject(self):
        for operation in ("set", "clear", "reset"):
            context = relation_host()
            definition = context["capabilities"]["components"]["SelectSingle"]["properties"]["relatedParentField"]
            definition.pop("handlerId")
            self.rejected(compile_relation([change("关联父字段", relation(), operation)], context), "MISSING_COMPOUND_HANDLER")
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for state in ("persisted", "unbound", "invalid"):
                context = relation_host(component)
                context["nodePolicies"]["a"].update(saved=state != "persisted", disabledName=state != "persisted")
                if state != "unbound":
                    context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-choice" if state == "persisted" else []
                self.ready(compile_relation([change("关联父字段", relation())], context))
        context = relation_host()
        context["capabilities"]["components"]["SelectSingle"]["properties"].pop("relatedParentField")
        self.rejected(compile_relation([change("关联父字段", relation())], context))

    def test_numeric_parent_migration_preserves_persisted_child_reference_protection(self):
        for state, source_field_id in (("absent", None), ("blank", " "), ("zero", 0),
                                      ("persisted", "stored-child"), ("invalid", [])):
            with self.subTest(state=state):
                context = relation_host()
                child, parent = context["currentSchema"]["fields"]
                child["props"]["options"]["relatedParentField"] = relation()
                if state != "absent":
                    child["props"]["sourceFieldId"] = source_field_id
                flags = {"saved": state not in ("persisted", "invalid"),
                         "disabledName": state not in ("persisted", "invalid")}
                child.update(flags)
                context["nodePolicies"]["a"].update(flags)
                definition = context["capabilities"]["components"]["SelectSingle"]["properties"]["options"]
                definition.update(handlerId="option-patches.v2", valueSchema=deepcopy(CHOICE.NUMERIC_PATCH_SCHEMA))
                before = deepcopy(context)
                result = compile_relation([change("options", [{"primaryKey": "pk-parent-a", "label": "父甲"}],
                                                  node_id=parent["id"])], context)
                if state in ("persisted", "invalid"):
                    self.rejected(result, "SAVED_OPTION_VALUE_LOCKED")
                else:
                    actions = self.ready(result)
                    self.assertEqual(len(actions), 1)
                    self.assertEqual(actions[0]["payload"]["nodeId"], parent["id"])
                    self.assertEqual(actions[0]["payload"]["value"], [
                        {"primaryKey": "pk-parent-a", "label": "父甲", "value": "5"},
                        {"primaryKey": "pk-parent-b", "value": "6"},
                    ])
                self.assertEqual(context, before)

    def test_parent_identity_and_type_are_fixed_to_the_original_snapshot(self):
        cases = [("missing", "parent_choice", "RELATION_PARENT_NOT_FOUND"),
                 ("parent", "a_choice", "RELATION_PARENT_MISMATCH"),
                 ("a", "a_choice", "RELATION_SELF_REFERENCE")]
        for node_id, name, code in cases:
            context = relation_host()
            value = relation()
            value.update(parentComponentId=node_id, parentFieldName=name)
            self.rejected(compile_relation([change("关联父字段", value)], context), code)
        for unsupported in ("Input", "Container"):
            context = relation_host()
            context["currentSchema"]["fields"][1]["componentName"] = unsupported
            self.rejected(compile_relation([change("关联父字段", relation())], context), "RELATION_PARENT_UNSUPPORTED")
        context = relation_host()
        other = choice_node("other")
        other["props"]["name"] = "parent_choice"
        context["currentSchema"]["fields"].append(other)
        self.rejected(compile_relation([change("关联父字段", relation())], context), "RELATION_PARENT_MISMATCH")

    def test_nested_nodes_are_rejected_even_when_compiler_flattens_children(self):
        for nested_id in ("a", "parent"):
            context = relation_host()
            fields = context["currentSchema"]["fields"]
            nested = next(node for node in fields if node["id"] == nested_id)
            fields.remove(nested)
            fields.append({"id": "container", "componentName": "Container", "props": {}, "children": [nested]})
            self.rejected(compile_relation([change("关联父字段", relation())], context), "RELATION_NESTED_UNSUPPORTED")

    def test_two_way_cycles_are_rejected_in_both_orders(self):
        forward = change("关联父字段", relation())
        reverse = change("关联父字段", {"parentComponentId": "a", "parentFieldName": "a_choice", "relations": []}, node_id="parent")
        for requests in ([forward, reverse], [reverse, forward]):
            self.rejected(compile_relation(requests, relation_host()), "RELATION_CYCLE")
        context = relation_host()
        context["currentSchema"]["fields"][1]["props"]["options"]["relatedParentField"] = reverse["slots"]["value"]
        self.rejected(compile_relation([forward], context), "RELATION_CYCLE")

    def test_cross_node_rebind_cannot_depend_on_unselected_clear_in_either_order(self):
        for selected in (True, False):
            for reverse_order in (True, False):
                context = relation_host()
                context["currentSchema"]["fields"][0]["props"]["options"]["relatedParentField"] = relation()
                clear = change("关联父字段", operation="clear", selected=selected)
                bind = change("关联父字段", {"parentComponentId": "a", "parentFieldName": "a_choice", "relations": []}, node_id="parent")
                requests = [bind, clear] if reverse_order else [clear, bind]
                self.rejected(compile_relation(requests, context), "RELATED_PARENT_DEPENDENCY")

    def test_option_values_rows_and_identities_are_not_guessed(self):
        for mutate, code in ((lambda value: value["relations"][0].update(parentOptionValue="pk-parent-a"), "RELATION_OPTION_NOT_FOUND"),
                             (lambda value: value["relations"][0].update(childOptionValues=["missing"]), "RELATION_OPTION_NOT_FOUND"),
                             (lambda value: value["relations"].append(deepcopy(value["relations"][0])), "RELATION_DUPLICATE_ROW"),
                             (lambda value: value["relations"][0].update(childOptionValues=["child-a", "child-a"]), "INVALID_VALUE"),
                             (lambda value: value.update(extra="unsupported"), "INVALID_VALUE")):
            value = relation()
            mutate(value)
            self.rejected(compile_relation([change("关联父字段", value)], relation_host()), code)
        for key in ("value", "primaryKey"):
            context = relation_host()
            items = context["currentSchema"]["fields"][1]["props"]["options"]["dataSource"]
            items[1][key] = items[0][key]
            self.rejected(compile_relation([change("关联父字段", relation())], context), "INVALID_OPTIONS")

    def test_options_dependency_requires_selected_prerequisite(self):
        patch = change("options", [{"primaryKey": "pk-child-a", "label": "新名称"}])
        request = change("关联父字段", relation())
        result = compile_relation([patch, request], relation_host())
        actions = self.ready(result)
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        patch["slots"]["selected"] = False
        self.rejected(compile_relation([patch, request], relation_host()), "SELECTION_DEPENDENCY")

    def test_legacy_array_is_preserved_and_never_migrated_implicitly(self):
        context = relation_host()
        node = context["currentSchema"]["fields"][0]
        node["props"]["options"] = node["props"]["options"]["dataSource"]
        self.rejected(compile_relation([change("关联父字段", relation())], context), "MISSING_COMPOUND_HANDLER")
        rules = COMPONENTS.get_component_rules("SelectSingle")
        self.assertEqual(rules.snapshot(node, "relatedParentField"), {"exists": False})
        self.assertIsNone(RELATIONS.snapshot(node, "placeholder"))
        self.assertFalse(RELATIONS.validate(node, "placeholder", 1))
        self.assertIsNone(RELATIONS.simulate(node, "placeholder", {"exists": True, "value": 1}))
        self.assertEqual(RELATIONS.dependencies("placeholder"), ())
