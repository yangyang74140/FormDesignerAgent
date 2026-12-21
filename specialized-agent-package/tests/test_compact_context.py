"""Exercise the production compact wire contract and real demand-loading pipeline."""
import asyncio
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from compiler_package import load_compiler_module

CONTRACT = load_compiler_module("context_contract")
PROPOSAL = load_compiler_module("proposal")
MODEL = load_compiler_module("model_context")
REQUIREMENTS = load_compiler_module("requirements")


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


PROFILE = load_compiler_module("capability_profile")
BASELINE = load_compiler_module("components.definitions._shared.capability_profiles")


def compact_host():
    return {
        "snapshotScope": "full",
        "requestId": "compact-request", "target": {"schemaId": "form", "revision": "r1"},
        "canvas": {"deviceMode": "pc", "layoutMode": "flow", "isBlank": False},
        "selection": {"nodeId": "n1"},
        "currentSchema": {"fields": [{"id": "n1", "componentName": "Input", "props": {"label": "姓名", "name": "name", "placeholder": "输入姓名"}}]},
        "nodePolicies": {"n1": {"canRead": True, "canModify": True, "allowedProperties": list(CONTRACT.COMPONENT_DEFINITIONS["Input"])}},
        "capabilities": {"contextVersion": CONTRACT.CONTEXT_VERSION, "profileRef": BASELINE.PROFILE_REF},
    }


def restrict(host, capabilities):
    host["capabilities"]["restrictions"] = {"capabilities": capabilities}


def property_ir(prop="label", value="学生姓名"):
    return {"plan_items": [
        {"capability": "proposal.begin", "slots": {"result_kind": "property_changes", "summary": "修改标题"}},
        {"capability": "form.property.change", "slots": {"node_id": "n1", "property": prop, "operation": "set", "value": value}},
    ]}


class CompactContextTests(unittest.TestCase):
    def test_automatic_choice_type_does_not_bypass_scope_or_creation_authorization(self):
        options = [{"label": f"费用{i}", "value": str(i)} for i in range(1, 5)]
        ir = {"plan_items": [
            {"capability": "proposal.begin", "slots": {"result_kind": "form_fields", "mode": "append"}},
            {"capability": "form.field.define", "slots": {
                "client_ref": "expense", "name": "expense", "label": "费用类型", "options": options}},
        ]}
        host = compact_host()
        scope = {"components": ["Radio.Group"], "properties": [], "node_ids": []}
        with self.assertRaisesRegex(ValueError, "未加载的组件"):
            REQUIREMENTS.validate_ir_scope(ir, scope, PROPOSAL.normalize_host_context(host))
        restrict(host, {"components": {"SelectSingle": {"create": None}}})
        proposal = PROPOSAL.compile_form_proposal(ir, host)["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", proposal)
        self.assertNotIn("actions", proposal)

    def test_rule_fingerprints_match_packaged_execution_definitions(self):
        canonical = lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
        for ref, definition in CONTRACT.DEFINITIONS.items():
            self.assertEqual(ref, "sha256:" + hashlib.sha256(canonical(definition)).hexdigest())
        self.assertEqual(CONTRACT.RULESET_REF, "sha256:" + hashlib.sha256(canonical(CONTRACT.COMPONENT_DEFINITIONS)).hexdigest())

    def test_full_authorization_is_small_and_static_definitions_are_local(self):
        host = compact_host()
        self.assertLess(size(host), 65536)
        self.assertNotIn("valueSchema", json.dumps(host))
        before = deepcopy(host)
        proposal = PROPOSAL.compile_form_proposal(property_ir(), host)["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["value"], "学生姓名")
        self.assertEqual(host, before)

    def test_old_full_catalog_and_unknown_fingerprint_fail_closed(self):
        for mutate, code in (
            (lambda caps: caps.pop("contextVersion"), "CONTEXT_CONTRACT_UNSUPPORTED"),
            (lambda caps: caps.update(propertyCatalog={}), "CONTEXT_CONTRACT_UNSUPPORTED"),
            (lambda caps: caps.update(profileRef="sha256:unknown"), "CAPABILITY_PROFILE_MISMATCH"),
            (lambda caps: caps.update(components={}), "CONTEXT_CONTRACT_UNSUPPORTED"),
        ):
            host = compact_host()
            mutate(host["capabilities"])
            proposal = PROPOSAL.compile_form_proposal(property_ir(), host)["output"]["form_proposal"]
            self.assertEqual(proposal["status"], "unsupported", proposal)
            self.assertEqual(proposal["diagnostics"][0]["code"], code, proposal)
            self.assertNotIn("actions", proposal)

    def test_host_authorization_cannot_be_invented_from_local_rules(self):
        for mutation in (
            lambda host: restrict(host, {"components": {"Input": {"properties": {"label": None}}}}),
            lambda host: restrict(host, {"propertyRules": {"handlers": []}}),
            lambda host: restrict(host, {"components": {"Input": {"properties": {"label": {"operations": ["copy"]}}}}}),
            lambda host: host["nodePolicies"]["n1"].update(canModify=False),
        ):
            host = compact_host()
            mutation(host)
            proposal = PROPOSAL.compile_form_proposal(property_ir(), host)["output"]["form_proposal"]
            self.assertNotEqual(proposal["status"], "ready", proposal)
            self.assertNotIn("actions", proposal)

    def test_creation_and_raw_grants_are_independent_without_legacy_fallback(self):
        host = compact_host()
        field = {"capability": "form.field.define", "slots": {
            "client_ref": "student_name", "component_name": "Input", "label": "姓名", "name": "student_name"}}
        ir = {"plan_items": [{"capability": "proposal.begin", "slots": {
            "summary": "新增姓名", "result_kind": "form_fields", "mode": "append"}}, field]}
        restrict(host, {"components": {"Input": {"create": None}}})
        proposal = PROPOSAL.compile_form_proposal(ir, host)["output"]["form_proposal"]
        self.assertNotEqual(proposal["status"], "ready", proposal)
        self.assertNotIn("actions", proposal)
        restrict(host, {"components": {"Input": {"editableProps": ["label"], "writableProps": None}}})
        ir["plan_items"][1] = {"capability": "form.update_component", "slots": {"payload": {"nodeId": "n1", "changes": {"label": "学生姓名"}}}}
        ir["plan_items"][0]["slots"]["result_kind"] = "form_actions"
        proposal = PROPOSAL.compile_form_proposal(ir, host)["output"]["form_proposal"]
        self.assertNotEqual(proposal["status"], "ready", proposal)
        self.assertNotIn("actions", proposal)

    def test_property_scope_cannot_widen_collection_scope(self):
        host = compact_host()
        for global_scope in (["mobile"], []):
            restrict(host, {"propertyRules": {"devices": global_scope}})
            proposal = PROPOSAL.compile_form_proposal(property_ir(), host)["output"]["form_proposal"]
            self.assertNotEqual(proposal["status"], "ready", proposal)
            self.assertNotIn("actions", proposal)

    def test_invalid_dynamic_grant_types_and_noncanonical_host_keys_fail_closed(self):
        for mutate in (
            lambda host: restrict(host, {"components": {"Input": {"properties": {"label": {"writable": "false"}}}}}),
            lambda host: restrict(host, {"propertyRules": {"devices": "pc"}}),
            lambda host: restrict(host, {"components": {"Input": {"properties": {"字段标题": {"operations": ["set"]}}}}}),
        ):
            host = compact_host()
            mutate(host)
            proposal = PROPOSAL.compile_form_proposal(property_ir(), host)["output"]["form_proposal"]
            self.assertNotEqual(proposal["status"], "ready", proposal)
            self.assertNotIn("actions", proposal)

    def test_scope_guard_covers_copy_source_custom_title_and_raw_actions(self):
        host = compact_host()
        host["currentSchema"]["fields"][0]["props"].update(enableCustomTitle=True, customTitle="人员姓名")
        host["currentSchema"]["fields"].append({"id": "n2", "componentName": "Input", "props": {"label": "来源"}})
        scope = REQUIREMENTS.resolve_scope({"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}, host)
        ir = property_ir()
        ir["plan_items"][1]["slots"] = {"node_label": "人员姓名", "property": "label", "operation": "set", "value": "姓名"}
        REQUIREMENTS.validate_ir_scope(ir, scope, host)
        for slots in (
            {"node_id": "n2", "property": "label", "operation": "set", "value": "姓名"},
            {"node_id": "n1", "property": "label", "operation": "copy", "source_node_id": "n2"},
        ):
            ir["plan_items"][1]["slots"] = slots
            with self.assertRaises(ValueError):
                REQUIREMENTS.validate_ir_scope(ir, scope, host)
        raw = {"plan_items": [{"capability": "form.remove_component", "slots": {"payload": {"nodeId": "n2"}}}]}
        with self.assertRaises(ValueError):
            REQUIREMENTS.validate_ir_scope(raw, scope, host)
        scope["node_ids"].append("n2")
        ir["plan_items"][1]["slots"].update(source_property="placeholder")
        with self.assertRaises(ValueError):
            REQUIREMENTS.validate_ir_scope(ir, scope, host)

    def test_ambiguous_property_scope_remains_a_business_clarification(self):
        host = compact_host()
        scope = REQUIREMENTS.resolve_scope({"components": ["NumberPicker"], "properties": [
            {"component_name": "NumberPicker", "property": "提示内容"}], "node_ids": []}, host)
        self.assertIn({"component_name": "NumberPicker", "property": "提示内容"}, scope["properties"])
        visible = MODEL.model_host_context(host, scope)
        self.assertTrue(visible["unavailableRequirements"])
        REQUIREMENTS.validate_ir_scope({"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
            "summary": "确认提示内容", "question": "是必填提示还是范围提示？", "clarification_kind": "property"}}]}, scope, host)

    def test_natural_language_search_phrase_resolves_to_dropdown_search_property(self):
        host = compact_host()
        host["currentSchema"]["fields"][0].update(componentName="SelectSingle", props={
            "label": "性别", "name": "gender", "options": [{"primaryKey": "1", "value": "1", "label": "男"}]})
        host["nodePolicies"]["n1"] = {"canRead": True, "canModify": True, "saved": False,
                                      "disabledName": False, "allowedProperties": list(CONTRACT.COMPONENT_DEFINITIONS["SelectSingle"])}
        scope = REQUIREMENTS.resolve_scope({"components": ["SelectSingle"], "properties": [
            {"component_name": "SelectSingle", "property": "允许进行搜索"}], "node_ids": ["n1"]}, host)
        self.assertEqual(scope["properties"], [{"component_name": "SelectSingle", "property": "showSearch"}])
        visible = MODEL.model_host_context(host, scope)
        self.assertEqual(set(visible["capabilities"]["components"]["SelectSingle"]["properties"]), {"showSearch"})
        self.assertEqual(host["currentSchema"]["fields"][0]["props"]["label"], "性别")

    def test_scope_guard_covers_clarification_candidates(self):
        scope = {"components": ["Input"], "properties": [], "node_ids": []}
        for slots in (
            {"field_draft": {"fields": [{"component_name": "Input.TextArea"}]}},
            {"field_draft": {"groups": [{"options": [{"patch": {"component_name": "Input.TextArea"}}]}]}},
        ):
            with self.assertRaises(ValueError):
                REQUIREMENTS.validate_ir_scope({"plan_items": [{"capability": "proposal.needs_clarification", "slots": slots}]}, scope, compact_host())

    def test_generated_contracts_are_reproducible_and_detect_tampering(self):
        path = Path(__file__).resolve().parents[2] / "sync_component_contracts.py"
        spec = importlib.util.spec_from_file_location("contract_sync_test", path)
        sync = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sync)
        source = {"format": sync.FORMAT, "catalogVersion": "component-properties.v1", "definitionRef": CONTRACT.RULESET_REF,
            "references": dict(CONTRACT.COMPONENT_DEFINITIONS), "components": {
                name: {prop: deepcopy(CONTRACT.DEFINITIONS[ref]) for prop, ref in properties.items()}
                for name, properties in CONTRACT.COMPONENT_DEFINITIONS.items()}}
        rendered = sync.render_contracts(source)
        self.assertEqual(rendered, sync.DEFAULT_OUTPUT.read_text(encoding="utf-8"))
        reversed_source = json.loads(json.dumps(source), object_pairs_hook=lambda items: dict(reversed(items)))
        self.assertEqual(rendered, sync.render_contracts(reversed_source))
        source["components"]["Input"]["label"]["description"] = "仅展示文字不改变执行指纹"
        self.assertEqual(rendered, sync.render_contracts(source))
        source["components"]["Input"]["label"]["operations"] = []
        with self.assertRaisesRegex(ValueError, "Individual definition references"):
            sync.render_contracts(source)

    def test_demand_view_loads_only_requested_rules_and_preserves_snapshot(self):
        host = compact_host()
        host["proposalId"] = "internal-confirmation-binding"
        before = deepcopy(host)
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}
        visible = MODEL.model_host_context(host, scope)
        self.assertEqual(list(visible["capabilities"]["components"]), ["Input"])
        self.assertEqual(list(visible["capabilities"]["components"]["Input"]["properties"]), ["label"])
        self.assertEqual(visible["proposalId"], host["proposalId"])
        self.assertEqual(visible["requestId"], host["requestId"])
        self.assertEqual(visible["target"], host["target"])
        self.assertEqual(MODEL.requirement_context(host)["proposalId"], host["proposalId"])
        self.assertNotIn("properties", visible["capabilities"]["components"]["Input"]["create"])
        self.assertNotIn("creationPropsSchema", json.dumps(visible))
        self.assertLess(size(visible), size(PROPOSAL.normalize_host_context(host)) // 5)
        visible["currentSchema"]["fields"][0]["props"].clear()
        self.assertEqual(host, before)

    def test_creation_rule_projection_is_scoped_without_changing_authorization(self):
        host = compact_host()
        before = deepcopy(host)
        scope = REQUIREMENTS.resolve_scope({"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "uniqueMessage"}], "node_ids": []}, host)
        visible = MODEL.model_host_context(host, scope)
        properties = visible["capabilities"]["components"]["Input"]["create"]["properties"]
        self.assertEqual(set(properties), {"uniqueMessage", "isUnique"})
        self.assertEqual(properties["uniqueMessage"]["valueSchema"]["type"], "string")
        knowledge = MODEL.model_host_context(host, {**scope, "knowledge_only": True})
        self.assertNotIn("properties", knowledge["capabilities"]["components"]["Input"]["create"])
        full = MODEL.model_host_context(host)
        self.assertIn("description", full["capabilities"]["components"]["Input"]["create"]["properties"])
        self.assertEqual(host, before)

    def test_requirement_index_includes_canvas_property_names_without_execution_rules(self):
        host = compact_host()
        host["currentSchema"]["fields"].append({
            "id": "attachment", "componentName": "Upload", "props": {"label": "合同文件"},
        })
        visible = MODEL.requirement_context(host)
        serialized = json.dumps(visible)
        for name in ("valueSchema", "operations", "propertyRules", "handlerId", "dependencies", "storageKeys"):
            self.assertNotIn(name, serialized)
        components = {item["componentName"]: item for item in visible["components"]}
        self.assertEqual(len(components), 37)
        self.assertEqual(components["Input"]["propertyIndex"]["descriptionDisplay"], ["描述显示方式", "说明展示方式"])
        self.assertIn("按钮文案", components["Upload"]["propertyIndex"]["buttonText"])
        self.assertNotIn("buttonText", components["Input"]["propertyIndex"])
        self.assertNotIn("propertyIndex", components["DatePicker"])
        self.assertLess(size(visible), 12000)

    def test_requirement_index_exposes_real_binding_and_conversion_negotiation(self):
        for source, expected in ((None, "unbound"), (0, "unbound"),
                                 ("saved-field", "persisted"), (False, "unknown")):
            with self.subTest(source_field_id=source):
                host = compact_host()
                host["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = source
                host["currentSchema"]["fields"][0].update(saved=True, disabledName=True)
                host["nodePolicies"]["n1"]["canConvert"] = True
                before = deepcopy(host)
                visible = MODEL.requirement_context(host)
                self.assertEqual(visible["nodes"][0]["bindingState"], expected)
                self.assertTrue(visible["nodes"][0]["policy"]["canConvert"])
                index = visible["capabilityIndex"]
                self.assertIn("form.convert_component", index["actions"])
                self.assertEqual(index["componentConversion"], {
                    "contractVersion": "component_replacement.v1", "atomic": True})
                self.assertEqual(host, before)

    def test_creation_view_does_not_use_existing_property_authorization(self):
        host = compact_host()
        restrict(host, {"components": {"Input": {"properties": {"label": None, "description": None}}}})
        before = deepcopy(host)
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": prop} for prop in ("label", "description")],
            "node_ids": [], "creation_only": True}
        visible = MODEL.model_host_context(host, scope)
        create = visible["capabilities"]["components"]["Input"]["create"]
        self.assertTrue(create["supported"])
        self.assertIn("label", create["writableProps"])
        self.assertIn("description", create["properties"])
        self.assertEqual(visible["unavailableRequirements"], [])
        self.assertNotIn("properties", visible["capabilities"]["components"]["Input"])
        existing = MODEL.model_host_context(host, {**scope, "creation_only": False})
        self.assertEqual({entry["property"] for entry in existing["unavailableRequirements"]},
                         {"label", "description"})
        self.assertEqual(host, before)

    def test_requirement_creation_index_matches_menu_and_preserves_failure_reason(self):
        for create, expected in ((None, False), ({"writableProps": ["name"]}, False), ({}, True)):
            with self.subTest(create=create):
                host = compact_host()
                host["currentSchema"]["fields"] = []
                restrict(host, {"components": {"Input": {"create": create}}})
                visible = MODEL.requirement_context(host)
                entry = next(entry for entry in visible["components"] if entry["componentName"] == "Input")
                self.assertEqual(entry["create"]["supported"], expected)
                menu = PROPOSAL.proposal_capabilities(host, components=["Input"])
                self.assertEqual(any(entry["capability"] == "form.field.define" for entry in menu), expected)
                if not expected:
                    self.assertTrue(entry["create"]["code"])
                    self.assertTrue(entry["create"]["reason"])
        host = compact_host()
        host["capabilities"]["profileRef"] = "sha256:unknown"
        entry = next(entry for entry in MODEL.requirement_context(host)["components"]
                     if entry["componentName"] == "Input")
        self.assertEqual(entry["create"]["code"], "CAPABILITY_PROFILE_MISMATCH")

    def test_creation_view_reports_actual_new_property_restrictions(self):
        host = compact_host()
        restrict(host, {"components": {"Input": {"create": {
            "properties": {"description": {"operations": []}}}}}})
        scope = {"components": ["Input"], "properties": [
            {"component_name": "Input", "property": "description"}], "node_ids": [], "creation_only": True}
        visible = MODEL.model_host_context(host, scope)
        self.assertTrue(visible["capabilities"]["components"]["Input"]["create"]["supported"])
        self.assertEqual([(entry["property"], entry["code"], entry["operation"])
                          for entry in visible["unavailableRequirements"]],
                         [("description", "OPERATION_UNSUPPORTED", "create")])

    def test_compound_schema_is_loaded_from_local_contract(self):
        host = compact_host()
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "formatValidation"}], "node_ids": ["n1"]}
        definition = MODEL.model_host_context(host, scope)["capabilities"]["components"]["Input"]["properties"]["formatValidation"]
        self.assertFalse(definition["valueSchema"]["additionalProperties"])
        for value, expected in (({"format": "email", "message": "请输入邮箱"}, "ready"), ({"format": "email", "unknown": True}, "unsupported")):
            proposal = PROPOSAL.compile_form_proposal(property_ir("formatValidation", value), host)["output"]["form_proposal"]
            self.assertEqual(proposal["status"], expected, proposal)


class RealDemandPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        name = "real_demand_pipeline_tests"
        package = ModuleType(name)
        package.__path__ = [str(root)]
        sdk = ModuleType("specialized.builder.sdk")
        sdk.create_external_agent = MagicMock()
        cls.modules = patch.dict(sys.modules, {name: package, "specialized": ModuleType("specialized"),
            "specialized.builder": ModuleType("specialized.builder"), "specialized.builder.sdk": sdk})
        cls.modules.start()
        cls.addClassCleanup(cls.modules.stop)
        spec = importlib.util.spec_from_file_location(name + ".agent_definition", root / "agent_definition.py")
        cls.agent = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.agent
        spec.loader.exec_module(cls.agent)

    async def test_choice_recommendation_examples_reach_confirmation_without_extra_questions(self):
        for request, component, count in (
            ("生成用章审批表，包含用章类型字段", "Radio.Group", 3),
            ("生成报销审批表，包含费用类型字段", "SelectSingle", 4),
        ):
            with self.subTest(request=request):
                host = compact_host()
                host["currentSchema"]["fields"] = []
                host["canvas"]["isBlank"] = True
                host["selection"] = {}
                original = deepcopy(host)

                async def generate(**kwargs):
                    rules = "\n".join(kwargs["prompt_rules"])
                    self.assertIn("1～3个", rules)
                    self.assertIn("4个及以上", rules)
                    if kwargs["output_type"] == "internal":
                        return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                            "components": ["Radio.Group", "SelectSingle"], "properties": [], "node_ids": [],
                        }}, None)
                    example = next(item for item in kwargs["examples"] if item["input"] == request)
                    return kwargs["compiler"](deepcopy(example["output"]), None)

                context = SimpleNamespace(inputs=request, context=host, event_publisher=AsyncMock(),
                    clarification=SimpleNamespace(request=AsyncMock()),
                    native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
                for handler in (self.agent.analyze_form_requirement, self.agent.prepare_form_requirement,
                                self.agent.collect_guidance, self.agent.prepare_confirmed_requirement):
                    result = await handler(context)
                    self.assertEqual(result["status"], "completed", result)
                    context.inputs = result["output"]
                result = await self.agent.generate_confirmed_proposal(context)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
                payload = proposal["actions"][0]["payload"]
                self.assertEqual(payload["componentName"], component)
                self.assertEqual(len(payload["props"]["options"]), count)
                self.assertIn("建议", proposal["summary"])
                for option in payload["props"]["options"]:
                    self.assertIn(option["label"], proposal["summary"])
                    self.assertRegex(option["value"], r"^[0-9]+$")
                self.assertEqual(host, original)
                context.clarification.request.assert_not_awaited()
                self.assertEqual(context.native_capability.generate.await_count, 2)
                context.event_publisher.assert_awaited_once()

    async def test_untyped_append_with_empty_scope_enters_inline_clarification(self):
        host = compact_host()
        restrict(host, {"components": {"Upload": {"create": None}}})
        recommendations = [{"label": label, "patch": {"label": label}}
                           for label in ("学号", "联系电话", "电子邮箱", "家庭地址", "紧急联系人", "班级")]
        draft = {"capability": "proposal.needs_clarification", "slots": {
            "request_intent": "field_change", "clarification_kind": "field_addition",
            "question": "新增什么字段？", "field_draft": {
                "prefill": "新增一个字段", "begin": {"result_kind": "form_fields", "mode": "append"},
                "fields": [{"client_ref": "field_1", "name": "field_1", "label": "联系人", "component_name": "Input"}],
                "groups": [{"field": 0, "slot": "semantics", "reason": "用途未定", "options": recommendations}],
            },
        }}

        async def generate(**kwargs):
            if kwargs["output_type"] == "internal":
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                    "components": [], "properties": [], "node_ids": [],
                }}, None)
            visible = kwargs["input_data"]["host_context"]
            self.assertEqual(visible["capabilities"]["components"], {})
            self.assertIn("Input", visible["fieldClarificationComponents"])
            direct = {"plan_items": [
                {"capability": "proposal.begin", "slots": {"result_kind": "form_fields", "mode": "append"}},
                {"capability": "form.field.define", "slots": draft["slots"]["field_draft"]["fields"][0]},
            ]}
            self.assertEqual(kwargs["compiler"](direct, None)["error_code"], "form_requirement_scope_mismatch")
            return kwargs["compiler"]({"plan_items": [draft]}, None)

        context = SimpleNamespace(inputs="在当前画布上，新增一个字段", context=host,
                                  native_capability=SimpleNamespace(generate=generate))
        result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "needs_clarification", proposal)
        self.assertIn("fieldGuidance", proposal)
        self.assertNotIn("actions", proposal)

        async def answer_inline(**kwargs):
            question, = kwargs["questions"]
            *suggestions, custom = question["options"]
            self.assertEqual(len(suggestions), 3)
            self.assertTrue({option["label"] for option in suggestions} <= {item["label"] for item in recommendations})
            self.assertEqual(custom["label"], "自定义")
            self.assertFalse(custom["selectable"])
            self.assertEqual((question["options_mode"], question["selection_mode"]), ("tree", "single"))
            types = {option["label"]: option["id"] for option in custom["children"]}
            self.assertNotIn("附件", types)
            self.assertTrue(types["多行文本"].endswith(":component:Input_dTextArea"))
            for type_id in types.values():
                self.assertRegex(type_id.rsplit(":", 1)[1], r"^[A-Za-z][A-Za-z0-9_]*$")
            return {"kind": "group", "answers": {question["id"]: {"kind": "text", "text": json.dumps({
                "schema": "form_field.custom.v1", "title": "合同说明", "typeOptionId": types["富文本"],
            })}}}

        context.inputs = result["output"]
        context.clarification = SimpleNamespace(request_group=AsyncMock(side_effect=answer_inline), request=AsyncMock())
        collected = await self.agent.collect_guidance(context)
        self.assertEqual(collected["status"], "completed", collected)
        field, = collected["output"]["fieldSelection"]["fields"]
        self.assertEqual(field["client_ref"], "field_1")
        self.assertEqual(field["label"], "合同说明")
        self.assertEqual(field["component_name"], "RichText")
        self.assertRegex(field["name"], r"^htsm_[a-z0-9]{4}$")
        context.clarification.request_group.assert_awaited_once()
        context.clarification.request.assert_not_awaited()
        context.inputs = collected["output"]
        final = await self.agent.generate_confirmed_proposal(context)
        proposal = final["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready")
        action, = proposal["actions"]
        self.assertEqual((action["action"], action["payload"]["componentName"]), ("form.add_component", "RichText"))
        self.assertEqual(action["payload"]["props"]["label"], "合同说明")

    async def test_analysis_then_local_rule_loading_then_final_compilation(self):
        host = compact_host()
        calls = []
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}

        async def generate(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                self.assertNotIn("valueSchema", json.dumps(kwargs["input_data"]))
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            props = kwargs["input_data"]["host_context"]["capabilities"]["components"]["Input"]["properties"]
            self.assertEqual(list(props), ["label"])
            # The 37-component name index is retained; execution schemas remain scoped.
            visible = kwargs["input_data"]["host_context"]["capabilities"]["components"]
            self.assertEqual(list(visible), ["Input"])
            # 仅修改标题时不注入无关创建规则，保持远端的按需裁剪与输入预算。
            self.assertNotIn("properties", visible["Input"]["create"])
            self.assertLess(size(kwargs["input_data"]), 12000)
            return kwargs["compiler"](property_ir(), None)

        result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="把姓名标题改为学生姓名", context=host,
            native_capability=SimpleNamespace(generate=generate)), publish=False)
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)

    async def test_container_generation_uses_scoped_rules_and_full_independent_snapshot(self):
        host = compact_host()
        host["currentSchema"]["props"] = {"columns": 2, "styles": {"paddingTop": 0, "paddingLeft": 24}}
        before = deepcopy(host)
        calls = []
        scope = {"components": [], "properties": [], "node_ids": [],
                 "form_properties": ["列数", "内边距"]}

        async def generate(**kwargs):
            calls.append(kwargs)
            if kwargs["output_type"] == "internal":
                self.assertIn("formPropertyIndex", kwargs["input_data"]["host_index"])
                self.assertNotIn("valueSchema", json.dumps(kwargs["input_data"]))
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            visible = kwargs["input_data"]["host_context"]
            rules = visible["capabilities"]["formConfig"]["properties"]
            self.assertEqual(set(rules), {"columns", "padding"})
            self.assertEqual(rules["padding"]["currentValue"], {"top": 0, "right": 16, "bottom": 16, "left": 24})
            visible["currentSchema"]["props"]["columns"] = 4
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {
                    "summary": "调整列数及上内边距", "result_kind": "form_actions", "mode": "append"}},
                {"capability": "form.update_form_config", "slots": {"payload": {"changes": {"columns": 3}}}},
                {"capability": "form.update_form_config", "slots": {"payload": {"changes": {
                    "padding": {"top": 12, "right": 16, "bottom": 16, "left": 24}}}}},
            ]}, None)

        result = await self.agent.generate_form_proposal(SimpleNamespace(
            inputs="表单改为三列，上内边距改为12px，其它保持不变", context=host,
            native_capability=SimpleNamespace(generate=generate)), publish=False)
        self.assertEqual(len(calls), 2)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actionVersion"], "form_change_actions.v3")
        self.assertEqual(proposal["actions"][0]["preconditions"]["before"], {"exists": True, "value": 2})
        self.assertEqual(host, before)

    async def test_attachment_aliases_load_value_guidance_and_compile_dependent_changes(self):
        for deny_button in (False, True):
            with self.subTest(deny_button=deny_button):
                host = compact_host()
                host["currentSchema"]["fields"].append({
                    "id": "attachment", "componentName": "Upload", "props": {
                        "label": "合同文件", "name": "contract_file", "uploadType": "click",
                        "uploadSizeLimit": "10", "uploadFormat": "all", "buttonText": "上传附件",
                    },
                })
                host["nodePolicies"]["attachment"] = {
                    "canRead": True, "canModify": True, "saved": False, "disabledName": False,
                    "allowedProperties": list(CONTRACT.COMPONENT_DEFINITIONS["Upload"]),
                }
                if deny_button:
                    restrict(host, {"components": {"Upload": {"properties": {"buttonText": None}}}})
                calls = []
                values = {
                    "uploadSizeLimit": "custom", "customUploadSizeLimit": 200,
                    "uploadFormat": "custom", "customAllowedTypes": ".doc,.docx",
                    "buttonText": "上传合同",
                }

                async def generate(**kwargs):
                    calls.append(kwargs["output_type"])
                    if kwargs["output_type"] == "internal":
                        index = {item["componentName"]: item for item in kwargs["input_data"]["host_index"]["components"]}
                        self.assertIn("附件大小限制", index["Upload"]["propertyIndex"]["uploadSizeLimit"])
                        self.assertIn("文件类型限制", index["Upload"]["propertyIndex"]["uploadFormat"])
                        self.assertIn("按钮文案", index["Upload"]["propertyIndex"]["buttonText"])
                        return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                            "components": ["Upload"], "node_ids": ["attachment"], "properties": [
                                {"component_name": "Upload", "property": alias}
                                for alias in ("附件大小限制", "文件类型限制", "按钮文案")
                            ],
                        }}, None)
                    context = kwargs["input_data"]["host_context"]
                    props = context["capabilities"]["components"]["Upload"]["properties"]
                    self.assertEqual(set(props), values.keys() - ({"buttonText"} if deny_button else set()))
                    self.assertIn("200MB", props["uploadSizeLimit"]["description"])
                    self.assertIn(".doc,.docx", props["uploadFormat"]["description"])
                    if deny_button:
                        self.assertEqual([item["property"] for item in context["unavailableRequirements"]], ["buttonText"])
                    return kwargs["compiler"]({"plan_items": [
                        {"capability": "proposal.begin", "slots": {
                            "result_kind": "property_changes", "request_intent": "field_change", "summary": "调整合同文件",
                        }},
                        *[{"capability": "form.property.change", "slots": {
                            "node_id": "attachment", "property": prop, "operation": "set", "value": value,
                        }} for prop, value in values.items()],
                    ]}, None)

                result = await self.agent.generate_form_proposal(SimpleNamespace(
                    inputs="合同文件的附件大小限制设为200MB，只允许Word文件，按钮文案改为上传合同",
                    context=host, native_capability=SimpleNamespace(generate=generate)), publish=False)
                self.assertEqual(calls, ["internal", "json"])
                proposal = result["output"]["form_proposal"]
                if deny_button:
                    self.assertEqual(proposal["status"], "unsupported", proposal)
                    self.assertEqual(proposal["diagnostics"][0]["code"], "UNSUPPORTED_PROPERTY")
                    self.assertNotIn("actions", proposal)
                    continue
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
                actions = {action["payload"]["property"]: action for action in proposal["actions"]}
                self.assertEqual({prop: action["payload"]["value"] for prop, action in actions.items()}, values)
                for action in actions.values():
                    self.assertEqual(action["action"], "form.apply_property_change")
                    self.assertEqual(action["payload"]["nodeId"], "attachment")
                self.assertEqual(actions["uploadSizeLimit"]["dependsOn"], [actions["customUploadSizeLimit"]["actionId"]])
                self.assertEqual(actions["uploadFormat"]["dependsOn"], [actions["customAllowedTypes"]["actionId"]])

    async def test_saved_choice_generation_receives_effective_locks_and_preserves_explicit_locks(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for explicit_lock in (False, True):
                with self.subTest(component=component, explicit_lock=explicit_lock):
                    host = compact_host()
                    field = host["currentSchema"]["fields"][0]
                    field.update(componentName=component, saved=True)
                    field["props"].update(sourceFieldId="stored-choice", disabledName=True,
                        options={"isColor": False, "dataSource": [
                            {"primaryKey": "pk-a", "label": "甲", "value": "1", "disabled": False, "color": "#112233"},
                            {"primaryKey": "pk-b", "label": "乙", "value": "2", "disabled": False, "color": "#445566"},
                        ]})
                    host["nodePolicies"]["n1"].update(saved=True, disabledName=True,
                        allowedProperties=list(CONTRACT.COMPONENT_DEFINITIONS[component]))
                    if explicit_lock:
                        host["nodePolicies"]["n1"]["lockedProperties"] = ["options"]
                    before = deepcopy(host)
                    calls = []
                    scope = {"components": [component], "node_ids": ["n1"],
                             "properties": [{"component_name": component, "property": prop}
                                            for prop in ("options", "enableColor", "relatedParentField")]}
                    ir = property_ir("options", [{"primaryKey": "pk-a", "label": "新甲", "color": "#abcdef"}])
                    ir["plan_items"].append(property_ir("enableColor", True)["plan_items"][1])

                    async def generate(**kwargs):
                        calls.append(kwargs)
                        if len(calls) == 1:
                            return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
                        visible = kwargs["input_data"]["host_context"]
                        properties = visible["capabilities"]["components"][component]["properties"]
                        for prop in ("options", "enableColor", "relatedParentField"):
                            self.assertFalse(properties[prop]["savedLock"])
                            self.assertTrue(properties[prop]["editableAfterSave"])
                        self.assertEqual(visible["nodePolicies"]["n1"], host["nodePolicies"]["n1"])
                        prompts = "\n".join(kwargs["prompt_rules"])
                        self.assertIn("editableAfterSave=true", prompts)
                        self.assertIn("lockedProperties/readOnlyProperties", prompts)
                        return kwargs["compiler"](ir, None)

                    result = await self.agent.generate_form_proposal(SimpleNamespace(
                        inputs="将已保存选项甲改为新甲、颜色改为#abcdef，并开启颜色", context=host,
                        native_capability=SimpleNamespace(generate=generate)), publish=False)
                    self.assertEqual(len(calls), 2)
                    proposal = result["output"]["form_proposal"]
                    if explicit_lock:
                        self.assertEqual(proposal["status"], "unsupported", proposal)
                        self.assertEqual(proposal["diagnostics"][0]["code"], "PROPERTY_READ_ONLY")
                        self.assertNotIn("actions", proposal)
                    else:
                        self.assertEqual(proposal["status"], "ready", proposal)
                        self.assertEqual([action["payload"]["property"] for action in proposal["actions"]],
                                         ["options", "enableColor"])
                        self.assertEqual(proposal["actions"][1]["dependsOn"], [proposal["actions"][0]["actionId"]])
                    self.assertEqual(host, before)

    async def test_description_display_generation_is_not_blocked_by_form_mode(self):
        host = compact_host()
        host["currentSchema"]["props"] = {"extraType": "icon"}
        host["currentSchema"]["fields"][0]["props"]["extraType"] = "icon"
        before = deepcopy(host)
        calls = []
        scope = {"components": ["Input"], "node_ids": ["n1"],
                 "properties": [{"component_name": "Input", "property": "说明展示方式"}]}

        async def generate(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            definition = kwargs["input_data"]["host_context"]["capabilities"]["components"]["Input"]["properties"]["descriptionDisplay"]
            self.assertIn("不因表单级", definition["description"])
            self.assertIn("不得因表单级", "\n".join(kwargs["prompt_rules"]))
            return kwargs["compiler"](property_ir("descriptionDisplay", "text"), None)

        result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="把描述显示方式设为平铺，不改全局设置",
            context=host, native_capability=SimpleNamespace(generate=generate)), publish=False)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 1)
        self.assertEqual(proposal["actions"][0]["payload"]["value"], "text")
        self.assertEqual(host, before)

    async def test_create_and_mixed_workflows_load_only_selected_components(self):
        for new_form in (True, False):
            with self.subTest(new_form=new_form):
                host = compact_host()
                if new_form:
                    host["currentSchema"]["fields"] = []
                    host["canvas"]["isBlank"] = True
                scope = {"components": ["Input"], "properties": [] if new_form else [{"component_name": "Input", "property": "label"}],
                         "node_ids": [] if new_form else ["n1"]}
                calls = []
                ir = {"plan_items": [
                    {"capability": "proposal.begin", "slots": {"summary": "新增姓名", "request_intent": "form_creation" if new_form else "field_change",
                        "result_kind": "form_fields" if new_form else "form_changes", "mode": "replace_empty_form" if new_form else "append"}},
                    {"capability": "form.field.define", "slots": {"client_ref": "student_name", "component_name": "Input", "label": "学生姓名", "name": "student_name"}},
                ]}
                if not new_form:
                    ir["plan_items"].append(property_ir()["plan_items"][1])

                async def generate(**kwargs):
                    calls.append(kwargs)
                    if len(calls) == 1:
                        return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
                    capabilities = {item["capability"]: item for item in kwargs["allowed_capabilities"]}
                    fields = capabilities["form.field.define"]["slots_schema"]
                    self.assertEqual(fields["properties"]["component_name"]["enum"], ["Input"])
                    self.assertNotIn("DatePicker", json.dumps(fields))
                    return kwargs["compiler"](ir, None)

                result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="生成学生表" if new_form else "新增学生姓名并改原字段标题",
                    context=host, native_capability=SimpleNamespace(generate=generate)), publish=False)
                proposal = result["output"]["form_proposal"]
                self.assertEqual(proposal["status"], "ready", proposal)
                self.assertEqual(len(proposal["actions"]), 1 if new_form else 2)

    async def test_new_student_form_retries_a_conflicting_knowledge_scope_once(self):
        request = "帮我生成学生信息表单，字段有：学号、姓名、性别、班级、入学日期。"
        fields = [
            ("学号", "student_id", "Input"), ("姓名", "student_name", "Input"),
            ("性别", "gender", "Radio.Group"), ("班级", "student_class", "Input"),
            ("入学日期", "admission_date", "DatePicker"),
        ]
        ir = {"plan_items": [{"capability": "proposal.begin", "slots": {
            "summary": "新建学生信息表单", "request_intent": "form_creation",
            "result_kind": "form_fields", "mode": "replace_empty_form",
        }}]}
        for label, name, component in fields:
            slots = {"client_ref": name, "name": name, "label": label, "component_name": component}
            if name == "gender":
                slots["options"] = [{"label": value, "value": value} for value in ("男", "女")]
            ir["plan_items"].append({"capability": "form.field.define", "slots": slots})

        for scenario in ("recovered", "still_conflicts", "creation_not_allowed"):
            with self.subTest(scenario=scenario):
                host = compact_host()
                if scenario == "creation_not_allowed":
                    restrict(host, {"components": {"DatePicker": {"create": None}}})
                host["canvas"]["isBlank"] = True
                host["currentSchema"]["fields"] = []
                host["selection"] = {}
                host["nodePolicies"] = {}
                calls = []

                async def generate(**kwargs):
                    output_type = kwargs["output_type"]
                    calls.append(output_type)
                    self.assertEqual(kwargs["input_data"]["user_input"], request)
                    if output_type == "internal":
                        is_retry = len(calls) == 3
                        self.assertEqual(any("上次按知识说明分析" in rule for rule in kwargs["prompt_rules"]), is_retry)
                        payload = {"capability": "form.requirements.analyze", "slots": {
                            "components": ["Input", "Radio.Group", "DatePicker"], "properties": [], "node_ids": [],
                            "knowledge_only": not is_retry or scenario == "still_conflicts",
                        }}
                    else:
                        payload = ir
                    compiled = kwargs["compiler"](payload, None)
                    if len(calls) == 2:
                        self.assertEqual(compiled["error_code"], "form_requirement_scope_mismatch")
                        self.assertFalse(compiled["abort_run"])
                    return SimpleNamespace(**compiled)

                result = await self.agent.prepare_form_requirement(SimpleNamespace(inputs=request, context=host,
                    native_capability=SimpleNamespace(generate=generate)))
                if scenario == "still_conflicts":
                    self.assertEqual(result["error_code"], "form_requirement_scope_mismatch", result)
                    self.assertTrue(result["abort_run"])
                    self.assertIsNone(result.get("output"))
                else:
                    self.assertEqual(result["status"], "completed", result)
                    proposal = result["output"]["proposal"]
                    if scenario == "creation_not_allowed":
                        self.assertEqual(proposal["status"], "unsupported", proposal)
                        self.assertNotIn("actions", proposal)
                    else:
                        self.assertEqual(proposal["status"], "ready", proposal)
                        self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
                        self.assertEqual([item["payload"]["props"]["label"] for item in proposal["actions"]],
                                         [label for label, _, _ in fields])
                self.assertEqual(calls, ["internal", "json", "internal", "json"])
                self.assertIn({"code": "FORM_REQUIREMENT_KNOWLEDGE_SCOPE_RETRY"}, result["diagnostics"])

    async def test_empty_canvas_local_addition_keeps_field_change_intent(self):
        host = compact_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        host["nodePolicies"] = {}
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                    "components": ["Input"], "properties": [], "node_ids": []}}, None)
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {"summary": "新增姓名", "result_kind": "form_fields",
                    "mode": "append", "request_intent": "field_change"}},
                {"capability": "form.field.define", "slots": {"client_ref": "person", "component_name": "Input",
                    "label": "姓名", "name": "person"}},
            ]}, None)

        result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="新增姓名字段", context=host,
            native_capability=SimpleNamespace(generate=generate)), publish=False)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["mode"], "append")
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["label"], "姓名")

    async def test_description_without_host_write_contract_stays_available(self):
        calls = []
        scope = {"components": ["Input"], "properties": [], "node_ids": [], "knowledge_only": True}

        async def generate(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            return kwargs["compiler"]({"plan_items": [
                {"capability": "proposal.begin", "slots": {"summary": "介绍输入框", "result_kind": "component_description"}},
                {"capability": "form.component.describe", "slots": {"component_name": "Input"}},
            ]}, None)

        result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="介绍输入框有哪些属性", context={},
            native_capability=SimpleNamespace(generate=generate)), publish=False)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("actions", result["output"]["form_proposal"])
        self.assertEqual(result["output"]["form_proposal"]["status"], "no_change", result)
        self.assertIn("必填", result["output"]["form_proposal"]["summary"])
        with self.assertRaises(ValueError):
            REQUIREMENTS.validate_ir_scope(property_ir(), scope, compact_host())

    async def test_first_stage_scope_is_not_compiler_authority(self):
        calls = []
        host = compact_host()
        scope = {"components": ["Input"], "properties": [{"component_name": "Input", "property": "label"}], "node_ids": ["n1"]}

        async def generate(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": scope}, None)
            kwargs["input_data"]["host_context"]["capabilities"]["components"]["Input"]["properties"]["label"]["operations"] = ["set"]
            kwargs["input_data"]["requirement_scope"]["properties"].append({"component_name": "Input", "property": "placeholder"})
            scope_failure = kwargs["compiler"](property_ir("placeholder", "请输入"), None)
            self.assertEqual(scope_failure["error_code"], "form_requirement_scope_mismatch")
            host["nodePolicies"]["n1"]["canModify"] = True
            return kwargs["compiler"](property_ir(), None)

        host["nodePolicies"]["n1"]["canModify"] = False
        result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="改标题", context=host,
            native_capability=SimpleNamespace(generate=generate)), publish=False)
        proposal = result["output"]["form_proposal"]
        self.assertNotEqual(proposal["status"], "ready", proposal)
        self.assertNotIn("actions", proposal)

    async def test_malformed_analysis_cannot_fall_back_to_full_rule_injection(self):
        calls = []

        async def generate(**kwargs):
            calls.append(kwargs)
            return {"status": "completed", "output": {"requirement_scope": {"components": []}}}

        result = await self.agent.generate_form_proposal(SimpleNamespace(inputs="改标题", context=compact_host(),
            native_capability=SimpleNamespace(generate=generate)), publish=False)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["status"], "failed")
