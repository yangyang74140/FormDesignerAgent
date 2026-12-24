"""Reuse only synchronous compiler work while retaining complete public contracts."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import begin, change, field_ir, host, raw_ir, restrict

PROPOSAL = load_compiler_module("proposal")
REVISION = load_compiler_module("proposal_revision")
CONVERSION = load_compiler_module("conversion")
GUIDANCE = load_compiler_module("conversion_guidance")
COMPLETION = load_compiler_module("completion")


def movement_host():
    context = host()
    context["nodePolicies"]["existing"]["canMove"] = True
    context["currentSchema"]["fields"].append({
        "id": "phone", "componentName": "Input", "props": {"label": "电话", "name": "phone"}})
    return context


def move_ir(kind="form_actions", target=None):
    ir = raw_ir("form.move_component", {"nodeId": "existing", "target": {"kind": "root"} if target is None else target})
    ir["plan_items"][0]["slots"]["result_kind"] = kind
    return ir


def conversion_host():
    context = host()
    context["nodePolicies"]["existing"].update(canConvert=True)
    return context


def revision_ir(original, updates=None, removed=None):
    return {"plan_items": [begin("form_changes", mode="append", draft_revision={
        "proposal_id": original["proposalId"], "updates": updates or [],
        "remove_action_ids": removed or []})]}


class CompilerWorkReuseTests(unittest.TestCase):
    def compile(self, ir, context, **kwargs):
        return PROPOSAL.compile_form_proposal(ir, context, **kwargs)

    def test_direct_creation_normalizes_once_and_preserves_public_result(self):
        context = host()
        before, ir = deepcopy(context), field_ir()
        expected_fingerprint = REVISION.snapshot_fingerprint(PROPOSAL.normalize_host_context(context))
        with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
            result = self.compile(ir, context)
        self.assertEqual(normalize.call_count, 1)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(set(result), {"status", "output", "summary"})
        self.assertEqual(result["status"], "completed")
        self.assertEqual(set(result["output"]), {"form_proposal"})
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["summary"], result["summary"])
        self.assertEqual(proposal["snapshotFingerprint"], expected_fingerprint)
        self.assertEqual(proposal["contractVersion"], "form_change_proposal.v1")
        self.assertEqual(proposal["actionVersion"], "form_change_actions.v1")
        self.assertEqual(proposal["presentation"], {"kind": "shared.form-change-confirm", "title": "表单字段"})
        self.assertEqual(proposal["diagnostics"], [])
        action, = proposal["actions"]
        self.assertEqual(action, {
            "actionId": "add-field-001", "action": "form.add_component", "dependsOn": [],
            "payload": {"clientRef": "added", "componentName": "Input", "props": {
                "label": "新增姓名", "name": "added_name", "required": False},
                "target": {"kind": "root", "index": 1}}, "display": {"selectedByDefault": True}})
        self.assertEqual(context, before)
        action["payload"]["props"].clear()
        self.assertEqual(context, before)

    def test_fingerprint_uses_same_independent_snapshot_as_compilation(self):
        context = host()
        fingerprint = REVISION.snapshot_fingerprint(PROPOSAL.normalize_host_context(context))
        compile_fields = PROPOSAL._compile_form_fields

        def compile_and_change_caller(*args, **kwargs):
            compile_fields(*args, **kwargs)
            context["target"]["revision"] = "r2"
            context["currentSchema"]["fields"][0]["props"]["label"] = "较新的姓名"

        with patch.object(PROPOSAL, "_compile_form_fields", side_effect=compile_and_change_caller), \
             patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
            proposal = self.compile(field_ir(), context)["output"]["form_proposal"]
        self.assertEqual(normalize.call_count, 1)
        self.assertEqual(proposal["target"]["baseRevision"], "r1")
        self.assertEqual(proposal["snapshotFingerprint"], fingerprint)

    def test_move_paths_simulate_once_including_already_positioned(self):
        for kind in ("form_actions", "form_changes"):
            for target, status in (({"kind": "root"}, "ready"),
                                   ({"kind": "root", "index": 0}, "no_change"),
                                   ({"kind": "relative", "anchorNodeId": "phone", "position": "before"}, "no_change")):
                with self.subTest(kind=kind, target=target):
                    context = movement_host()
                    before = deepcopy(context)
                    with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize, \
                         patch.object(PROPOSAL, "_validate_action_sequence", wraps=PROPOSAL._validate_action_sequence) as sequence, \
                         patch.object(CONVERSION, "validate_replacement_batch", wraps=CONVERSION.validate_replacement_batch) as simulate:
                        result = self.compile(move_ir(kind, target), context)
                    proposal = result["output"]["form_proposal"]
                    self.assertEqual(normalize.call_count, 1)
                    self.assertEqual(sequence.call_count, 1)
                    self.assertEqual(simulate.call_count, 1)
                    self.assertEqual(proposal["status"], status, proposal)
                    self.assertEqual(proposal["diagnostics"], [])
                    self.assertEqual(result["summary"], proposal["summary"])
                    if status == "ready":
                        self.assertEqual(proposal["summary"], "将“原姓名”移动到表单最后。")
                        self.assertEqual(proposal["actions"][0]["payload"], {"nodeId": "existing", "target": target})
                        self.assertIn("snapshotFingerprint", proposal)
                    else:
                        self.assertEqual(proposal["summary"], "字段已在指定位置，无需移动；画布未改变。")
                        for key in ("actions", "presentation", "mode", "actionVersion", "snapshotFingerprint"):
                            self.assertNotIn(key, proposal)
                    self.assertEqual(context, before)

    def test_move_candidate_is_not_reused_across_requests_or_serialized(self):
        context = movement_host()
        expected_keys = set(PROPOSAL.normalize_host_context(context))
        with patch.object(PROPOSAL, "_validate_action_sequence", wraps=PROPOSAL._validate_action_sequence) as sequence, \
             patch.object(REVISION, "snapshot_fingerprint", wraps=REVISION.snapshot_fingerprint) as fingerprint:
            first = self.compile(move_ir(), context)["output"]["form_proposal"]
            snapshot = fingerprint.call_args.args[0]
            self.assertEqual(set(snapshot), expected_keys)
            self.assertEqual(json.loads(json.dumps(snapshot)), dict(snapshot))
            context["currentSchema"]["fields"].reverse()
            second = self.compile(move_ir(), context)["output"]["form_proposal"]
        self.assertEqual(sequence.call_count, 2)
        self.assertEqual(first["status"], "ready", first)
        self.assertEqual(second["status"], "no_change", second)
        self.assertNotIn("moves", json.dumps(first))
        self.assertNotIn("candidate", json.dumps(first))
        self.assertNotIn("_conversion_decisions", json.dumps(first))

    def test_mixed_moves_still_validate_combined_candidate_and_before(self):
        context = movement_host()
        before = deepcopy(context)
        ir = move_ir("form_changes")
        ir["plan_items"].append(change("label", "学生姓名"))
        with patch.object(PROPOSAL, "_validate_action_sequence", wraps=PROPOSAL._validate_action_sequence) as sequence, \
             patch.object(CONVERSION, "validate_replacement_batch", wraps=CONVERSION.validate_replacement_batch) as simulate:
            proposal = self.compile(ir, context)["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(sequence.call_count, 2)
        self.assertEqual(simulate.call_count, 2)
        self.assertEqual([a["action"] for a in proposal["actions"]], ["form.move_component", "form.apply_property_change"])
        self.assertEqual(proposal["actions"][1]["preconditions"], {"before": {"exists": True, "value": "原姓名"}})
        self.assertEqual(proposal["summary"], "本轮变更")
        self.assertEqual(proposal["catalogVersion"], PROPOSAL.normalize_host_context(context)["capabilities"]["catalogVersion"])
        self.assertEqual(context, before)

    def test_revision_keeps_modes_actions_selection_and_fingerprints(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                context = host()
                ir = field_ir(mode="replace_empty_form" if empty else "append")
                if empty:
                    context["currentSchema"]["fields"] = []
                    context["canvas"]["isBlank"] = True
                original = self.compile(ir, context)["output"]["form_proposal"]
                context["proposalDraft"] = deepcopy(original)
                context["proposalDraft"]["actions"][0]["display"]["selectedByDefault"] = False
                before = deepcopy(context)
                update = {"action_id": original["actions"][0]["actionId"], "payload": {"props": {"label": "更新姓名"}}}
                with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
                    proposal = self.compile(revision_ir(original, [update]), context)["output"]["form_proposal"]
                self.assertEqual(normalize.call_count, 1)
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["baseProposalId"], original["proposalId"])
                for key in ("mode", "contractVersion", "actionVersion", "presentation", "snapshotFingerprint"):
                    self.assertEqual(proposal[key], original[key])
                expected = deepcopy(context["proposalDraft"]["actions"])
                expected[0]["payload"]["props"]["label"] = "更新姓名"
                self.assertEqual(proposal["actions"], expected)
                self.assertEqual(context, before)
                context["target"]["revision"] = "r2"
                refused = self.compile(revision_ir(original, [update]), context)["output"]["form_proposal"]
                self.assertEqual(refused["status"], "unsupported", refused)
                self.assertEqual(refused["diagnostics"][0]["code"], "DRAFT_SNAPSHOT_CHANGED")
                self.assertNotIn("actions", refused)

    def test_move_revision_reuses_simulation_without_losing_selection_or_summary(self):
        for target in ({"kind": "root"}, {"kind": "root", "index": 0}):
            with self.subTest(target=target):
                context = movement_host()
                original = self.compile(move_ir(), context)["output"]["form_proposal"]
                context["proposalDraft"] = deepcopy(original)
                context["proposalDraft"]["actions"][0]["display"]["selectedByDefault"] = False
                context["proposalDraft"]["actions"][0]["payload"]["target"] = target
                before = deepcopy(context)
                with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize, \
                     patch.object(CONVERSION, "validate_replacement_batch", wraps=CONVERSION.validate_replacement_batch) as simulate:
                    proposal = self.compile(revision_ir(original), context)["output"]["form_proposal"]
                self.assertEqual(normalize.call_count, 1)
                self.assertEqual(simulate.call_count, 1)
                self.assertEqual(proposal["baseProposalId"], original["proposalId"])
                if "index" in target:
                    self.assertEqual(proposal["status"], "no_change", proposal)
                    self.assertNotIn("actions", proposal)
                    self.assertNotIn("snapshotFingerprint", proposal)
                else:
                    self.assertEqual(proposal["status"], "ready", proposal)
                    self.assertEqual(proposal["summary"], original["summary"])
                    self.assertEqual(proposal["actions"], context["proposalDraft"]["actions"])
                    self.assertEqual(proposal["snapshotFingerprint"], original["snapshotFingerprint"])
                self.assertEqual(context, before)

    def test_conversion_guidance_reuses_snapshot_without_changing_frozen_contract(self):
        context = conversion_host()
        ir = raw_ir("form.convert_component", {"nodeId": "existing", "componentName": "Input.TextArea", "props": {"rows": 4}})
        before = deepcopy(context)
        expected_fingerprint = REVISION.snapshot_fingerprint(PROPOSAL.normalize_host_context(context))
        with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
            ready = self.compile(ir, context)["output"]["form_proposal"]
        # Target-property validation keeps its separate synthetic candidate snapshot.
        self.assertEqual(normalize.call_count, 2)
        self.assertEqual(ready["status"], "ready", ready)
        self.assertEqual(ready["snapshotFingerprint"], expected_fingerprint)
        self.assertEqual(ready["actions"][0]["action"], "form.convert_component")
        self.assertEqual(ready["actions"][0]["payload"]["props"]["rows"], 4)
        del ir["plan_items"][1]["slots"]["payload"]["props"]["rows"]
        with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
            frozen = self.compile(ir, context)["output"]["form_proposal"]
        self.assertEqual(normalize.call_count, 1)
        self.assertEqual(frozen["status"], "needs_clarification", frozen)
        self.assertEqual(frozen["clarificationKind"], "component_conversion")
        self.assertEqual(frozen["conversionGuidance"]["pending"]["property"], "rows")
        self.assertEqual(frozen["conversionGuidance"]["hostFingerprint"], COMPLETION._digest(PROPOSAL.normalize_host_context(context)))
        self.assertNotIn("actions", frozen)
        self.assertEqual(context, before)

    def test_private_compiler_and_standalone_conversion_guidance_still_normalize(self):
        context = conversion_host()
        ir = raw_ir("form.convert_component", {"nodeId": "existing", "componentName": "Input.TextArea", "props": {}})
        with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
            compiled = PROPOSAL._compile_form_proposal(ir, context)
        self.assertEqual(normalize.call_count, 1)
        self.assertEqual(compiled["output"]["form_proposal"]["status"], "ready")
        self.assertNotIn("snapshotFingerprint", compiled["output"]["form_proposal"])
        with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
            frozen = GUIDANCE.require_conversion_guidance(ir, context, compiled)
        self.assertEqual(normalize.call_count, 1)
        self.assertEqual(frozen["output"]["form_proposal"]["conversionGuidance"]["pending"]["property"], "rows")
        for state in ("proposal.no_change", "proposal.unsupported", "proposal.needs_clarification"):
            slots = {"summary": "未生成动作", "question": "要哪个字段？", "code": "TEST"}
            direct = PROPOSAL._compile_form_proposal({"capability": state, "slots": slots}, context)
            self.assertEqual(direct["output"]["form_proposal"]["status"], state.split(".")[1])
            self.assertNotIn("actions", direct["output"]["form_proposal"])

    def test_clarification_and_refusal_paths_normalize_once_without_losing_diagnostics(self):
        unavailable = restrict(host(), {"components": {"Input": {"create": None}}})
        missing = field_ir()
        del missing["plan_items"][1]["slots"]["label"]
        ambiguous = move_ir(target={"kind": "relative", "anchorLabel": "不存在", "position": "after"})
        for context, ir, status, code in (
            (unavailable, field_ir(), "unsupported", None),
            (host(), missing, "needs_clarification", "FORM_INFORMATION_REQUIRED"),
            (movement_host(), ambiguous, "needs_clarification", "ANCHOR_FIELD_REQUIRED"),
            (conversion_host(), raw_ir("form.convert_component", {"nodeId": "existing", "componentName": "Radio.Group", "props": {}}),
             "needs_clarification", "CONVERSION_OPTIONS_REQUIRED"),
        ):
            with self.subTest(status=status, code=code):
                before = deepcopy(context)
                with patch.object(PROPOSAL, "normalize_host_context", wraps=PROPOSAL.normalize_host_context) as normalize:
                    proposal = self.compile(ir, context)["output"]["form_proposal"]
                self.assertEqual(normalize.call_count, 1)
                self.assertEqual(proposal["status"], status, proposal)
                self.assertNotIn("actions", proposal)
                if code is not None:
                    self.assertEqual(proposal["diagnostics"][0]["code"], code)
                self.assertEqual(context, before)


class PartialFieldMenuTests(unittest.TestCase):
    def test_partial_menu_equals_full_menu_without_only_field_component_branches(self):
        draft = host()
        draft["proposalDraft"] = {"proposalId": "pending"}
        for context, components in ((None, None), (host(), ["Input", "Input.TextArea", "NumberPicker", "CustomButton"]),
                                    (draft, ["SelectSingle", "Radio.Group"]), (host("mobile", "grid"), ["Input"])):
            for selected in (None, {"form.field.define"}, {"proposal.begin", "form.property.change"}):
                with self.subTest(context=context is not None, components=components, selected=selected):
                    kwargs = {"components": components, "properties": [], "only": selected}
                    before = deepcopy((context, kwargs))
                    full = PROPOSAL.proposal_capabilities(context, **kwargs)
                    expected = deepcopy(full)
                    for entry in expected:
                        if entry["capability"] == "form.field.define":
                            self.assertTrue(entry["slots_schema"].pop("oneOf"))
                    self.assertEqual(PROPOSAL.proposal_capabilities(context, partial_fields=True, **kwargs), expected)
                    self.assertEqual(PROPOSAL.proposal_capabilities(context, partial_fields=False, **kwargs), full)
                    self.assertEqual((context, kwargs), before)

    def test_partial_field_menu_does_not_copy_component_branches_before_discarding(self):
        components = ["Input", "Input.TextArea", "NumberPicker", "CustomButton"]
        copied_field_schemas = []

        def record_copy(value):
            if isinstance(value, dict) and value.get("required") == ["client_ref", "component_name", "label"]:
                copied_field_schemas.append(value)
            return deepcopy(value)

        with patch.object(PROPOSAL, "deepcopy", side_effect=record_copy):
            full = PROPOSAL.proposal_capabilities(host(), components=components, properties=[], only={"form.field.define"})
        self.assertEqual(len(copied_field_schemas), len(components))
        self.assertEqual(len(full[0]["slots_schema"]["oneOf"]), len(components))
        copied_field_schemas.clear()
        with patch.object(PROPOSAL, "deepcopy", side_effect=record_copy):
            partial = PROPOSAL.proposal_capabilities(host(), components=components, properties=[],
                only={"form.field.define"}, partial_fields=True)
        self.assertEqual(copied_field_schemas, [])
        self.assertNotIn("oneOf", partial[0]["slots_schema"])
        self.assertEqual(partial[0]["slots_schema"]["required"], ["client_ref", "component_name", "label"])
        self.assertIn("client_ref", partial[0]["slots_schema"]["properties"])

    def test_partial_menus_are_independent_mutable_objects(self):
        context, components = host(), ["Input", "NumberPicker"]
        properties = [{"component_name": "Input", "property": "descriptionDisplay"}]
        before = deepcopy((context, components, properties))
        kwargs = {"components": components, "properties": properties, "only": {"form.field.define"}, "partial_fields": True}
        menu = PROPOSAL.proposal_capabilities(context, **kwargs)
        expected = deepcopy(menu)
        menu[0]["slots_schema"]["required"].clear()
        menu[0]["slots_schema"]["properties"]["component_name"]["enum"].clear()
        menu[0]["slots_schema"]["properties"]["properties"].clear()
        menu[0]["slots_schema"]["properties"]["props"].clear()
        self.assertEqual(PROPOSAL.proposal_capabilities(context, **kwargs), expected)
        self.assertEqual((context, components, properties), before)

    def test_partial_menu_does_not_authorize_unavailable_creation(self):
        context = restrict(host(), {"components": {"Input": {"create": None}}})
        before = deepcopy(context)
        with patch.object(PROPOSAL, "field_properties_schema", side_effect=AssertionError("denied semantic schema")), \
             patch.object(PROPOSAL, "props_schema", side_effect=AssertionError("denied creation branches")):
            menu = PROPOSAL.proposal_capabilities(context, components=["Input"], only={"form.field.define"}, partial_fields=True)
        self.assertEqual(menu, [])
        proposal = PROPOSAL.compile_form_proposal(field_ir(), context)["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(context, before)
