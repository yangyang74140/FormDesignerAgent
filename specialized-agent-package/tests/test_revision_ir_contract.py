"""Pending-draft additions use one controlled entry, with content-free IR failures."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module
from test_capability_profile import host, restrict
from test_proposal_revision import generate, revision_ir
from workflow_fixtures import WorkflowTestCase, creation, item, plan, workflow

proposal_module = load_compiler_module("proposal")
revision_module = load_compiler_module("proposal_revision")


class RevisionIRContractTests(WorkflowTestCase):
    def pending(self):
        context = host()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        context["selection"] = {}
        original = generate(context)
        self.assertEqual(original["status"], "ready", original)
        context["proposalDraft"] = deepcopy(original)
        context["proposalDraft"]["actions"][1]["display"]["selectedByDefault"] = False
        return context, original

    async def test_all_revision_additions_offer_only_the_explicit_action_entry(self):
        options = [{"label": label, "value": str(index)}
                   for index, label in enumerate(("甲", "乙", "丙"), 1)]
        for component, props in (
            ("Input", {"placeholder": "请输入内容"}),
            ("Input.TextArea", {"placeholder": "请补充说明"}),
            ("SelectSingle", {"options": options}),
            ("NumberPicker", {}),
            ("CustomButton", {}),
        ):
            with self.subTest(component=component):
                context, original = self.pending()
                before = deepcopy(context)
                label = "追加配置项"
                addition = {"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": "component_01", "componentName": component,
                    "props": {"label": label, **props}, "target": {"kind": "root", "index": 1}}}}

                def response(request):
                    menu = {entry["capability"] for entry in request["allowed_capabilities"]}
                    candidate = (creation(label, component, **props)["plan_items"][0]
                                 if "form.field.define" in menu else addition)
                    return revision_ir(original, removed=[original["actions"][0]["actionId"]],
                                       additions=[candidate])

                run = self.runner(plan(item(label=label, component=component),
                    item("form_actions", label="报销类型", component="Input", capability="form.remove_component"),
                    base_proposal_id=original["proposalId"]), [response], context=context)
                result = await self.finish(run)

                self.assertEqual(result["status"], "completed", result)
                revised = result["output"]["form_proposal"]
                self.assertEqual(revised["status"], "ready", revised)
                menu = {entry["capability"] for entry in run.calls[-1]["allowed_capabilities"]}
                self.assertNotIn("form.field.define", menu)
                self.assertIn("form.add_component", menu)
                self.assertEqual(len(revised["actions"]), 2)
                self.assertEqual(revised["baseProposalId"], original["proposalId"])
                self.assertEqual(revised["presentation"], original["presentation"])
                retained = deepcopy(before["proposalDraft"]["actions"][1])
                retained["payload"]["target"]["index"] = 0
                self.assertEqual(revised["actions"][0], retained)
                self.assertEqual(revised["actions"][1]["payload"]["props"]["label"], label)
                self.assertEqual(revised["actions"][1]["payload"]["componentName"], component)
                self.assertTrue(all(action["action"] == "form.add_component" for action in revised["actions"]))
                self.assertEqual(context, before)
                self.assertEqual(len(run.calls), 2)
                self.assertEqual(len(run.delivered), 1)
                run.step.clarification.request.assert_not_awaited()

    def choice_revision(self, component):
        context, original = self.pending()
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "choice_01", "componentName": component,
            "props": {"label": "办理渠道", "required": False, "options": [
                {"label": "线上", "value": "01"}, {"label": "现场", "value": "2"},
            ]}, "target": {"kind": "root", "index": 1}}}}
        work = plan(item(label="办理渠道", component=component),
            item("form_actions", label="报销类型", component="Input", capability="form.remove_component"),
            base_proposal_id=original["proposalId"])
        clean = revision_ir(original, removed=[original["actions"][0]["actionId"]], additions=[addition])
        invalid = deepcopy(clean)
        for option in invalid["plan_items"][1]["slots"]["payload"]["props"]["options"]:
            option["primaryKey"] = "PRIVATE_ID_" + option["value"]
        return context, work, invalid, clean

    async def test_choice_identity_repair_keeps_the_entire_revision(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            with self.subTest(component=component):
                context, work, invalid, clean = self.choice_revision(component)
                before = deepcopy(context)
                result, run = await self.run_workflow(work, [invalid, clean], context=context)
                self.assertEqual(result["status"], "completed", result)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(run.calls), 3)
                self.assertEqual(run.calls[-1]["input_data"]["revision_repair"]["ir"], clean)
                self.assertEqual(len(run.delivered), 1)
                retained, added = proposal["actions"]
                self.assertEqual(retained["actionId"], before["proposalDraft"]["actions"][1]["actionId"])
                self.assertFalse(retained["display"]["selectedByDefault"])
                self.assertEqual(added["payload"]["props"]["options"],
                                 clean["plan_items"][1]["slots"]["payload"]["props"]["options"])
                self.assertEqual(run.step.context, before)

    async def test_choice_repair_cannot_drop_removal_change_values_or_retry_again(self):
        for fault in ("repeated", "removal", "options", "target", "required_type", "only_removal"):
            with self.subTest(fault=fault):
                context, work, invalid, corrected = self.choice_revision("SelectSingle")
                entries = corrected["plan_items"]
                if fault == "repeated":
                    corrected = invalid
                elif fault == "removal":
                    entries[0]["slots"]["draft_revision"]["remove_action_ids"].clear()
                elif fault == "options":
                    entries[1]["slots"]["payload"]["props"]["options"][0]["value"] = "1"
                elif fault == "target":
                    entries[1]["slots"]["payload"]["target"]["index"] = 0
                elif fault == "required_type":
                    entries[1]["slots"]["payload"]["props"]["required"] = 0
                else:
                    entries.pop()
                result, run = await self.run_workflow(work, [invalid, corrected], context=context)
                self.assertEqual(result["status"], "failed", result)
                self.assertEqual(len(run.calls), 3)
                self.assertTrue(result["abort_run"])
                self.assertFalse(run.delivered)
                self.assertNotIn("PRIVATE_ID", json.dumps(result))
                if fault == "repeated":
                    diagnostic = result["diagnostics"][0]
                    self.assertEqual(diagnostic["code"], "FORM_COMPONENT_IR_SLOTS_INVALID")
                    self.assertEqual(diagnostic["path"], "$.plan_items[1].slots.payload.props.options[0]")
                    self.assertEqual(diagnostic["allowedSlots"], ["label", "value"])

    async def test_choice_identity_and_planning_mismatch_cannot_use_unfrozen_repair(self):
        context, work, invalid, corrected = self.choice_revision("SelectSingle")
        invalid["plan_items"][1]["slots"]["payload"]["props"]["label"] = "其他字段"
        corrected["plan_items"][0]["slots"]["draft_revision"]["remove_action_ids"].clear()
        result, run = await self.run_workflow(work, [invalid, corrected], context=context)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_ADDITIONS_MISMATCH")
        self.assertEqual(len(run.calls), 2)
        self.assertFalse(run.delivered)

    async def test_choice_unknown_option_configuration_is_not_an_identity_repair(self):
        context, work, invalid, _ = self.choice_revision("SelectSingle")
        invalid["plan_items"][1]["slots"]["payload"]["props"]["options"][1]["PRIVATE_KEY"] = "PRIVATE_VALUE"
        result, run = await self.run_workflow(work, [invalid], context=context)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["diagnostics"][0]["code"], "FORM_COMPONENT_IR_SLOTS_INVALID")
        self.assertEqual(len(run.calls), 2)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertFalse(run.delivered)

    async def test_multiple_creates_and_removals_preserve_any_retained_draft(self):
        for existing, removed_count in ((False, 0), (False, 2), (True, 1), (True, 2)):
            with self.subTest(existing=existing, removed_count=removed_count):
                if existing:
                    context = host()
                    original = generate(context)
                    context["proposalDraft"] = deepcopy(original)
                else:
                    context, original = self.pending()
                before = deepcopy(context)
                labels = ("补充记录", "数量说明", "联系信息")
                components = ("Input.TextArea", "NumberPicker", "Input")
                start = len(context["currentSchema"]["fields"]) + 2 - removed_count
                additions = [{"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": original["actions"][0]["payload"]["clientRef"],
                    "componentName": component, "props": {"label": label},
                    "target": {"kind": "root", "index": start + index}}}}
                    for index, (label, component) in enumerate(zip(labels, components))]
                removed = original["actions"][:removed_count]
                work = [item(label=label, component=component) for label, component in zip(labels, components)]
                work.extend(item("form_actions", label=action["payload"]["props"]["label"],
                    component=action["payload"]["componentName"], capability="form.remove_component") for action in removed)
                run = self.runner(plan(*work, base_proposal_id=original["proposalId"]),
                    [revision_ir(original, removed=[action["actionId"] for action in removed], additions=additions)], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                revised = result["output"]["form_proposal"]
                self.assertEqual(revised["status"], "ready", revised)
                actions = revised["actions"]
                self.assertEqual(len(actions), 5 - removed_count)
                retained = deepcopy(before["proposalDraft"]["actions"][removed_count:])
                for index, action in enumerate(retained, len(context["currentSchema"]["fields"])):
                    action["payload"]["target"]["index"] = index
                self.assertEqual(actions[:-3], retained)
                self.assertEqual([action["payload"]["props"]["label"] for action in actions[-3:]], list(labels))
                self.assertEqual([action["payload"]["componentName"] for action in actions[-3:]], list(components))
                self.assertEqual(len({action["payload"]["clientRef"] for action in actions}), len(actions))
                self.assertEqual(len({action["payload"]["props"]["name"] for action in actions}), len(actions))
                self.assertEqual(revised["mode"], original["mode"])
                self.assertEqual(revised["presentation"], original["presentation"])
                self.assertEqual(context, before)
                self.assertEqual(len(run.delivered), 1)
                run.step.clarification.request.assert_not_awaited()

    async def test_new_actions_keep_root_and_real_anchor_position_semantics(self):
        for target in ({"kind": "root"}, {"kind": "root", "index": 0},
                       {"kind": "relative", "anchorNodeId": "existing", "position": "before"},
                       {"kind": "relative", "anchorNodeId": "existing", "position": "after"}):
            with self.subTest(target=target):
                context = host()
                original = generate(context)
                context["proposalDraft"] = deepcopy(original)
                before = deepcopy(context)
                addition = {"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": "positioned", "componentName": "Input", "props": {"label": "新位置字段"},
                    "target": target}}}
                references = ([{"node_id": "existing", "property": "label"}]
                              if target["kind"] == "relative" else [])
                run = self.runner(plan(item(label="新位置字段", references=references),
                    base_proposal_id=original["proposalId"]), [revision_ir(original, additions=[addition])], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "completed", result)
                revised = result["output"]["form_proposal"]
                self.assertEqual(revised["status"], "ready", revised)
                self.assertEqual(revised["actions"][:-1], original["actions"])
                self.assertEqual(revised["actions"][-1]["payload"]["target"], target)
                self.assertEqual(context, before)

    async def test_first_creation_keeps_its_field_definition_entry(self):
        run = self.runner(plan(item(label="初始字段")), [creation("初始字段", required=False)])
        result = await self.finish(run)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
        self.assertIn("form.field.define", {entry["capability"] for entry in run.calls[-1]["allowed_capabilities"]})

    async def test_revision_cannot_bypass_the_menu_by_returning_a_field_definition(self):
        context, original = self.pending()
        invalid = creation("新增项", name="extra_name")["plan_items"][0]
        run = self.runner(plan(item(label="新增项"), base_proposal_id=original["proposalId"]),
                          [revision_ir(original, additions=[invalid])], context=context)
        result = await self.finish(run)
        self.assertEqual(result["status"], "failed", result)
        diagnostic = next(entry for entry in result["diagnostics"]
                          if entry["code"] == "FORM_COMPONENT_IR_STRUCTURE_INVALID")
        self.assertEqual(diagnostic["reason"], "unsupported_capability")
        self.assertEqual(diagnostic["path"], "$.plan_items[1].capability")
        self.assertTrue(result["abort_run"])
        self.assertFalse(run.delivered)

    async def test_revision_structure_errors_identify_the_action_without_exposing_values(self):
        for case, mutate, expected_path, reason in (
            ("missing-payload", lambda entry: entry["slots"].pop("payload"),
             "$.plan_items[1].slots", "missing_required"),
            ("missing-target", lambda entry: entry["slots"]["payload"].pop("target"),
             "$.plan_items[1].slots.payload", "missing_required"),
            ("missing-anchor", lambda entry: entry["slots"]["payload"].update(target={"kind": "relative", "position": "after"}),
             "$.plan_items[1].slots.payload.target", "missing_required"),
            ("invalid-component", lambda entry: entry["slots"]["payload"].update(componentName=["PRIVATE_VALUE"]),
             "$.plan_items[1].slots.payload.componentName", "invalid_value"),
            ("invalid-position", lambda entry: entry["slots"]["payload"].update(target={"kind": "root", "index": "PRIVATE_VALUE"}),
             "$.plan_items[1].slots.payload.target.index", "invalid_value"),
        ):
            with self.subTest(case=case):
                context, original = self.pending()
                before = deepcopy(context)
                addition = {"capability": "form.add_component", "slots": {"payload": {
                    "clientRef": "extra", "componentName": "Input", "props": {"label": "PRIVATE_LABEL"},
                    "target": {"kind": "root", "index": 2}}}}
                mutate(addition)
                run = self.runner(plan(item(label="PRIVATE_LABEL"), base_proposal_id=original["proposalId"]),
                    [revision_ir(original, additions=[addition])], context=context)
                result = await self.finish(run)
                self.assertEqual(result["status"], "failed", result)
                diagnostic = next(entry for entry in result["diagnostics"]
                                  if entry["code"] == "FORM_COMPONENT_IR_STRUCTURE_INVALID")
                self.assertEqual(diagnostic["path"], expected_path)
                self.assertEqual(diagnostic["reason"], reason)
                self.assertEqual(diagnostic["source"], "component_revision_invalid")
                self.assertEqual(diagnostic["capability"], "form.add_component")
                self.assertEqual(diagnostic["planItemIndex"], 1)
                self.assertNotIn("PRIVATE_VALUE", json.dumps(result))
                self.assertNotIn("PRIVATE_LABEL", json.dumps(result))
                self.assertTrue(result["abort_run"])
                self.assertEqual(context, before)
                self.assertFalse(run.delivered)

    async def test_revision_menu_does_not_grant_denied_creation(self):
        context, original = self.pending()
        restrict(context, {"components": {"NumberPicker": {"create": None}}})
        original = generate(context)
        context["proposalDraft"] = original
        addition = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "extra", "componentName": "NumberPicker", "props": {"label": "数量"},
            "target": {"kind": "root", "index": 2}}}}
        run = self.runner(plan(item(label="数量", component="NumberPicker"),
            base_proposal_id=original["proposalId"]), [revision_ir(original, additions=[addition])], context=context)
        result = await self.finish(run)
        proposal = (result.get("output") or {}).get("form_proposal", {})
        self.assertNotEqual(proposal.get("status"), "ready", result)
        self.assertNotIn("actions", proposal)


class RevisionCompilerContractTests(unittest.TestCase):
    def test_whole_batch_compiler_also_rejects_the_obsolete_revision_addition_entry(self):
        for remove_all in (False, True):
            with self.subTest(remove_all=remove_all):
                context = host()
                original = generate(context)
                context["proposalDraft"] = deepcopy(original)
                before = deepcopy(context)
                old_entry = creation("新建议", name="new_suggestion", client_ref="new-suggestion")["plan_items"][0]
                ir = revision_ir(original,
                    removed=[action["actionId"] for action in original["actions"]] if remove_all else [],
                    additions=[old_entry])
                result = proposal_module.compile_form_proposal(ir, context)["output"]["form_proposal"]
                self.assertEqual(result["status"], "unsupported", result)
                self.assertEqual(result["diagnostics"][0]["code"], "DRAFT_ADDITION_ENTRY_UNSUPPORTED")
                self.assertNotIn("actions", result)
                self.assertEqual(context, before)


class RevisionMenuTests(unittest.TestCase):
    def test_revision_uses_isolated_creation_option_schemas(self):
        creation_module = load_compiler_module("creation")
        context = host()
        context["proposalDraft"] = {"proposalId": "pending-draft"}

        def options_schema():
            menu = revision_module.revision_capabilities(context, components=["SelectSingle"], properties=[])
            add = next(entry for entry in menu if entry["capability"] == "form.add_component")
            props = add["slots_schema"]["properties"]["payload"]["properties"]["props"]
            return props["properties"]["options"]

        schema = options_schema()
        self.assertFalse(schema["items"]["additionalProperties"])
        self.assertEqual(set(schema["items"]["properties"]), {"label", "value"})
        self.assertEqual(set(schema["items"]["required"]), {"label", "value"})
        for component in workflow.OPTION_COMPONENTS:
            self.assertEqual(schema, creation_module.creation_schemas(component)["options"])
        schema["items"]["properties"].clear()
        self.assertEqual(options_schema(), creation_module.creation_schemas("SelectSingle")["options"])

    def test_revision_keeps_other_capability_declarations_and_skips_field_schema_work(self):
        context = host()
        context["proposalDraft"] = {"proposalId": "pending-draft"}
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}]}
        before = deepcopy((context, scope))
        full = proposal_module.proposal_capabilities(context, **scope)
        with patch.object(proposal_module, "_field_definition_capability", side_effect=AssertionError("unused field schema")):
            actual = revision_module.revision_capabilities(context, **scope)
            discussion = revision_module.revision_capabilities(context, **scope, discussion=True)
        expected = {entry["capability"]: entry for entry in full if entry["capability"] != "form.field.define"}
        self.assertEqual({entry["capability"] for entry in actual}, set(expected))
        for entry in actual:
            if entry["capability"] != "form.add_component":
                self.assertEqual(entry, expected[entry["capability"]])
        self.assertEqual({entry["capability"] for entry in discussion},
                         {"proposal.no_change", "proposal.unsupported", "proposal.needs_clarification"})
        actual[0]["slots_schema"].clear()
        self.assertEqual((context, scope), before)
        self.assertTrue(revision_module.revision_capabilities(context, **scope)[0]["slots_schema"])


class ShapeDiagnosticTests(unittest.TestCase):
    def test_discriminated_union_keeps_the_matching_branches_missing_slot(self):
        schema = {"oneOf": [
            {"type": "object", "additionalProperties": False, "required": ["kind", "index"],
             "properties": {"kind": {"const": "root"}, "index": {"type": "integer"}}},
            {"type": "object", "additionalProperties": False, "required": ["kind", "anchorNodeId"],
             "properties": {"kind": {"const": "relative"}, "anchorNodeId": {"type": "string"}}},
        ]}
        with self.assertRaises(ValueError) as raised:
            workflow._shape({"kind": "relative"}, schema, path="$.payload.target")
        diagnostic = getattr(raised.exception, "diagnostic", {})
        self.assertEqual(diagnostic.get("reason"), "missing_required")
        self.assertEqual(diagnostic.get("path"), "$.payload.target")
        self.assertEqual(diagnostic.get("missingSlots"), ["anchorNodeId"])

    def test_failed_union_diagnostics_do_not_repair_or_expose_unknown_slots(self):
        schema = {"oneOf": [
            {"type": "object", "additionalProperties": False, "required": ["kind"],
             "properties": {"kind": {"const": "root"}}},
            {"type": "object", "additionalProperties": False, "required": ["kind"],
             "properties": {"kind": {"const": "relative"}}},
        ]}
        for key in ("PRIVATE_KEY", "label.options", "items[123]"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError) as raised:
                    workflow._shape({"kind": "root", key: "PRIVATE_VALUE"}, schema, path="$.payload.target")
                result = workflow._failed(raised.exception, "component_revision_invalid")
                self.assertEqual(result["diagnostics"][0]["code"], "FORM_COMPONENT_IR_SLOTS_INVALID")
                self.assertEqual(result["diagnostics"][0]["path"], "$.payload.target")
                self.assertNotIn(key, json.dumps(result))
                self.assertNotIn("PRIVATE", json.dumps(result))

    def test_union_and_private_paths_do_not_expose_business_keys_or_values(self):
        for schema, value, path, expected in (
            ({"oneOf": [{"type": "string"}, {"type": "string"}]}, "PRIVATE_VALUE", "$.props", "union_ambiguous"),
            ({"anyOf": [{"type": "number"}, {"type": "boolean"}]}, "PRIVATE_VALUE", "$.props.PRIVATE_KEY", "union_no_match"),
        ):
            with self.subTest(expected=expected), self.assertRaises(ValueError) as raised:
                workflow._shape(value, schema, path=path)
            result = workflow._failed(raised.exception, "component_revision_invalid")
            diagnostic = result.get("diagnostics", [{}])[0]
            self.assertEqual(diagnostic.get("reason"), expected)
            self.assertEqual(diagnostic.get("path"), "$.props")
            self.assertNotIn("PRIVATE", json.dumps(result))

    def test_structure_diagnostics_do_not_relax_registered_unions(self):
        for schema, values in (
            ({"type": "string", "oneOf": [{"type": "string"}, {"type": "integer"}]}, ("ok",)),
            ({"type": "number", "anyOf": [{"type": "integer"}, {"type": "number"}]}, (2, 2.5)),
        ):
            for value in values:
                workflow._shape(value, schema)
