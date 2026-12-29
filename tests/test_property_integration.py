"""Exercise property output through the production compiler and event handler."""

from copy import deepcopy
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module

from test_form_field_list import assert_action_draft
import test_output_preview


class PropertyIntegrationTests(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        test_output_preview.OutputPreviewTests.setUpClass.__func__(cls)


    def context(self):
        return {
            "requestId": "request-properties",
            "schemaVersion": "1.1.0",
            "target": {"schemaId": "form-1", "revision": "rev-1"},
            "selection": {"nodeId": "field-1"},
            "canvas": {"layoutMode": "flow", "deviceMode": "pc"},
            "currentSchema": {"schemaVersion": "1.1.0", "fields": [{
                "id": "field-1", "componentName": "Input", "props": {
                    "label": "说明", "name": "note", "placeholder": "",
                    "access": {"visible": True, "editable": True, "required": False,
                               "forbidManualInput": False},
                },
            }]},
            "resolvedProperties": {"field-1": {}},
            "history": {},
            "capabilities": {
                "supportedProposalContracts": ["form_change_proposal.v1"],
                "supportedPresentationKinds": ["shared.form-create-confirm", "shared.form-change-confirm"],
                "supportedActionVersions": ["1.0", "form_change_actions.v1"],
                "catalogVersion": "component-properties.v1",
                "actions": ["form.apply_property_change"],
                "components": {"Input": {"properties": {
                    "placeholder": {"title": "占位提示", "valueSchema": {"type": "string"},
                                    "operations": ["set", "query"]},
                }}},
                "nodePolicies": {"field-1": {"canRead": True, "canModify": True,
                                            "allowedProperties": ["placeholder"]}},
            },
            "supportedActionVersions": {"form.apply_property_change": ["form_property_actions.v1"]},
        }

    def ir(self, kind="property_changes", capability="form.property.change"):
        slots = {"use_selection": True, "property": "placeholder"}
        if kind == "property_changes":
            slots.update(operation="set", value="请输入说明")
        return {"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": kind, "summary": "调整提示"}},
            {"capability": capability, "slots": slots},
        ]}


    def test_normalization_preserves_new_host_fields_and_copies_them(self):
        snapshot = self.context()
        snapshot["resolvedProperties"] = {"field-1": {"placeholder": {"value": "", "source": "local"}}}
        snapshot["history"] = {"canUndo": False}
        snapshot["rules"] = {"field-1": [{"id": "rule-1", "type": "length", "value": {"max": 10}}]}
        snapshot["linkages"] = {"field-1": []}
        normalized = self.compiler.normalize_host_context(snapshot)
        self.assertEqual(normalized["rules"], snapshot["rules"])
        self.assertEqual(normalized["linkages"], snapshot["linkages"])
        self.assertEqual(normalized["history"], snapshot["history"])
        self.assertEqual(normalized["resolvedProperties"], snapshot["resolvedProperties"])
        normalized["history"]["canUndo"] = True
        self.assertFalse(snapshot["history"]["canUndo"])


class RelatedFieldIntegrationTests(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = load_compiler_module("component_workflow")
        cls.related = load_compiler_module("related_fields")
        cls.proposal = load_compiler_module("proposal")
        cls.profile = load_compiler_module("components.definitions._shared.capability_profiles")
        cls.Rejected = load_compiler_module("components.validation").Rejected

    def host(self, component="Input"):
        return {
            "requestId": "related-round", "snapshotScope": "full",
            "target": {"schemaId": "related-form", "revision": "r1"},
            "canvas": {"deviceMode": "pc", "layoutMode": "flow"},
            "currentSchema": {"fields": [
                {"id": "note", "componentName": component, "props": {
                    "label": "申请人姓名", "name": "note", "sourceFieldId": "stored-note",
                }},
                {"id": "applicant", "componentName": "PersonSelect", "props": {"label": "申请人", "name": "applicant"}},
                {"id": "approver", "componentName": "PersonSelect", "props": {"label": "审批人", "name": "approver"}},
            ]},
            "nodePolicies": {"note": {"canRead": True, "canModify": True, "allowedProperties": ["relatedField"]}},
            "capabilities": {"contextVersion": "form_context.v2", "profileRef": self.profile.PROFILE_REF},
            "service_config": {"base_url": "https://business.example.test"},
            "request_token": "test-private-business-token",
        }

    async def planned(self, operation="set", host=None):
        host = host or self.host()
        calls = []

        async def generate(**kwargs):
            calls.append({key: value for key, value in kwargs.items() if key != "compiler"})
            self.assertEqual(kwargs["allowed_capabilities"][0]["capability"], "form.work.plan")
            return kwargs["compiler"]({"capability": "form.work.plan", "slots": {
                "summary": "设置申请人姓名的关联字段", "request_intent": "field_change", "mode": "append",
                "clarification_required": False, "items": [{
                    "operation": "property_changes", "label": "申请人姓名", "component_name": None,
                    "node_id": "note", "requirements": "解除关联" if operation == "clear" else "设置关联字段",
                    "properties": ["选择关联表单字段"], "confirmed": [], "related_field_operation": operation,
                }],
            }}, None)

        step = SimpleNamespace(inputs="解除关联" if operation == "clear" else "设置申请人姓名的关联字段",
            context=host, native_capability=SimpleNamespace(generate=generate), run_id="related-run")
        result = await self.workflow._plan(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        step.inputs = result["output"]
        return step, calls

    async def assemble(self, step):
        result = await self.workflow._assemble(step)
        self.assertEqual(result["status"], "completed", result)
        return json.loads("".join(result["output"]["proposalChunks"]))

    def compile_binding(self, host, operation, value=None, fields=None):
        trusted = self.proposal._TaskHost(self.proposal.normalize_host_context(host))
        trusted.related_metadata = {"note": {key: deepcopy(value[key]) for key in (
            "sourceNodeId", "relatedType", "componentName", "relatedFormId") if key in value} | {
                "fields": fields if fields is not None else [{"id": value["relatedFieldId"], "label": value.get("label", "姓名")}]}} if value else {}
        slots = {"node_id": "note", "property": "relatedField", "operation": operation}
        if value is not None:
            slots["value"] = value
        return self.proposal.compile_form_proposal({"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "summary": "调整关联"}},
            {"capability": "form.property.change", "slots": slots},
        ]}, trusted)["output"]["form_proposal"]

    async def test_all_registered_related_targets_use_their_own_directory_and_contract(self):
        expected = {"Input", "Input.TextArea", "NumberPicker", "DatePicker", "TimePicker", "RangePicker",
            "SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup", "CascaderSelect", "AreaCascader",
            "Upload", "ImageUpload", "Rating", "Switch", "CustomProgress", "PersonSelect", "DepartmentSelect",
            "AssociateForm", "AssociateDocument", "AssociateProcess"}
        components = load_compiler_module("components")
        self.assertEqual({name for name in components.PROPERTY_COMPONENTS if self.related.supports_component(name)}, expected)
        for component in sorted(expected):
            with self.subTest(component=component):
                step, model_calls = await self.planned(host=self.host(component))
                answers = []

                async def question(**kwargs):
                    answers.append(kwargs["key"])
                    return {"kind": "selected", "selected_option_id": kwargs["options"][0]["id"]}

                post = AsyncMock(return_value=SimpleNamespace(status_code=200,
                    json=lambda: {"data": [{"fieldKey": "source_value", "label": "来源字段"}]}))
                step.http, step.clarification = SimpleNamespace(post=post), SimpleNamespace(request=question)
                for _ in range(12):
                    result = await self.workflow._advance_work(step, "表单业务域")
                    self.assertEqual(result["status"], "completed", result)
                    step.inputs = result["output"]
                    if all(item["status"] == "complete" for item in step.inputs["items"]):
                        break
                proposal = await self.assemble(step)
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(proposal["actions"]), 1)
                payload = proposal["actions"][0]["payload"]
                self.assertEqual(payload["componentName"], component)
                self.assertEqual(payload["value"]["componentName"], component)
                self.assertEqual(len(answers), 2)
                self.assertEqual(len(model_calls), 1)
                self.assertEqual(post.await_args.kwargs["json"], {"type": component, "relatedType": "person"})
                self.assertEqual(post.await_count, 1)
                bound = deepcopy(step.context)
                bound["currentSchema"]["fields"][0]["props"]["relatedField"] = payload["value"]
                self.assertEqual(self.compile_binding(bound, "clear")["status"], "ready")
                rebound = {**payload["value"], "sourceNodeId": "approver"}
                changed = self.compile_binding(bound, "set", rebound)
                self.assertEqual(changed["status"], "ready", changed)
                self.assertEqual(changed["actions"][0]["preconditions"]["before"], {
                    "exists": True, "value": payload["value"]})
                wrong = {**payload["value"], "componentName": "Input" if component != "Input" else "NumberPicker"}
                self.assertEqual(self.compile_binding(bound, "set", wrong)["status"], "unsupported")
                bound["nodePolicies"]["note"]["lockedProperties"] = ["relatedField"]
                self.assertEqual(self.compile_binding(bound, "clear")["status"], "unsupported")

    def test_binding_mapping_uses_target_type_and_trusted_associated_form_identity(self):
        host = self.host("AssociateForm")
        host["currentSchema"]["fields"][0]["props"]["associateForm"] = {"formId": " target-form "}
        value = {"sourceNodeId": "applicant", "relatedType": "person", "componentName": "AssociateForm",
                 "relatedFieldId": "source_value", "label": "来源字段"}
        fields = self.related.normalize_fields({"data": [{"fieldKey": "source_value", "label": "来源字段",
            "fieldType": "AssociateForm", "dataFormId": " fallback-form "}]})
        trusted = self.proposal._TaskHost(self.proposal.normalize_host_context(host))
        trusted.related_metadata = {"note": {**self.related._source_identity(value), "fields": fields}}
        for target_id, expected in ((" target-form ", "target-form"), ("", " fallback-form "), (0, "0")):
            trusted["currentSchema"]["fields"][0]["props"]["associateForm"]["formId"] = target_id
            candidate = deepcopy(trusted["currentSchema"])
            node = candidate["fields"][0]
            node["props"]["relatedField"] = value
            self.related.simulate_binding(node, {"exists": True, "value": value}, trusted, candidate)
            entry = candidate["props"]["relatedFields"]["applicant"][0]
            self.assertEqual(entry["componentType"], "AssociateForm")
            self.assertEqual(entry["bindFormId"], expected)
        self.assertEqual(self.compile_binding(host, "set", value, fields)["status"], "ready")
        node = host["currentSchema"]["fields"][0]
        node["props"].update(associateForm={"formId": "nested-form", "id": "nested-id"},
                             associateProcess={"formId": "process-form"}, formId="root-form")
        self.assertEqual(self.related._bind_form_id(node, fields[0]), "root-form")
        del node["props"]["formId"]
        self.assertEqual(self.related._bind_form_id(node, fields[0]), "process-form")
        node["props"]["associateProcess"] = {"formId": ""}
        self.assertEqual(self.related._bind_form_id(node, fields[0]), " fallback-form ")
        for invalid in (False, {}, [], 1.5, 9007199254740992, float("inf")):
            with self.subTest(invalid=invalid):
                node["props"]["formId"] = invalid
                self.assertEqual(self.compile_binding(host, "set", value, fields)["status"], "unsupported")
        for component in ("Input", "NumberPicker", "AssociateProcess", "AssociateDocument"):
            node["componentName"] = component
            self.assertEqual(self.related._bind_form_id(node, fields[0]), " fallback-form ")
            self.assertIsNone(self.related._bind_form_id(node, {"id": "x", "label": "无目标表单"}))
        for component in ("RichText", "Calculate", "CorrespondenceUnit", "CustomDatasourceCascader"):
            self.assertFalse(self.related.supports_component(component))
            self.assertEqual(self.compile_binding(self.host(component), "clear")["status"], "unsupported")

    async def test_two_native_choices_resume_without_repeating_model_or_catalog_read(self):
        class Waiting(Exception):
            pass

        step, model_calls = await self.planned()
        original = deepcopy(step.context["currentSchema"])
        snapshots, requests = {}, []

        async def save(**kwargs):
            reference = str(len(snapshots) + 1)
            snapshots[reference] = deepcopy(kwargs["output"])
            return {"ref_id": reference, "step_key": kwargs["step_key"], "schema_version": "v1"}

        async def load(**kwargs):
            return deepcopy(snapshots[kwargs["checkpoint"]["ref_id"]])

        async def question(**kwargs):
            requests.append(deepcopy(kwargs))
            answer = getattr(step, "resume_metadata", {}).get("clarification_answer")
            if not answer:
                raise Waiting()
            self.assertEqual(kwargs["key"], step.resume_metadata["clarification_key"])
            step.resume_metadata = {}
            return answer

        step.checkpoint_store = SimpleNamespace(save=save, load=load)
        step.clarification = SimpleNamespace(request=question)
        post = AsyncMock(return_value=SimpleNamespace(status_code=200, json=lambda: {
            "code": 200, "data": [{"fieldKey": "person_name", "label": "姓名"}, {"fieldKey": "email", "label": "邮箱"}],
        }))
        step.http = SimpleNamespace(post=post)
        with self.assertRaises(Waiting):
            await self.workflow._serial_tasks(step, "表单业务域")
        self.assertEqual([option["label"] for option in requests[-1]["options"]], ["申请人", "审批人"])
        post.assert_not_awaited()
        step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
            "kind": "selected", "selected_option_id": requests[-1]["options"][1]["id"],
        }}
        with self.assertRaises(Waiting):
            await self.workflow._serial_tasks(step, "表单业务域")
        self.assertEqual([option["label"] for option in requests[-1]["options"]], ["姓名", "邮箱"])
        self.assertIn("审批人", requests[-1]["question"])
        step.resume_metadata = {"clarification_key": requests[-1]["key"], "clarification_answer": {
            "kind": "selected", "selected_option_id": requests[-1]["options"][0]["id"],
        }}
        result = await self.workflow._serial_tasks(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        step.inputs = result["output"]
        proposal = await self.assemble(step)
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        action = proposal["actions"][0]
        self.assertEqual(action["action"], "form.apply_property_change")
        self.assertEqual(action["payload"]["value"], {
            "sourceNodeId": "approver", "relatedType": "person", "componentName": "Input",
            "relatedFieldId": "person_name", "label": "姓名",
        })
        self.assertEqual(action["preconditions"]["before"], {"exists": False})
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual(step.context["currentSchema"], original)
        self.assertEqual(len(model_calls), 1)
        post.assert_awaited_once_with(
            "https://business.example.test" + self.related.RELATED_FIELD_PATH,
            json={"type": "Input", "relatedType": "person"},
            headers={"Authorization": "test-private-business-token"}, timeout_ms=15000, follow_redirects=False,
        )
        for serialized in (json.dumps(model_calls), json.dumps(snapshots), json.dumps(proposal)):
            self.assertNotIn("test-private-business-token", serialized)
            self.assertNotIn("https://business.example.test", serialized)
        self.assertTrue(all(request["allow_free_text"] is False for request in requests))
        resumed = SimpleNamespace(context=deepcopy(step.context), inputs={
            "resume_component_workflow": deepcopy(step.inputs)}, native_capability=SimpleNamespace(generate=AsyncMock()))
        resumed.context["requestId"] = "new-related-run"
        result = await self.workflow._plan(resumed, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        item = result["output"]["items"][0]
        self.assertNotIn("relatedFieldSelection", item)
        self.assertNotIn("relatedFieldComplete", item)
        self.assertEqual(item["propertyPlanAnswers"], {})
        self.assertFalse(self.related.metadata(result["output"]))
        self.assertEqual(item["confirmed"][0]["value"], action["payload"]["value"])
        resumed.native_capability.generate.assert_not_awaited()

    async def test_clear_uses_no_questions_or_http_and_explicit_lock_blocks_before_read(self):
        host = self.host()
        host["currentSchema"]["fields"][0]["props"]["relatedField"] = {
            "sourceNodeId": "applicant", "relatedType": "person", "componentName": "Input", "relatedFieldId": "person_name",
        }
        step, _ = await self.planned("clear", host)
        step.clarification = SimpleNamespace(request=AsyncMock(side_effect=AssertionError("unexpected question")))
        step.http = SimpleNamespace(post=AsyncMock(side_effect=AssertionError("unexpected http")))
        for _ in range(6):
            result = await self.workflow._advance_work(step, "表单业务域")
            self.assertEqual(result["status"], "completed", result)
            step.inputs = result["output"]
            if all(item["status"] == "complete" for item in step.inputs["items"]):
                break
        proposal = await self.assemble(step)
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["operation"], "clear")
        self.assertNotIn("value", proposal["actions"][0]["payload"])
        step.context["nodePolicies"]["note"]["lockedProperties"] = ["relatedField"]
        step, _ = await self.planned(host=step.context)
        step.http = SimpleNamespace(post=AsyncMock())
        result = await self.workflow._advance_work(step, "表单业务域")
        self.assertEqual(result["status"], "completed", result)
        self.assertIn("terminalIR", result["output"])
        step.http.post.assert_not_awaited()

    def test_binding_candidate_preserves_unrelated_mappings_and_rejects_old_ambiguity(self):
        host = self.host()
        value = {"sourceNodeId": "approver", "relatedType": "person", "componentName": "Input",
                 "relatedFieldId": "person_name", "label": "姓名"}
        previous = {**value, "sourceNodeId": "applicant"}
        host["currentSchema"]["fields"][0]["props"]["relatedField"] = previous
        old_entry = {"relatedComponentName": "note", "componentType": "Input",
                     "relatedType": "person", "relatedFieldId": "person_name"}
        unrelated = {"relatedComponentName": "other", "legacy": {"preserve": True}}
        host["currentSchema"]["props"] = {"relatedFields": {
            "applicant": [old_entry, unrelated], "approver": unrelated, "empty": [], "unknown": "keep",
        }}
        original, candidate = deepcopy(host["currentSchema"]), deepcopy(host["currentSchema"])
        node = candidate["fields"][0]
        node["props"]["relatedField"] = value
        self.related.simulate_binding(node, {"exists": True, "value": value}, host, candidate)
        root = candidate["props"]["relatedFields"]
        self.assertEqual(root["applicant"], [unrelated])
        self.assertEqual(root["approver"], [unrelated, {**old_entry, "label": "申请人姓名", "formId": "related-form"}])
        self.assertEqual(root["empty"], [])
        self.assertEqual(root["unknown"], "keep")
        self.assertEqual(host["currentSchema"], original)
        result = self.compile_binding(host, "set", value)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["preconditions"]["before"], {"exists": True, "value": previous})
        self.assertEqual(result["actions"][0]["payload"]["value"], value)
        del previous["sourceNodeId"]
        self.assertEqual(self.compile_binding(host, "clear")["status"], "ready")
        host["currentSchema"]["props"]["relatedFields"].pop("applicant")
        ambiguous = self.compile_binding(host, "clear")
        self.assertEqual(ambiguous["status"], "unsupported", ambiguous)
        self.assertNotIn("actions", ambiguous)
        host["currentSchema"]["fields"][0]["props"].pop("relatedField")
        host["currentSchema"]["props"]["relatedFields"]["applicant"] = [old_entry]
        self.assertEqual(self.compile_binding(host, "clear")["status"], "ready")
        host["currentSchema"]["props"]["relatedFields"]["approver"] = [{**old_entry, "relatedComponentName": " note "}]
        duplicate = self.compile_binding(host, "clear")
        self.assertEqual(duplicate["status"], "unsupported", duplicate)
        self.assertNotIn("actions", duplicate)
        host["currentSchema"]["props"].pop("relatedFields")
        self.assertEqual(self.compile_binding(host, "clear")["status"], "no_change")
        host["currentSchema"]["props"]["relatedFields"] = None
        self.assertEqual(self.compile_binding(host, "clear")["status"], "unsupported")
        host["currentSchema"]["props"].pop("relatedFields")
        host["currentSchema"]["fields"][0]["props"]["relatedField"] = value
        self.assertEqual(self.compile_binding(host, "set", value)["status"], "ready")
        for invalid_root in (None, False, 0, "unknown", ["unknown"], [{"other": True}, None]):
            invalid_host = deepcopy(host)
            invalid_host["currentSchema"]["props"]["relatedFields"] = {"approver": invalid_root}
            self.assertEqual(self.compile_binding(invalid_host, "set", value)["status"], "unsupported", invalid_root)
        complete = deepcopy(host["currentSchema"])
        self.related.simulate_binding(complete["fields"][0], {"exists": True, "value": value}, host, complete)
        for mode in ({"deviceMode": "pc", "layoutMode": "flow"}, {"deviceMode": "pc", "layoutMode": "grid"},
                     {"deviceMode": "mobile", "layoutMode": "flow"}, {"deviceMode": "mobile", "layoutMode": "grid"}):
            mode_host = deepcopy(host)
            mode_host["currentSchema"] = complete
            mode_host["canvas"] = mode
            expected = "no_change" if mode == {"deviceMode": "pc", "layoutMode": "flow"} else "unsupported"
            self.assertEqual(self.compile_binding(mode_host, "set", value)["status"], expected, mode)
        stale = self.compile_binding(host, "set", {**value, "relatedFieldId": "other", "relatedFormId": "unexpected"})
        self.assertEqual(stale["status"], "unsupported", stale)
        host["currentSchema"]["fields"][2]["props"]["relatedField"] = {
            "sourceNodeId": "applicant", "relatedType": "person", "relatedFieldId": "name"}
        host["currentSchema"]["fields"][1]["props"]["relatedField"] = {
            "sourceNodeId": "approver", "relatedType": "person", "relatedFieldId": "name"}
        cycle = self.compile_binding(host, "set", value)
        self.assertEqual(cycle["status"], "unsupported", cycle)
        self.assertNotIn("actions", cycle)

    def test_sources_use_real_form_identity_and_catalog_keeps_tree_order(self):
        schema = self.host()["currentSchema"]
        schema["fields"].append({"id": "source-form", "componentName": "AssociateForm", "props": {
            "name": "source_form", "label": "关联申请", "associateForm": {"formId": " 001 "}, "formId": "wrong",
        }})
        self.assertEqual(self.related.sources(schema, "note")[-1]["relatedFormId"], "001")
        for invalid in (False, {}, [], " ", 9007199254740992, float("inf")):
            with self.subTest(invalid=invalid):
                schema["fields"][-1]["props"]["associateForm"]["formId"] = invalid
                self.assertNotIn("source-form", [source["sourceNodeId"] for source in self.related.sources(schema, "note")])
        schema["fields"][-1]["props"]["associateForm"]["formId"] = 0
        self.assertEqual(self.related.sources(schema, "note")[-1]["relatedFormId"], "0")
        for system in ({"props": {"isSystem": True}}, {"componentCategory": "system"}, {"semanticType": "system"}):
            schema["fields"].append({"id": "system", "componentName": "PersonSelect",
                "props": {"name": "system_person", **system.get("props", {})},
                **{key: value for key, value in system.items() if key != "props"}})
            self.assertNotIn("system", [source["sourceNodeId"] for source in self.related.sources(schema, "note")])
            schema["fields"].pop()
        schema["fields"].append({"id": "sub", "componentName": "CustomSubForm", "props": {}, "children": [
            {"id": "inside", "componentName": "PersonSelect", "props": {"name": "inside", "label": "子表单人员"}},
        ]})
        self.assertNotIn("inside", [source["sourceNodeId"] for source in self.related.sources(schema, "note")])
        for duplicate in ({"id": " note ", "props": {"name": "other"}},
                          {"id": "other", "props": {"name": " note "}}):
            with self.subTest(duplicate=duplicate):
                invalid = deepcopy(schema)
                invalid["fields"][-1]["children"].append({"componentName": "Input", **duplicate})
                with self.assertRaises(self.Rejected):
                    self.related.sources(invalid, "note")
        self.assertEqual(self.related.normalize_fields({"data": [{"title": "基本信息", "children": [
            {"fieldKey": "01", "id": "row-id", "label": {"zh_CN": "姓名"}, "title": "不优先", "disabled": True},
            {"fieldKey": 0, "title": "工号", "selectable": False},
            {"fieldKey": "parent", "fieldTitle": "部门", "children": [{"fieldKey": "code", "name": "编号"}]},
        ]}], "total": 1}), [
            {"id": "01", "label": "基本信息 / 姓名"}, {"id": "0", "label": "基本信息 / 工号"},
            {"id": "parent", "label": "基本信息 / 部门"}, {"id": "code", "label": "基本信息 / 部门 / 编号"},
        ])

    def test_untrusted_catalog_input_and_out_of_scope_operations_cannot_compile(self):
        host = self.host()
        value = {"sourceNodeId": "applicant", "relatedType": "person", "componentName": "Input",
                 "relatedFieldId": "person_name", "label": "姓名"}
        host["relatedFieldMetadata"] = {"note": {"sourceNodeId": "applicant", "relatedType": "person",
            "componentName": "Input", "fields": [{"id": "person_name", "label": "姓名"}]}}
        for operation in ("set", "copy", "reset", "unset"):
            slots = {"node_id": "note", "property": "relatedField", "operation": operation}
            if operation == "set":
                slots["value"] = value
            elif operation == "copy":
                slots["source_node_id"] = "note"
            result = self.proposal.compile_form_proposal({"plan_items": [
                {"capability": "proposal.begin", "slots": {"summary": "关联字段", "result_kind": "property_changes"}},
                {"capability": "form.property.change", "slots": slots},
            ]}, host)["output"]["form_proposal"]
            self.assertEqual(result["status"], "unsupported", result)
            self.assertFalse(result.get("actions"), result)

    def test_directory_rejects_incomplete_ambiguous_or_invalid_candidates(self):
        for payload in (
            {"code": 403, "data": []}, {"code": False, "data": []}, {"code": "OK", "data": []},
            {"data": [], "hasMore": True}, {"data": [], "hasNext": True},
            {"data": [], "complete": False}, {"data": [], "nextCursor": "next"},
            {"data": [], "nextCursor": 0}, {"data": [], "nextCursor": False},
            {"data": [], "nextCursor": []}, {"data": [], "nextCursor": {}},
            {"data": {"list": [], "hasNext": True}},
            {"data": {"data": {"list": [], "total": 1}}},
            {"data": {"data": {"items": []}}}, {"data": {"data": {"data": []}}},
            {"data": [{"fieldKey": "x", "label": "甲"}], "total": 2},
            {"data": [{"fieldKey": "x", "label": "甲"}], "total": 0},
            {"data": [], "total": "0"}, {"data": [], "total": -1},
            {"data": [{"fieldKey": "x", "children": None}]},
            {"data": [{"fieldKey": False, "id": "cannot-fallback"}]},
            {"data": [{"fieldKey": "", "id": "cannot-fallback"}]},
            {"data": [{"fieldKey": 1.5}]}, {"data": [{"fieldKey": 9007199254740992}]},
            {"data": [], "total": float("inf")}, {"data": [], "total": True},
            {"data": [{"label": "没有字段身份"}]},
            {"data": [{"fieldKey": "x", "label": "甲"}, {"fieldKey": "x", "label": "乙"}]},
        ):
            with self.subTest(payload=payload), self.assertRaises(self.Rejected):
                self.related.normalize_fields(payload)
        for value in ("", " ", False, {}, [], 1.5, 9007199254740992, float("inf"), "x" * 201):
            with self.subTest(dataFormId=value), self.assertRaises(self.Rejected):
                self.related.normalize_fields({"data": [{"fieldKey": "x", "dataFormId": value}]})
        for field_type in (False, True, {}, [], "", None):
            field = self.related.normalize_fields({"data": [{"fieldKey": "x", "fieldType": field_type,
                "type": "AssociateForm", "dataFormId": None}]})[0]
            self.assertEqual(field, {"id": "x", "label": "x", **({"fieldType": "AssociateForm"}
                if field_type is None else {})})
        self.assertEqual(self.related.normalize_fields({"data": [{"fieldKey": "x", "type": "AssociateForm",
            "dataFormId": " 001 "}, {"fieldKey": "n", "fieldType": 3, "dataFormId": 0}]}), [
                {"id": "x", "label": "x", "fieldType": "AssociateForm", "dataFormId": " 001 "},
                {"id": "n", "label": "n", "fieldType": "3", "dataFormId": "0"}])
        expected = [{"id": "1", "label": "真实字段"}, {"id": "02", "label": "另一个字段"}]
        fields = [{"id": 1.0, "label": "真实字段"}, {"id": "02", "label": "另一个字段"}]
        for payload in (fields, {"data": fields, "list": []}, {"data": None, "list": fields},
                        {"list": fields, "records": []}, {"records": fields}, {"items": fields},
                        {"data": {"list": fields, "items": [], "data": []}},
                        {"data": {"records": fields}}, {"data": {"items": fields}},
                        {"data": {"data": fields}}, {"data": {"data": {"list": fields}}},
                        {"data": {"data": {"records": fields}}}):
            with self.subTest(payload=payload):
                self.assertEqual(self.related.normalize_fields(payload), expected)
        for cursor in (None, ""):
            self.assertEqual(self.related.normalize_fields({"data": fields, "total": 2, "nextCursor": cursor}), expected)
