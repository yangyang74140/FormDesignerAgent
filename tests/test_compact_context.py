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


    def test_generated_contracts_are_reproducible_and_detect_tampering(self):
        path = Path(__file__).resolve().parents[1] / "sync_component_contracts.py"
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
        components = {item["componentName"]: item for item in visible["components"]}
        self.assertIn("valueSchema", components["Input"]["defaultValueRule"])
        self.assertNotIn("defaultValueRule", components["DatePicker"])
        serialized = json.dumps({**visible, "components": [
            {key: value for key, value in entry.items() if key != "defaultValueRule"}
            for entry in visible["components"]]})
        for name in ("valueSchema", "operations", "propertyRules", "handlerId", "dependencies", "storageKeys"):
            self.assertNotIn(name, serialized)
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
        root = Path(__file__).resolve().parents[1] / "specialized-agent-package"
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
