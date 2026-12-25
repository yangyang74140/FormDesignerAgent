"""Regression tests for the capability-aware form-agent.v1 proposal compiler."""

from copy import deepcopy
from types import SimpleNamespace
import unittest

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_field_list import apply_field_actions, assert_action_draft, assert_non_executable


proposal = load_compiler_module("proposal")
proposal_revision = load_compiler_module("proposal_revision")
component_workflow = load_compiler_module("component_workflow")


def host_context(**overrides):
    value = {
        "requestId": "req-test",
        "schemaVersion": "1.0.0",
        "target": {"schemaId": "leave-form", "formId": "form-1", "revision": "rev-10"},
        "currentSchema": {
            "schemaVersion": "1.0.0",
            "fields": [
                {"id": "reason", "componentName": "Input", "props": {"label": "事由", "name": "reason", "sourceFieldId": "stored-reason"}, "isSaved": True},
                {"id": "draft-choice", "componentName": "SelectSingle", "props": {"label": "类型", "name": "leave_type"}, "isSaved": False},
                {"id": "section", "componentName": "Tabs", "props": {}, "children": []},
            ],
        },
        "selection": {"nodeId": "reason", "parentId": None},
        "canvas": {"layoutMode": "flow", "deviceMode": "pc", "isBlank": False},
        "capabilities": {
            "contextVersion": "form_context.v1",
            "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-create-confirm", "shared.form-change-confirm"],
            "supportedActionVersions": ["1.0", "form_change_actions.v1"],
            "components": {
                "Input": {"writableProps": ["label", "name", "required", "placeholder"]},
                "SelectSingle": {"writableProps": ["label", "name", "required", "options"]},
                "CheckboxGroup": {"writableProps": ["label", "name", "required", "options"]},
                "Tabs": {},
            },
            "actions": [*proposal.ACTION_KINDS, "form.apply_property_change"],
            "componentConversion": {"contractVersion": "component_replacement.v1", "atomic": True},
            "catalogVersion": "component-properties.v1",
            "nodePolicies": {"draft-choice": {"canConvert": True, "bindingState": "temporary"}},
            "validators": [{"name": "required"}, {"name": "date_order"}],
            "functions": [{"name": "DATE_DIFF"}],
            "dataSources": [{"id": "employee-directory"}],
        },
        "supportedActionVersions": ["form_change_actions.v1"],
    }
    value.update(overrides)
    return SimpleNamespace(context=value)


def compile_items(items, context=None):
    return proposal.compile_form_proposal({"plan_items": items}, context or host_context())["output"]["form_proposal"]


class FormProposalCompilerTests(unittest.TestCase):
    def test_bound_evidence_question_names_uploaded_attachment_and_full_scope(self):
        question = component_workflow._bound_evidence_question(
            "读取用于生成字段的内容",
            [{"filename": "学生信息表.xlsx"}],
        )
        self.assertIn("学生信息表.xlsx", question)
        self.assertIn("完整选定字段范围", question)

    def test_bound_evidence_question_preserves_specific_question(self):
        question = component_workflow._bound_evidence_question(
            "读取学生信息表.xlsx中已确认的Sheet1字段定义",
            [{"name": "学生信息表.xlsx"}],
        )
        self.assertTrue(question.startswith("读取学生信息表.xlsx中已确认的Sheet1字段定义"))
        self.assertIn("完整选定字段范围", question)

    def test_ready_actions_use_selection_and_preserve_revision(self):
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "更新事由并插入备注。", "result_kind": "form_actions"}},
            {"capability": "form.update_component", "slots": {"payload": {"useSelection": True, "changes": {"required": True}}}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "leave-note", "componentName": "Input", "props": {"label": "备注"},
                "target": {"kind": "relative", "anchorNodeId": "reason", "position": "after"},
            }}},
        ])
        self.assertEqual(result["protocol"], "form-agent.v1")
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["target"]["baseRevision"], "rev-10")
        self.assertEqual(result["actionVersion"], "form_change_actions.v1")
        assert_action_draft(self, result)
        self.assertEqual(len(result["actions"]), 2)
        self.assertTrue(result["proposalId"].startswith("proposal-"))

    def test_incremental_add_preserves_snake_case_client_ref(self):
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "添加学号", "result_kind": "form_actions"}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "student_no", "componentName": "Input", "props": {"label": "学号"},
                "target": {"kind": "relative", "anchorNodeId": "reason", "position": "after"},
            }}},
        ])
        self.assertEqual(result["status"], "ready")
        assert_action_draft(self, result)
        self.assertEqual(result["actions"][0]["payload"]["clientRef"], "student_no")
        fields = apply_field_actions(host_context().context["currentSchema"]["fields"], result["actions"])
        self.assertEqual(fields[1]["clientRef"], "student_no")
        self.assertEqual(fields[:1] + fields[2:], host_context().context["currentSchema"]["fields"])

    def test_action_declarations_are_isolated_between_runs(self):
        first = proposal.proposal_capabilities()
        action = next(item for item in first if item["capability"] == "form.add_component")
        action["slots_schema"]["properties"]["payload"]["type"] = "string"
        second = next(item for item in proposal.proposal_capabilities() if item["capability"] == "form.add_component")
        self.assertEqual(second["slots_schema"]["properties"]["payload"], {"type": "object"})
        self.assertEqual(len({item["capability"] for item in first}), len(first))

    def test_component_lifecycle_actions_preserve_order_and_host_snapshot(self):
        context = host_context()
        before = deepcopy(context.context)
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "调整字段", "result_kind": "form_actions"}},
            {"capability": "form.update_component_options", "slots": {"payload": {
                "nodeId": "draft-choice", "options": [{"label": "新项", "value": "new"}],
            }}},
            {"capability": "form.move_component", "slots": {"payload": {
                "nodeId": "draft-choice", "target": {"kind": "root", "index": 0},
            }}},
            {"capability": "form.remove_component", "slots": {"payload": {"nodeId": "reason"}}},
        ], context)
        self.assertEqual(result["status"], "unsupported")
        assert_non_executable(self, result)
        self.assertEqual(context.context, before)

    def test_unregistered_rule_cannot_be_authorized_by_a_created_field_reference(self):
        begin = {"capability": "proposal.begin", "slots": {"summary": "新增并设置校验", "result_kind": "form_actions"}}
        add = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "note", "componentName": "Input", "props": {"label": "备注"}, "target": {"kind": "root"},
        }}}
        rule = {"capability": "form.set_validation", "slots": {"payload": {
            "fieldRef": "note", "validatorName": "required",
        }}}
        for entries in ([begin, add, rule], [begin, rule, add]):
            with self.subTest(rule_first=entries[1] is rule):
                result = compile_items(entries)
                self.assertEqual(result["status"], "unsupported")
                self.assertEqual(result["diagnostics"][0]["code"], "UNSUPPORTED_CAPABILITY")
                assert_non_executable(self, result)

    def test_clarification_has_no_executable_result(self):
        result = compile_items([{"capability": "proposal.needs_clarification", "slots": {
            "summary": "多选转单选会丢失默认值。",
            "question": "转换后保留哪个默认值？",
            "choices": ["事假", "病假", "清除默认值"],
            "code": "LOSSY_CONVERSION_DECISION_REQUIRED",
        }}])
        self.assertEqual(result["status"], "needs_clarification")
        assert_non_executable(self, result)
        self.assertEqual(result["diagnostics"][0]["code"], "LOSSY_CONVERSION_DECISION_REQUIRED")

    def test_unsupported_and_no_change_are_non_executable(self):
        unsupported = compile_items([{"capability": "proposal.unsupported", "slots": {
            "summary": "缺少历史请假重叠校验器。", "code": "HISTORICAL_OVERLAP_VALIDATOR_UNAVAILABLE",
        }}])
        no_change = compile_items([{"capability": "proposal.no_change", "slots": {"summary": "当前配置已满足要求。"}}])
        self.assertEqual(unsupported["status"], "unsupported")
        self.assertEqual(no_change["status"], "no_change")
        assert_non_executable(self, unsupported)
        assert_non_executable(self, no_change)

    def test_single_item_native_capability_root_is_supported(self):
        compiled = proposal.compile_form_proposal(
            {"capability": "proposal.no_change", "slots": {"summary": "无需修改。"}},
            host_context(),
        )["output"]["form_proposal"]
        self.assertEqual(compiled["status"], "no_change")
        assert_non_executable(self, compiled)
        self.assertEqual(compiled["summary"], "无需修改。")

    def test_action_must_be_declared_by_host(self):
        context = host_context(capabilities={"supportedProposalContracts": ["form_change_proposal.v1"], "supportedPresentationKinds": ["shared.form-change-confirm"], "components": {"Input": {}}, "actions": ["form.update_component"]})
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "添加字段", "result_kind": "form_actions"}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "note", "componentName": "Input", "target": {"kind": "root"},
            }}},
        ], context)
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("未声明支持动作", result["summary"])
        assert_non_executable(self, result)

    def test_actions_require_version_and_capability_catalog(self):
        context = host_context(supportedActionVersions=[])
        context.context["capabilities"]["supportedActionVersions"] = []
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "更新字段", "result_kind": "form_actions"}},
            {"capability": "form.update_component", "slots": {"payload": {"fieldId": "reason", "changes": {"required": True}}}},
        ], context)
        self.assertEqual(result["status"], "unsupported")
        self.assertEqual(result["diagnostics"][0]["code"], "ACTION_UNSUPPORTED")
        assert_non_executable(self, result)

    def test_conversion_only_accepts_explicitly_unsaved_field(self):
        ready = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "转换草稿字段", "result_kind": "form_actions"}},
            {"capability": "form.convert_component", "slots": {"payload": {
                "fieldId": "draft-choice", "componentName": "CheckboxGroup",
                "props": {"options": [{"label": "类型一", "value": "类型一"}]},
            }}},
        ])
        self.assertEqual(ready["status"], "needs_clarification")
        self.assertEqual(ready["clarificationKind"], "component_conversion")
        assert_non_executable(self, ready)
        rejected = compile_items([
                {"capability": "proposal.begin", "slots": {"summary": "转换已保存字段", "result_kind": "form_actions"}},
                {"capability": "form.convert_component", "slots": {"payload": {
                    "fieldId": "reason", "componentName": "SelectSingle",
                }}},
            ])
        self.assertEqual(rejected["status"], "unsupported")
        self.assertEqual(rejected["diagnostics"][0]["code"], "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN")

    def test_pending_add_type_revision_keeps_identity_and_recompiles_as_add(self):
        context = host_context()
        components = context.context["capabilities"]["components"]
        components["Input"]["create"] = {"supported": True, "writableProps": ["label", "name", "required", "placeholder"]}
        components["SelectSingle"]["create"] = {
            "supported": True, "writableProps": ["label", "name", "required", "options"],
        }
        context.context["supportedActionVersions"] = {
            "form.add_component": ["form_change_actions.v1"],
        }
        draft = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "新增备注", "result_kind": "form_actions"}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "draft-note", "componentName": "Input",
                "props": {"label": "备注", "name": "note"},
                "target": {"kind": "root", "index": 0},
            }}},
        ], context)
        draft["snapshotFingerprint"] = proposal_revision.snapshot_fingerprint(context.context)
        context.context["proposalDraft"] = draft

        result = proposal_revision.compile_revision(
            {"protocol": "form-agent.v1", "summary": "调整待确认字段类型",
             "target": {"schemaId": "leave-form", "baseRevision": "rev-10"}},
            {"draft_revision": {
                "proposal_id": draft["proposalId"],
                "updates": [{"action_id": draft["actions"][0]["actionId"], "payload": {
                    "componentName": "SelectSingle",
                    "props": {"options": [{"label": "普通", "value": "1"}]},
                }}],
                "remove_action_ids": [],
            }},
            [],
            context.context,
        )

        self.assertEqual(result["status"], "completed", result)
        proposal_result = result["output"]["form_proposal"]
        self.assertEqual(proposal_result["status"], "ready")
        self.assertEqual(len(proposal_result["actions"]), 1)
        action = proposal_result["actions"][0]
        self.assertEqual(action["action"], "form.add_component")
        self.assertEqual(action["actionId"], draft["actions"][0]["actionId"])
        self.assertEqual(action["payload"]["clientRef"], "draft-note")
        self.assertEqual(action["payload"]["componentName"], "SelectSingle")
        self.assertEqual(action["payload"]["props"]["label"], "备注")
        self.assertEqual(action["payload"]["props"]["options"], [{"label": "普通", "value": "1"}])

        with self.assertRaises(proposal_revision.CapabilityUnavailable) as denied:
            proposal_revision.compile_revision(
                {"protocol": "form-agent.v1", "summary": "改为未登记组件",
                 "target": {"schemaId": "leave-form", "baseRevision": "rev-10"}},
                {"draft_revision": {
                    "proposal_id": draft["proposalId"],
                    "updates": [{"action_id": draft["actions"][0]["actionId"], "payload": {
                        "componentName": "UnregisteredComponent",
                    }}],
                    "remove_action_ids": [],
                }},
                [],
                context.context,
            )
        self.assertEqual(denied.exception.code, "UNSUPPORTED_COMPONENT")

    def test_pending_add_type_revision_cannot_change_identity(self):
        original = {
            "clientRef": "draft-note", "componentName": "Input",
            "props": {"label": "备注"}, "target": {"kind": "root"},
        }
        with self.assertRaisesRegex(ValueError, "身份"):
            proposal_revision._merge_add_component_payload(original, {"clientRef": "other"})

    def test_revision_planner_rewrites_pending_type_create_to_draft_update(self):
        data = {
            "items": [{
                "operation": "create", "label": "整改状态", "component_name": "SelectSingle",
                "draft_action_id": "add-status", "draft_source_component_name": "Radio.Group",
            }],
        }
        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {"draft_revision": {
                "proposal_id": "proposal-1", "updates": [], "remove_action_ids": [],
            }}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "status-ref", "componentName": "SelectSingle",
                "props": {"label": "整改状态", "name": "status", "options": [
                    {"label": "未开始", "value": "1"},
                ]},
                "target": {"kind": "root"},
            }}},
        ]}

        component_workflow._validate_revision_additions(ir, data)

        self.assertEqual(len(ir["plan_items"]), 1)
        revision = ir["plan_items"][0]["slots"]["draft_revision"]
        self.assertEqual(revision["updates"], [{
            "action_id": "add-status",
            "payload": {
                "componentName": "SelectSingle",
                "props": {"label": "整改状态", "options": [{"label": "未开始", "value": "1"}]},
            },
        }])

    def test_unregistered_extensions_reject_references_and_resource_claims_without_actions(self):
        for action, payload in (
            ("form.set_formula", {"fieldId": "reason", "formula": {"function": "DATE_DIFF", "fieldRef": "missing-end"}}),
            ("form.set_formula", {"fieldId": "reason", "formula": {"function": "DATE_DIFF", "fieldRef": "reason"}}),
            ("form.set_validation", {"fieldId": "reason", "validator": {"name": "unknown-validator"}}),
            ("form.set_formula", {"fieldId": "reason", "formula": {"function": "UNKNOWN"}}),
            ("form.upsert_linkage", {"fieldId": "reason", "dataSourceId": "missing-source"}),
        ):
            with self.subTest(action=action, payload=payload):
                context = host_context()
                before = deepcopy(context.context)
                result = compile_items([
                    {"capability": "proposal.begin", "slots": {"summary": "配置规则", "result_kind": "form_actions"}},
                    {"capability": action, "slots": {"payload": payload}},
                ], context)
                self.assertEqual(result["status"], "unsupported")
                self.assertEqual(result["diagnostics"][0]["code"], "UNSUPPORTED_CAPABILITY")
                assert_non_executable(self, result)
                self.assertEqual(context.context, before)

    def test_mapping_catalogs_are_supported(self):
        context = host_context(capabilities={
            "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-change-confirm"],
            "components": {"Input": {"category": "field", "writableProps": ["label", "name"]}},
            "actions": {"form.add_component": {"version": "form_change_actions.v1"}},
        })
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "添加字段", "result_kind": "form_actions"}},
            {"capability": "form.add_component", "slots": {"payload": {
                "clientRef": "note", "componentName": "Input", "target": {"kind": "root"},
            }}},
        ], context)
        self.assertEqual(result["status"], "ready")

    def test_model_cannot_return_full_schema(self):
        with self.assertRaisesRegex(ValueError, "form_fields 或 form_actions"):
            compile_items([{"capability": "proposal.begin", "slots": {
                "summary": "创建表单", "result_kind": "form_schema",
                "schema": {"fields": [{"id": "name", "componentName": "Input"}]},
            }}])

    def test_revision_conflict_requires_refreshed_context(self):
        context = host_context(executionResult={"status": "conflict"})
        with self.assertRaisesRegex(ValueError, "revision conflict"):
            compile_items([
                {"capability": "proposal.begin", "slots": {"summary": "重发动作", "result_kind": "form_actions"}},
                {"capability": "form.update_component", "slots": {"payload": {"fieldId": "reason", "changes": {"required": True}}}},
            ], context)

    def test_existing_field_name_cannot_be_modified(self):
        with self.assertRaisesRegex(ValueError, "props.name 不可修改"):
            compile_items([
                {"capability": "proposal.begin", "slots": {"summary": "改字段名", "result_kind": "form_actions"}},
                {"capability": "form.update_component", "slots": {"payload": {
                    "fieldId": "reason", "changes": {"name": "other_reason"},
                }}},
            ])

    def test_incremental_changes_respect_writable_props(self):
        context = host_context(capabilities={
            "supportedProposalContracts": ["form_change_proposal.v1"],
            "supportedPresentationKinds": ["shared.form-create-confirm", "shared.form-change-confirm"],
            "supportedActionVersions": ["1.0", "form_change_actions.v1"],
            "components": {"Input": {"writableProps": ["label"]}},
            "actions": ["form.update_component"],
        })
        result = compile_items([
            {"capability": "proposal.begin", "slots": {"summary": "设为必填", "result_kind": "form_actions"}},
            {"capability": "form.update_component", "slots": {"payload": {
                "fieldId": "reason", "changes": {"required": True},
            }}},
        ], context)
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("不可写属性", result["summary"])
        assert_non_executable(self, result)

    def test_container_and_grid_targets_are_out_of_scope(self):
        for target in (
            {"kind": "container", "containerId": "section", "slotId": "tab-1", "index": 0},
            {"kind": "grid", "region": {"row": 1, "column": 1}},
        ):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "单层 Flow"):
                compile_items([
                    {"capability": "proposal.begin", "slots": {"summary": "插入字段", "result_kind": "form_actions"}},
                    {"capability": "form.add_component", "slots": {"payload": {
                        "clientRef": "new-field", "componentName": "Input", "target": target,
                    }}},
                ])


if __name__ == "__main__":
    unittest.main()
