"""Negotiated PC creation and ordered mixed change contracts."""
from copy import deepcopy
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_properties import host, change

proposal = load_compiler_module("proposal")


def context():
    value = host()
    value["capabilities"].update(
        supportedProposalContracts=["form_change_proposal.v1"],
        supportedPresentationKinds=["shared.form-create-confirm", "shared.form-change-confirm"],
        actions=[*proposal.ACTION_KINDS, "form.apply_property_change", "form.undo_property_transaction"],
    )
    value["capabilities"]["components"]["Input"]["writableProps"] = ["name", "label", "placeholder", "required"]
    value["capabilities"].pop("supportedActionVersions", None)
    value["supportedActionVersions"] = {
        action: ["1.0", "form_change_actions.v1"] for action in value["capabilities"]["actions"]}
    value["supportedActionVersions"]["form.undo_property_transaction"] = ["form_property_actions.v1"]
    value["currentSchema"]["fields"].append({"id": "b", "componentName": "Input", "isSaved": False, "props": {"label": "待删", "name": "old"}})
    return value


def compile_work(work, ctx=None, kind="form_changes", mode="append", **placement):
    items = [{"capability": "proposal.begin", "slots": {"summary": "新增备注、修改提示并删除旧字段", "title": "表单变更", "result_kind": kind, "mode": mode, **placement}}, *work]
    return proposal.compile_form_proposal({"plan_items": items}, ctx or context())["output"]["form_proposal"]


def add():
    return {"capability": "form.add_component", "slots": {"payload": {"clientRef": "new-note", "componentName": "Input", "props": {"label": "备注", "name": "new_note"}, "target": {"kind": "root", "index": 2}}}}


def remove(node="b"):
    return {"capability": "form.remove_component", "slots": {"payload": {"nodeId": node}}}


def define_field(name, label):
    return {"capability": "form.field.define", "slots": {"client_ref": name, "component_name": "Input", "label": label, "name": name}}


class ChangeContractTests(unittest.TestCase):
    def test_original_intent_selects_card_and_corrects_conflicting_mode(self):
        for empty in (False, True):
            ctx = context()
            ctx["canvas"]["isBlank"] = empty
            if empty:
                ctx["currentSchema"]["fields"] = []
            for intent in ("field_change", "form_creation"):
                with self.subTest(empty=empty, intent=intent):
                    replace = empty and intent == "form_creation"
                    work = [define_field("new_note", "备注")]
                    result = compile_work(work, ctx, "form_fields", "append" if replace else "replace_empty_form",
                                          request_intent=intent)
                    self.assertEqual(result["status"], "ready", result)
                    self.assertEqual(result["presentation"]["kind"], "shared.form-create-confirm" if intent == "form_creation"
                                     else "shared.form-change-confirm")
                    self.assertEqual(result["mode"], "replace_empty_form" if replace else "append")
                    self.assertEqual(result["contractVersion"], "form_agent_proposal.v1" if replace else "form_change_proposal.v1")
                    self.assertEqual(result["actionVersion"], "1.0" if replace else "form_change_actions.v1")
                    self.assertEqual(result["actions"][0]["payload"]["target"], {"kind": "root", "index": 0 if empty else 2})

    def test_whole_form_incremental_paths_keep_actions_and_authorization(self):
        field = define_field("new_note", "备注")
        update = {"capability": "form.update_component", "slots": {"payload": {
            "nodeId": "a", "changes": {"label": "新名称"}}}}
        for kind, work in (("form_fields", [field, change()]), ("form_fields", [field, update]),
                           ("form_actions", [update]), ("property_changes", [change()]),
                           ("form_changes", [add(), change(), remove()])):
            with self.subTest(kind=kind, work=work):
                result = compile_work(work, kind=kind, mode="replace_empty_form", request_intent="form_creation")
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["presentation"]["kind"], "shared.form-create-confirm")
                baseline = compile_work(work, request_intent="field_change")
                for key in ("mode", "contractVersion", "actionVersion"):
                    self.assertEqual(result[key], baseline[key])
                self.assertEqual(len(result["actions"]), len(baseline["actions"]))
                for actual, expected in zip(result["actions"], baseline["actions"]):
                    self.assertEqual(actual, {**expected, "actionId": actual["actionId"]})
                for missing in ("shared.form-create-confirm", "shared.form-change-confirm"):
                    ctx = context()
                    ctx["capabilities"]["supportedPresentationKinds"].remove(missing)
                    blocked = compile_work(work, ctx, kind, request_intent="form_creation")
                    self.assertEqual(blocked["status"], "unsupported", blocked)
                    self.assertNotIn("actions", blocked)
                    self.assertNotIn("presentation", blocked)
        ctx = context()
        ctx["capabilities"]["supportedPresentationKinds"].remove("shared.form-create-confirm")
        self.assertEqual(compile_work([field], ctx, request_intent="field_change")["status"], "ready")

    def test_mixed_whole_form_does_not_bypass_revision_conflict(self):
        ctx = context()
        ctx["executionResult"] = {"status": "conflict"}
        result = compile_work([define_field("new_note", "备注"), remove()], ctx, "form_fields",
                              mode="replace_empty_form", request_intent="form_creation")
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], "REVISION_CONFLICT")
        self.assertNotIn("actions", result)

    def test_empty_canvas_missing_fields_still_requests_business_information(self):
        ctx = context()
        ctx["currentSchema"]["fields"] = []
        ctx["canvas"]["isBlank"] = True
        result = compile_work([], ctx, "form_fields", "replace_empty_form", request_intent="field_change")
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertNotIn("actions", result)
        self.assertNotIn("准备空白表单", result["question"])

    def test_mixed_order_single_source_and_snapshot_isolation(self):
        ctx = context()
        before = deepcopy(ctx)
        result = compile_work([add(), change(), remove()], ctx)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["contractVersion"], "form_change_proposal.v1")
        self.assertEqual(result["actionVersion"], "form_change_actions.v1")
        self.assertEqual(result["presentation"], {"kind": "shared.form-change-confirm", "title": "表单变更"})
        self.assertEqual([a["action"] for a in result["actions"]], ["form.add_component", "form.apply_property_change", "form.remove_component"])
        self.assertEqual(result["actions"][1]["preconditions"]["before"], {"exists": True, "value": "旧"})
        self.assertEqual(result["catalogVersion"], "properties.v1")
        self.assertEqual(ctx, before)

    def test_per_action_versions_require_exact_current_grants(self):
        ctx = context()
        self.assertEqual(compile_work([add(), change(), remove()], ctx)["status"], "ready")
        for denied in ([], ["1.0"], None, "unknown"):
            scoped = deepcopy(ctx)
            scoped["supportedActionVersions"]["form.remove_component"] = denied
            result = compile_work([remove()], scoped)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)
        scoped = deepcopy(ctx)
        scoped["supportedActionVersions"].pop("form.remove_component")
        self.assertEqual(compile_work([remove()], scoped)["status"], "unsupported")

    def test_overlap_is_nonexecutable(self):
        for work in ([remove("a"), change()], [change(), remove("a")], [change(), change()], [change(), {"capability": "form.update_component", "slots": {"payload": {"nodeId": "a", "changes": {"label": "新名"}}}}]):
            result = compile_work(work)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)

    def test_missing_negotiation_rejects_mixed_and_pure_paths(self):
        for key in ("supportedProposalContracts", "supportedPresentationKinds"):
            ctx = context()
            ctx["capabilities"].pop(key)
            self.assertEqual(compile_work([add(), change()], ctx)["status"], "unsupported")
            legacy = compile_work([remove()], ctx, "form_actions")
            self.assertEqual(legacy["status"], "unsupported")
            self.assertNotIn("actions", legacy)
        ctx = context()
        ctx["supportedActionVersions"]["form.apply_property_change"].remove("form_change_actions.v1")
        self.assertEqual(compile_work([add(), change()], ctx)["status"], "unsupported")

    def test_pure_paths_upgrade_and_catalog_is_conditional(self):
        ctx = context()
        ctx["capabilities"].pop("catalogVersion")
        result = compile_work([remove()], ctx, "form_actions")
        self.assertEqual(result["contractVersion"], "form_change_proposal.v1")
        self.assertNotIn("catalogVersion", result)
        self.assertEqual(compile_work([change()], ctx)["status"], "unsupported")
        self.assertEqual(compile_work([change()], kind="property_changes")["contractVersion"], "form_change_proposal.v1")

    def test_creation_uses_negotiated_kind_and_exact_version(self):
        ctx = context()
        ctx["currentSchema"]["fields"] = []
        field = {"capability": "form.field.define", "slots": {"client_ref": "name", "component_name": "Input", "label": "姓名", "name": "name"}}
        result = compile_work([field], ctx, "form_fields", "replace_empty_form")
        self.assertEqual(result["contractVersion"], "form_agent_proposal.v1")
        self.assertEqual(result["actionVersion"], "1.0")
        self.assertEqual(result["presentation"]["kind"], "shared.form-create-confirm")
        self.assertEqual([a["action"] for a in result["actions"]], ["form.add_component"])
        self.assertEqual(compile_work([field], kind="form_fields")["contractVersion"], "form_change_proposal.v1")

    def test_revision_and_existing_property_target_required(self):
        for key in ("schemaId", "revision"):
            ctx = context()
            ctx["target"].pop(key)
            self.assertEqual(compile_work([remove()], ctx)["status"], "unsupported")
        self.assertNotEqual(compile_work([add(), change(node_id="new-note")])["status"], "ready")

    def test_property_dependencies_survive_interleaving(self):
        result = compile_work([change("required", True), add(), change("requiredMessage", "请填写")])
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][2]["dependsOn"], [result["actions"][0]["actionId"]])

    def test_input_format_rules_use_the_main_compiler_and_mode_gates(self):
        ctx = context()
        ctx["capabilities"]["components"]["Input"]["properties"]["formatValidation"].update(
            handlerId="format-validation.v1", valueSchema={"type": "object", "properties": {
                "format": {"type": "string"}, "message": {"type": "string", "maxLength": 200},
            }, "required": ["format"], "additionalProperties": False})
        ctx["currentSchema"]["fields"][0]["props"].update(format="phone", formatMessage="旧提示")
        original = deepcopy(ctx)
        for device in ("pc", "mobile"):
            for layout in ("flow", "grid"):
                with self.subTest(device=device, layout=layout):
                    scoped = deepcopy(ctx)
                    scoped["canvas"].update(deviceMode=device, layoutMode=layout)
                    result = compile_work([change("formatValidation", {"format": "email"})], scoped)
                    if (device, layout) == ("pc", "flow"):
                        self.assertEqual(result["status"], "ready", result)
                        self.assertEqual(result["actions"][0]["payload"]["value"], {"format": "email"})
                        self.assertEqual(result["actions"][0]["preconditions"]["before"], {"exists": True, "value": {"format": "phone", "message": "旧提示"}})
                    else:
                        self.assertEqual(result["status"], "unsupported", result)
                        self.assertNotIn("actions", result)
        self.assertEqual(ctx, original)
        ctx["currentSchema"]["fields"][0]["props"]["validation"] = {"pattern": "^x+$"}
        result = compile_work([change("formatValidation", {"format": "email"})], ctx)
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertNotIn("actions", result)
        ctx["currentSchema"]["fields"][0]["props"].pop("validation")
        ctx["capabilities"]["components"]["Input"]["properties"].pop("formatValidation")
        result = compile_work([change("placeholder", "新提示"), change("formatValidation", {"format": "email"})], ctx)
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)

    def test_legacy_result_kind_mixed_request_is_negotiated_or_refused(self):
        result = compile_work([add(), change()], kind="form_actions")
        self.assertEqual(result["contractVersion"], "form_change_proposal.v1")
        ctx = context()
        ctx["capabilities"].pop("supportedProposalContracts")
        result = compile_work([add(), change()], ctx, "property_changes")
        self.assertEqual(result["status"], "unsupported")
        self.assertNotIn("actions", result)

    def test_copy_source_modified_in_same_batch_is_refused(self):
        ctx = context()
        ctx["nodePolicies"]["b"] = deepcopy(ctx["nodePolicies"]["a"])
        result = compile_work([change("placeholder", "new"), change("placeholder", operation="copy", node_id="b", source_node_id="a")], ctx)
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)

    def test_published_examples_are_current_compiler_output(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / "doc"
        for prefix in ("form-change", "form-create", "property"):
            with self.subTest(prefix=prefix):
                ctx = json.loads((root / (prefix + "-context.example.json")).read_text())
                ir = json.loads((root / (prefix + "-ir.example.json")).read_text())
                expected = json.loads((root / (prefix + "-proposal.example.json")).read_text())
                self.assertEqual(proposal.compile_form_proposal(ir, ctx)["output"]["form_proposal"], expected)

    def test_old_cards_and_property_write_versions_never_authorize_mutations(self):
        for kinds in (["shared.table-field-confirm"], ["shared.component-property-checklist"], []):
            ctx = context()
            ctx["capabilities"]["supportedPresentationKinds"] = kinds
            for work, kind in (([remove()], "form_actions"), ([change()], "property_changes")):
                result = compile_work(work, ctx, kind)
                self.assertEqual(result["status"], "unsupported", result)
                self.assertNotIn("actions", result)
                self.assertNotIn("presentation", result)
        from compiler_package import load_compiler_module as raw_module
        from test_capability_profile import host as current_host
        ctx = current_host()
        ctx["capabilities"]["restrictions"] = {"supportedActionVersions": {
            "form.apply_property_change": []}}
        result = raw_module("proposal").compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"summary": "修改提示。", "result_kind": "property_changes"}},
            change(node_id="existing"),
        ]}, ctx)["output"]["form_proposal"]
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], "ACTION_VERSION_UNSUPPORTED")
        self.assertNotIn("actions", result)

    def test_create_requires_exact_action_version_and_no_old_kind_fallback(self):
        ctx = context()
        ctx["currentSchema"]["fields"] = []
        field = {"capability": "form.field.define", "slots": {"client_ref": "note", "component_name": "Input", "label": "备注", "name": "note_new"}}
        for declaration in (None, [], ["form_change_actions.v1"], ["form_actions.v2"]):
            ctx["supportedActionVersions"]["form.add_component"] = declaration
            result = compile_work([field], ctx, "form_fields", "replace_empty_form")
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("presentation", result)
        ctx["supportedActionVersions"]["form.add_component"] = ["1.0"]
        self.assertEqual(compile_work([field], ctx, "form_fields", "replace_empty_form")["status"], "ready")
        ctx["capabilities"]["supportedPresentationKinds"] = ["shared.table-field-confirm"]
        result = compile_work([field], ctx, "form_fields", "replace_empty_form")
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)

    def test_query_and_undo_do_not_require_change_negotiation(self):
        from test_properties import run
        ctx = context()
        for key in ("supportedProposalContracts", "supportedPresentationKinds", "supportedActionVersions"):
            ctx["capabilities"].pop(key, None)
        ctx["supportedActionVersions"] = {"form.undo_property_transaction": ["form_property_actions.v1"]}
        ctx["history"] = {"canUndo": True, "transactionId": "tx1", "revision": "r1"}
        query = run([{"capability": "form.property.query", "slots": {"node_id": "a", "property": "placeholder"}}], ctx, "property_query")
        self.assertEqual(query["status"], "ready", query)
        self.assertEqual(query["presentation"]["kind"], "component_property_query")
        undo = run([{"capability": "form.property.undo", "slots": {"transaction_id": "tx1"}}], ctx, "property_undo")
        self.assertEqual(undo["status"], "ready", undo)
        self.assertEqual(undo["presentation"]["kind"], "component_property_undo")

    def test_student_form_changes_compile_as_one_ordered_proposal(self):
        ctx = context()
        ctx["currentSchema"]["fields"][0]["props"].update(label="姓名", name="student_name")
        ctx["currentSchema"]["fields"][1]["props"].update(label="性别", name="gender")
        ctx["currentSchema"]["fields"].append({"id": "age", "componentName": "Input", "isSaved": False, "props": {"label": "年龄", "name": "age"}})
        ctx["nodePolicies"]["b"] = deepcopy(ctx["nodePolicies"]["a"])
        before = deepcopy(ctx)
        interest = define_field("interest", "兴趣")
        result = compile_work([change("label", "学生姓名"), change("required", True, node_id="b"), remove("age"), interest], ctx)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["presentation"]["kind"], "shared.form-change-confirm")
        actions = result["actions"]
        self.assertEqual([a["action"] for a in actions], ["form.apply_property_change", "form.apply_property_change", "form.remove_component", "form.add_component"])
        self.assertEqual([a["payload"].get("value") for a in actions[:2]], ["学生姓名", True])
        self.assertEqual(actions[2]["payload"]["nodeId"], "age")
        self.assertEqual(actions[3]["payload"]["props"]["label"], "兴趣")
        self.assertEqual(actions[3]["payload"]["target"], {"kind": "root", "index": 2})
        self.assertEqual(actions[3]["dependsOn"], [actions[2]["actionId"]])
        self.assertEqual(ctx, before)

    def test_default_append_with_interleaved_delete_keeps_trailing_non_field(self):
        ctx = context()
        ctx["currentSchema"]["fields"] += [
            {"id": "c", "componentName": "Input", "props": {"name": "keep"}},
            {"id": "trailing", "componentName": "Input", "componentCategory": "display", "props": {}},
        ]
        result = compile_work([define_field("first", "新增一"), remove(), define_field("second", "新增二")], ctx)
        self.assertEqual(result["status"], "ready", result)
        first, deletion, second = result["actions"]
        self.assertEqual([first["payload"]["target"]["index"], second["payload"]["target"]["index"]], [3, 3])
        self.assertEqual(first["dependsOn"], [])
        self.assertEqual(second["dependsOn"], [first["actionId"], deletion["actionId"]])

    def test_delete_then_default_append_at_field_limit(self):
        ctx = context()
        ctx["fieldNameRules"] = {"maxFields": 2}
        field = define_field("interest", "兴趣")
        result = compile_work([remove(), field], ctx)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][1]["payload"]["target"]["index"], 1)
        with self.assertRaisesRegex(ValueError, "字段数量超过宿主限制"):
            compile_work([field, remove()], ctx)

    def test_unresolved_structural_field_ir_overlap_is_rejected(self):
        field = define_field("note_new", "备注")
        for work, slots in (([field, add()], {}), ([remove(), field], {"target": {"kind": "root", "index": 0}})):
            with self.subTest(work=work, slots=slots):
                result = compile_work(work, **slots)
                self.assertEqual(result["status"], "unsupported")
                self.assertEqual(result["diagnostics"][0]["code"], "CHANGE_POSITION_OVERLAP")
                self.assertNotIn("actions", result)
