"""Build only requested declarations without changing compiler authorization or views."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import host, property_ir, restrict

PROPOSAL = load_compiler_module("proposal")
MODEL = load_compiler_module("model_context")
CREATION = load_compiler_module("creation")
CLARIFICATION = load_compiler_module("field_clarification")


class ScopedMenuBuildingTests(unittest.TestCase):
    def test_selected_capabilities_match_full_menu_values_and_order(self):
        blocked = restrict(host(), {"components": {"Input": {"create": None}}})
        draft = host()
        draft["proposalDraft"] = {"proposalId": "pending-draft"}
        cases = [
            (None, {}),
            (host(), {"components": ["Input"], "properties": [
                {"component_name": "Input", "property": "descriptionDisplay"}]}),
            (blocked, {"components": ["Input"]}),
            (draft, {"components": ["Input"], "properties": []}),
            (host("mobile", "grid"), {"components": ["Input"]}),
        ]
        for context, kwargs in cases:
            before = deepcopy(context)
            full = PROPOSAL.proposal_capabilities(context, **kwargs)
            selections = [set(), {"unknown.capability"},
                          {"proposal.begin", "form.field.define", "proposal.no_change", "form.property.change",
                           "form.move_component", "form.component.describe", "unknown.capability"},
                          {entry["capability"] for entry in full}]
            selections.extend({entry["capability"]} for entry in full)
            for selected in selections:
                with self.subTest(context=context is not None, selected=selected, scope=kwargs):
                    expected = [entry for entry in full if entry["capability"] in selected]
                    self.assertEqual(PROPOSAL.proposal_capabilities(context, only=selected, **kwargs), expected)
            self.assertEqual(context, before)

    def test_property_and_state_menus_skip_all_field_schema_work(self):
        context = host()
        selected = {"proposal.begin", "proposal.no_change", "form.property.change"}
        expected = [entry for entry in PROPOSAL.proposal_capabilities(context, components=["Input"])
                    if entry["capability"] in selected]
        with patch.object(PROPOSAL, "field_properties_schema", side_effect=AssertionError("creation schema")), \
             patch.object(PROPOSAL, "props_schema", side_effect=AssertionError("props branches")), \
             patch.object(PROPOSAL, "writable_props", side_effect=AssertionError("creation grants")), \
             patch.object(PROPOSAL, "component_names", side_effect=AssertionError("creation catalog")), \
             patch.object(CREATION, "creation_availability", side_effect=AssertionError("creation availability")):
            actual = PROPOSAL.proposal_capabilities(context, components=["Input"], only=selected)
        self.assertEqual(actual, expected)

    def test_unavailable_field_menu_does_not_construct_unused_schema(self):
        context = restrict(host(), {"components": {"Input": {"create": None}}})
        with patch.object(PROPOSAL, "field_properties_schema", side_effect=AssertionError("creation schema")), \
             patch.object(PROPOSAL, "props_schema", side_effect=AssertionError("props branches")):
            self.assertEqual(PROPOSAL.proposal_capabilities(context, components=["Input"],
                only={"form.field.define"}), [])

    def test_capability_families_are_only_built_when_requested(self):
        for selected, expected in (
            (set(), (False, False, False)),
            ({"unknown.capability"}, (False, False, False)),
            ({"proposal.no_change"}, (False, False, False)),
            ({"form.move_component"}, (True, False, False)),
            ({"form.property.change"}, (False, True, False)),
            ({"form.component.describe"}, (False, False, True)),
            ({"form.move_component", "form.property.query", "form.component.describe"}, (True, True, True)),
        ):
            with self.subTest(selected=selected), \
                 patch.object(PROPOSAL, "normalize_host_context", side_effect=AssertionError("unused host")), \
                 patch.object(PROPOSAL, "action_capabilities", wraps=PROPOSAL.action_capabilities) as actions, \
                 patch.object(PROPOSAL, "property_capabilities", wraps=PROPOSAL.property_capabilities) as properties, \
                 patch.object(PROPOSAL, "reference_capabilities", wraps=PROPOSAL.reference_capabilities) as references:
                menu = PROPOSAL.proposal_capabilities(host(), only=selected)
                self.assertEqual((actions.called, properties.called, references.called), expected)
                self.assertEqual({entry["capability"] for entry in menu}, selected - {"unknown.capability"})

    def test_scoped_menus_have_independent_mutable_declarations(self):
        context = host()
        context["proposalDraft"] = {"proposalId": "pending-draft"}
        components = ["Input"]
        properties = [{"component_name": "Input", "property": "descriptionDisplay"}]
        selected = {"proposal.begin", "form.field.define", "form.add_component", "form.property.change",
                    "form.component.describe"}
        before = deepcopy((context, components, properties, selected))
        first = PROPOSAL.proposal_capabilities(context, components=components, properties=properties, only=selected)
        expected = deepcopy(first)
        for entry in first:
            entry["slots_schema"]["properties"].clear()
        self.assertEqual(PROPOSAL.proposal_capabilities(context, components=components, properties=properties,
            only=selected), expected)
        self.assertEqual((context, components, properties, selected), before)

    def test_menu_selection_does_not_authorize_a_denied_operation(self):
        context = restrict(host(), {"components": {"Input": {"properties": {"label": None}}}})
        before = deepcopy(context)
        self.assertEqual([entry["capability"] for entry in PROPOSAL.proposal_capabilities(context,
            only={"form.property.change"})], ["form.property.change"])
        proposal = PROPOSAL.compile_form_proposal(property_ir(), context)["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(context, before)


class ModelContextCleanupTests(unittest.TestCase):
    def test_model_view_never_loads_obsolete_clarification_component_catalog(self):
        context = host()
        before = deepcopy(context)
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "label"}], "node_ids": ["existing"]}
        with patch.object(CLARIFICATION, "available_components", side_effect=AssertionError("obsolete catalog")):
            for requested in (scope, None):
                visible = MODEL.model_host_context(context, requested)
                self.assertNotIn("fieldClarificationComponents", visible)
                self.assertEqual(visible["currentSchema"]["fields"], context["currentSchema"]["fields"])
                self.assertEqual(visible["nodePolicies"], context["nodePolicies"])
        self.assertEqual(context, before)

    def test_pending_draft_and_real_canvas_keep_separate_independent_projections(self):
        context = host()
        draft = PROPOSAL.compile_form_proposal(property_ir(), context)["output"]["form_proposal"]
        self.assertEqual(draft["status"], "ready", draft)
        context["proposalDraft"] = deepcopy(draft)
        before = deepcopy(context)
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "label"}], "node_ids": ["existing"]}
        visible = MODEL.model_host_context(context, scope)
        self.assertEqual(visible["contextState"]["draftStatus"], "pending")
        self.assertEqual(visible["proposalDraft"], draft)
        self.assertEqual(visible["currentSchema"]["fields"][0]["props"]["label"], "原姓名")
        self.assertEqual(visible["proposalDraft"]["actions"][0]["payload"]["value"], "新姓名")
        visible["currentSchema"]["fields"][0]["props"].clear()
        visible["proposalDraft"]["actions"].clear()
        self.assertEqual(context, before)
        context["proposalId"] = draft["proposalId"]
        visible = MODEL.model_host_context(context, scope)
        self.assertEqual(visible["contextState"]["draftStatus"], "applied")
        self.assertIsNone(visible["proposalDraft"])
        self.assertEqual(visible["currentSchema"]["fields"], before["currentSchema"]["fields"])
