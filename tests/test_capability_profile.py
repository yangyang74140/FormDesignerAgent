"""Production form_context.v2 regressions, without the legacy fixture adapter."""
from copy import deepcopy
import hashlib
import json
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module

PROFILE = load_compiler_module("capability_profile")
BASELINE = load_compiler_module("components.definitions._shared.capability_profiles")
CONTRACT = load_compiler_module("context_contract")
PROPOSAL = load_compiler_module("proposal")
PROPERTIES = load_compiler_module("properties")
MODEL = load_compiler_module("model_context")
ACTIONS = load_compiler_module("action_rules")
MODES = load_compiler_module("modes")


def host(device="pc", layout="flow"):
    return {
        "requestId": "profile-round-1",
        "snapshotScope": "full",
        "target": {"schemaId": "profile-form", "formId": "saved-form", "revision": "r1"},
        "canvas": {"deviceMode": device, "layoutMode": layout, "isBlank": False},
        "currentSchema": {"fields": [{
            "id": "existing", "componentName": "Input", "saved": False,
            "props": {"label": "原姓名", "name": "existing_name", "placeholder": "未保存提示"},
        }]},
        "selection": {"nodeId": "existing"},
        "nodePolicies": {"existing": policy("Input")},
        "capabilities": {"contextVersion": "form_context.v2", "profileRef": BASELINE.PROFILE_REF},
    }


def saved_dropdown_context(component="SelectSingle"):
    context = host()
    field = context["currentSchema"]["fields"][0]
    field.update(componentName=component, saved=True)
    field["props"].update(sourceFieldId="stored-choice", options={"dataSource": [
        {"primaryKey": "pk-a", "value": "1", "label": "甲", "disabled": False,
         "activeKey": True, "color": "#112233", "unknown": {"keep": True}},
        {"primaryKey": "pk-b", "value": "2", "label": "乙", "disabled": False,
         "activeKey": False, "color": "#445566"},
    ], "isColor": False, "nextValueSeed": 9, "unknown": {"keep": True}},
        defaultValue=["1"] if component in ("SelectMulti", "CheckboxGroup") else "1",
        defaultValueConfig="custom")
    context["nodePolicies"]["existing"] = {**policy(component), "saved": True}
    return context


def policy(component):
    return {"canRead": True, "canModify": True, "saved": False, "disabledName": False,
            "allowedProperties": list(CONTRACT.COMPONENT_DEFINITIONS[component])}


def begin(kind, **slots):
    return {"capability": "proposal.begin", "slots": {"summary": "本轮变更", "result_kind": kind, **slots}}


def change(prop="label", value="新姓名", node="existing", operation="set"):
    slots = {"node_id": node, "property": prop, "operation": operation}
    if operation == "set":
        slots["value"] = value
    return {"capability": "form.property.change", "slots": slots}


def property_ir(*items):
    return {"plan_items": [begin("property_changes"), *(items or (change(),))]}


def field_ir(placeholder=None, mode="append"):
    slots = {"client_ref": "added", "component_name": "Input", "label": "新增姓名",
             "name": "added_name", "required": False}
    if placeholder is not None:
        slots["placeholder"] = placeholder
    return {"plan_items": [begin("form_fields", mode=mode),
                           {"capability": "form.field.define", "slots": slots}]}


def raw_ir(action="form.update_component", payload=None):
    if payload is None:
        payload = {"nodeId": "existing", "changes": {"label": "原始修改姓名"}}
    return {"plan_items": [begin("form_actions", mode="append"),
                           {"capability": action, "slots": {"payload": payload}}]}


def restrict(context, capabilities=None, **profile_restrictions):
    if capabilities is not None:
        profile_restrictions["capabilities"] = capabilities
    context["capabilities"]["restrictions"] = profile_restrictions
    return context


def compile_proposal(context, ir=None, **kwargs):
    return PROPOSAL.compile_form_proposal(ir or property_ir(), context, **kwargs)["output"]["form_proposal"]


def compile_property(context, ir=None):
    return PROPERTIES.compile_property_request((ir or property_ir())["plan_items"], context,
        {"protocol": "form-agent.v1", "schemaVersion": "1.1.0", "proposalId": "profile-property"})


class CapabilityProfileTests(unittest.TestCase):
    def ready(self, result):
        self.assertEqual(result["status"], "ready", result)
        self.assertTrue(result.get("actions"), result)
        return result["actions"]

    def refused(self, result, code=None):
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)
        if code is not None:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)

    def test_upload_panel_aliases_compile_with_packaged_profile(self):
        context = host()
        context["currentSchema"]["fields"][0].update(componentName="Upload", props={
            "label": "合同附件", "name": "contract_file", "uploadType": "click",
            "uploadFileLimit": 5, "showUploadButton": True,
            "displaySettings": {"hiddenActions": ["rename"], "visibleFields": ["fileSize"], "showAttachmentTip": True},
        })
        context["nodePolicies"]["existing"] = policy("Upload")
        settings = {"hiddenActions": ["rename"], "visibleFields": ["fileSize"], "showAttachmentTip": False}
        operations = (
            ("附件上传方式", "uploadType", "drag"),
            ("上传数量限制", "uploadFileLimit", 3),
            ("隐藏上传按钮", "showUploadButton", False),
            ("附件提示语", "displaySettings", settings),
        )
        actions = self.ready(compile_proposal(context, property_ir(
            *(change(alias, value) for alias, _, value in operations))))
        self.assertEqual(
            [(action["payload"]["property"], action["payload"]["value"]) for action in actions],
            [(prop, value) for _, prop, value in operations],
        )

    def test_cascader_tree_projects_existing_metadata_through_real_profile(self):
        context = host()
        original_tree = [{"label": "省", "value": "province", "code": 1, "children": [
            {"label": "市", "value": "city", "children": [
                {"label": "区", "value": 10, "code": 110101, "legacy": {"keep": True}},
            ]},
        ]}]
        field = context["currentSchema"]["fields"][0]
        field.update(componentName="CascaderSelect", props={
            "label": "测试级联选择", "name": "cascade_test", "multiple": True, "defaultValue": [],
            "options": {"dataSource": original_tree, "seed": 99},
        })
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        before = deepcopy(context)
        proposed = deepcopy(field["props"]["options"])
        proposed["dataSource"].append({"label": "测试区域", "value": "test_region", "children": [
            {"label": "测试城市甲", "value": "test_city_a"},
            {"label": "测试城市乙", "value": "test_city_b"},
        ]})
        actions = self.ready(compile_proposal(context, property_ir(change("options", proposed))))
        tree_action, = actions
        self.assertEqual(set(tree_action["payload"]["value"]), {"dataSource"})
        sent = tree_action["payload"]["value"]["dataSource"]
        self.assertNotIn("code", sent[0])
        self.assertEqual(sent[0]["children"][0]["children"][0], {"label": "区", "value": 10})
        self.assertEqual(tree_action["preconditions"]["before"], {
            "exists": True, "value": {key: before["currentSchema"]["fields"][0]["props"][key]
                                      for key in ("options", "defaultValue")},
        })
        self.assertTrue(any("清空默认值" in effect for effect in tree_action["display"]["effects"]))
        self.assertEqual(context, before)
        structural = deepcopy(tree_action["payload"]["value"])
        self.ready(compile_proposal(context, property_ir(change("options", structural))))
        no_change = compile_proposal(context, property_ir(change("options", {"dataSource": original_tree})))
        self.assertEqual(no_change["status"], "no_change", no_change)
        workflow = load_compiler_module("component_workflow")
        normalized = PROPOSAL.normalize_host_context(context)
        item = workflow._canonical_item({"operation": "property_changes", "label": "测试级联选择",
            "component_name": "CascaderSelect", "node_id": "existing", "requirements": "追加静态节点",
            "properties": ["options"], "confirmed": []}, normalized, 1)
        menu, _ = workflow._menu(item, ["options"], normalized, 0)
        validated = workflow._validate_fragment({"plan_items": [change("options", proposed)]},
            item, ["options"], normalized, 0, menu)
        self.assertEqual(validated[0]["slots"]["value"], proposed)
        for mutation in ("changed", "nested-type", "injected", "new-node", "container"):
            invalid = deepcopy(proposed)
            leaf = invalid["dataSource"][0]["children"][0]["children"][0]
            if mutation == "changed":
                leaf["code"] = 999
            elif mutation == "nested-type":
                leaf["legacy"]["keep"] = 1
            elif mutation == "injected":
                leaf["remote"] = "not-existing"
            elif mutation == "container":
                invalid["seed"] = 100
            else:
                invalid["dataSource"][-1]["children"][0]["code"] = 999
            self.refused(compile_proposal(context, property_ir(change("options", invalid))), "CASCADER_METADATA_CHANGED")
            with self.assertRaises(PROPERTIES._Rejected) as caught:
                workflow._validate_fragment({"plan_items": [change("options", invalid)]},
                    item, ["options"], normalized, 0, menu)
            self.assertEqual(caught.exception.code, "CASCADER_METADATA_CHANGED")
        invalid = deepcopy(proposed)
        invalid["dataSource"][0]["options"] = invalid["dataSource"][0].pop("children")
        self.refused(compile_proposal(context, property_ir(change("options", invalid))), "INVALID_CASCADER_OPTIONS")

    def test_cascader_replacement_and_default_clear_are_one_guarded_change(self):
        context = host()
        old_tree = [{"label": "原省", "value": "old", "code": 1, "children": [
            {"label": "原市", "value": "city", "code": 2}]}]
        field = context["currentSchema"]["fields"][0]
        field.update(componentName="CascaderSelect", props={
            "label": "城市", "name": "city", "multiple": False,
            "defaultValue": ["old", "city"], "options": {"dataSource": old_tree, "seed": 9},
        })
        context["nodePolicies"]["existing"] = policy("CascaderSelect")
        tree = [{"label": f"省{p}", "value": f"p{p}", "children": [
            {"label": f"市{p}{c}", "value": f"c{p}{c}"} for c in range(3)]} for p in range(3)]
        original = deepcopy(context)
        normalized = PROPOSAL.normalize_host_context(context)
        rules = PROPERTIES.get_component_rules("CascaderSelect")
        options_definition = PROPERTIES._definition(field, "options", normalized["capabilities"], normalized)
        self.assertEqual(options_definition["handlerId"], "structured-options.v2")
        self.assertEqual(options_definition["storageKeys"], ["options", "defaultValue"])
        self.assertIs(options_definition["clearsDefaultOnOptionsChange"], True)
        for replacement in (tree, [], [{**old_tree[0], "label": "改名省"}]):
            with self.subTest(replacement=replacement):
                action, = self.ready(compile_proposal(context, property_ir(change("options", {"dataSource": replacement}))))
                self.assertEqual(set(action["payload"]["value"]), {"dataSource"})
                if replacement == tree or not replacement:
                    self.assertEqual(action["payload"]["value"]["dataSource"], replacement)
                candidate = deepcopy(field)
                after = rules.after(field, "options", "set", {"value": action["payload"]["value"]}, options_definition)
                rules.simulate(candidate, "options", after)
                rules.simulate_transaction(candidate, "options", after, options_definition, [field], [candidate], normalized,
                                           {"fields": [candidate]})
                self.assertIsNone(candidate["props"]["defaultValue"])
                self.assertEqual(candidate["props"]["options"]["seed"], 9)
        self.assertEqual(context, original)
        for default in (None, [], ["old", "city"]):
            with self.subTest(default=default):
                source = deepcopy(field)
                source["props"]["defaultValue"] = default
                self.assertEqual(rules.snapshot(source, "options")["value"]["defaultValue"], default)
        missing = deepcopy(field)
        missing["props"].pop("defaultValue")
        self.assertNotIn("defaultValue", rules.snapshot(missing, "options")["value"])
        stale = deepcopy(context)
        stale["resolvedProperties"] = {"existing": {"options": {"stored": {
            "exists": True, "value": field["props"]["options"]}}}}
        self.refused(compile_proposal(stale, property_ir(change("options", {"dataSource": tree}))), "INVALID_RESOLVED_PROPERTY")
        with patch.dict(CONTRACT.DEFINITIONS[CONTRACT.COMPONENT_DEFINITIONS["CascaderSelect"]["options"]],
                        {"handlerId": "structured-options.v1"}):
            self.refused(compile_proposal(context, property_ir(change("options", {"dataSource": tree}))), "MISSING_COMPOUND_HANDLER")
        self.assertEqual(compile_proposal(context, property_ir(change("options", {"dataSource": old_tree})))["status"], "no_change")
        self.ready(compile_proposal(context, property_ir(change("options", {"dataSource": old_tree}), change("defaultValue", None))))
        for entries in ((change("options", {"dataSource": tree}), change("defaultValue", ["p0", "c00"])),
                        (change("defaultValue", ["old", "city"]), change("options", {"dataSource": tree}))):
            self.refused(compile_proposal(context, property_ir(*entries)))
        for lock in ("lockedProperties", "readOnlyProperties"):
            locked = deepcopy(context)
            locked["nodePolicies"]["existing"][lock] = ["defaultValue"]
            self.refused(compile_proposal(locked, property_ir(change("options", {"dataSource": tree}))), "PROPERTY_READ_ONLY")
        no_clear = restrict(deepcopy(context), capabilities={"components": {"CascaderSelect": {
            "properties": {"defaultValue": {"operations": ["set"]}}}}})
        self.refused(compile_proposal(no_clear, property_ir(change("options", {"dataSource": tree}))), "OPERATION_UNSUPPORTED")
        self.refused(compile_proposal(context, property_ir(change("options", operation="clear"))), "OPERATION_UNSUPPORTED")
        saved = deepcopy(context)
        saved["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-city"
        self.ready(compile_proposal(saved, property_ir(change("options", {"dataSource": [{**old_tree[0], "label": "改名省"}]}))))
        self.refused(compile_proposal(saved, property_ir(change("options", {"dataSource": tree}))))
        invalid = deepcopy(context)
        invalid["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = False
        self.refused(compile_proposal(invalid, property_ir(change("options", {"dataSource": tree}))), "FIELD_BINDING_UNKNOWN")
        for legacy in (old_tree, {"dataSource": old_tree}):
            legacy_context = deepcopy(context)
            legacy_context["currentSchema"]["fields"][0]["props"].update(options=None, customOption=legacy)
            for replacement in (old_tree, tree):
                self.refused(compile_proposal(legacy_context, property_ir(change("options", {"dataSource": replacement}))), "INVALID_SNAPSHOT")
        raw_array = deepcopy(context)
        raw_array["currentSchema"]["fields"][0]["props"]["options"] = deepcopy(old_tree)
        self.assertEqual(compile_proposal(raw_array, property_ir(change("options", {"dataSource": old_tree})))["status"], "no_change")
        for reference in ({"legacy": {"fieldId": "existing"}}, {"city": True},
                          {"defaultValue": "city"}, {"formula": "concat(city, 'suffix')"},
                          {"unknown": "__FORMULA__city + 'text'"}):
            referenced = deepcopy(context)
            referenced["currentSchema"]["props"] = reference
            self.refused(compile_proposal(referenced, property_ir(change("options", {"dataSource": tree}))), "CASCADER_REFERENCE_CHECK_REQUIRED")
        referenced = deepcopy(context)
        referenced["currentSchema"]["props"] = {"message": "city is text, not a reference"}
        self.ready(compile_proposal(referenced, property_ir(change("options", {"dataSource": tree}))))
        for non_destructive in ([{**old_tree[0], "disabled": True}], [*old_tree, {"label": "新省", "value": "new"}]):
            self.ready(compile_proposal(saved, property_ir(change("options", {"dataSource": non_destructive}))))
        leaf_to_branch = deepcopy(old_tree)
        leaf_to_branch[0]["children"][0]["children"] = [{"label": "新区", "value": "district"}]
        self.refused(compile_proposal(saved, property_ir(change("options", {"dataSource": leaf_to_branch}))), "SAVED_CASCADER_IDENTITY_LOCKED")
        no_default_access = deepcopy(context)
        no_default_access["nodePolicies"]["existing"]["allowedProperties"].remove("defaultValue")
        self.refused(compile_proposal(no_default_access, property_ir(change("options", {"dataSource": tree}))), "PROPERTY_READ_ONLY")
        self.assertEqual(compile_proposal(no_default_access, property_ir(change("options", {"dataSource": old_tree})))["status"], "no_change")
        formula = deepcopy(context)
        formula["currentSchema"]["fields"][0]["props"]["defaultValueConfig"] = "formula"
        self.refused(compile_proposal(formula, property_ir(change("options", {"dataSource": tree}))), "INTERFACE_CONFIGURATION_DEFERRED")
        late_reference = deepcopy(context)
        late_reference["currentSchema"]["fields"].append({"id": "note", "componentName": "Input",
            "props": {"label": "说明", "name": "note"}})
        late_reference["nodePolicies"]["note"] = policy("Input")
        self.refused(compile_proposal(late_reference, property_ir(change("options", {"dataSource": tree}),
            change("defaultValue", {"mode": "custom", "value": "city"}, node="note"))), "CASCADER_REFERENCE_CHECK_REQUIRED")
        scope = {"properties": [{"component_name": "CascaderSelect", "property": "options"}]}
        group_rules = load_compiler_module("property_generation").property_group_rules(scope)
        self.assertFalse(any("options使用非空补丁数组" in rule for rule in group_rules))

    def test_component_aliases_resolve_using_the_actual_node_type(self):
        cases = (
            ("Input", "控件尺寸", "size", "large"),
            ("NumberPicker", "每次增减量", "step", 2),
            ("SelectSingle", "下拉与输入框同宽", "popupMatchSelectWidth", True),
            ("Input", "说明展示方式", "descriptionDisplay", "text"),
            ("Input", "不能为空", "required", True),
            ("AssociateData", "单选模式", "multiple", False),
            ("AssociateDocument", "单选模式", "single", True),
        )
        for component, alias, prop, value in cases:
            with self.subTest(component=component, alias=alias):
                context = host()
                context["currentSchema"]["fields"][0].update(componentName=component, props={
                    "label": "测试字段", "name": "existing_name",
                    **({prop: not value} if isinstance(value, bool) else {}),
                })
                context["nodePolicies"]["existing"] = policy(component)
                action, = self.ready(compile_proposal(context, property_ir(change(alias, value))))
                self.assertEqual(action["payload"]["property"], prop)
                self.assertEqual(action["payload"]["value"], value)

    def test_verified_digest_binds_all_four_modes_and_rule_reference(self):
        self.assertEqual(set(BASELINE.CAPABILITY_PROFILES), {"pc/flow", "pc/grid", "mobile/flow", "mobile/grid"})
        binding = {"profileVersion": "designer-capabilities.v1", "propertyRulesRef": BASELINE.PROPERTY_RULES_REF,
                   "modes": BASELINE.CAPABILITY_PROFILES}
        canonical = json.dumps(binding, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        self.assertEqual(BASELINE.PROFILE_REF, "sha256:" + hashlib.sha256(canonical).hexdigest())
        self.assertEqual(BASELINE.PROPERTY_RULES_REF, CONTRACT.RULESET_REF)
        changed = deepcopy(binding)
        changed["modes"]["mobile/grid"]["capabilities"]["propertyEditing"]["enabled"] = True
        tampered = json.dumps(changed, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        self.assertNotEqual(BASELINE.PROFILE_REF, "sha256:" + hashlib.sha256(tampered).hexdigest())

    def test_normalization_selects_the_entire_real_mode_baseline(self):
        for mode, baseline in BASELINE.CAPABILITY_PROFILES.items():
            with self.subTest(mode=mode):
                normalized = PROPOSAL.normalize_host_context(host(*mode.split("/")))
                self.assertEqual(normalized["capabilities"], baseline["capabilities"])
                self.assertEqual(normalized["supportedActionVersions"], baseline["supportedActionVersions"])
                self.assertEqual(normalized["supportedProposalVersions"], baseline["supportedProposalVersions"])
                self.assertEqual(len(normalized["capabilities"]["components"]), 37)
                self.assertNotIn("nodePolicies", normalized["capabilities"])

    def test_synced_host_definitions_remove_only_choice_saved_locks(self):
        context = PROPOSAL.normalize_host_context(host())
        components = context["capabilities"]["components"]
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for prop in ("options", "enableColor", "relatedParentField"):
                with self.subTest(component=component, prop=prop):
                    definition = CONTRACT.execution_definition(component, prop,
                        components[component]["properties"][prop], context["capabilities"]["propertyRules"])
                    self.assertFalse(definition.get("savedLock", False), definition)
                    self.assertFalse(definition.get("lockAfterSave", False), definition)
        for component, prop in (("NumberPicker", "precision"), ("DatePicker", "format"),
                                ("PersonSelect", "multiple")):
            with self.subTest(component=component, prop=prop):
                definition = CONTRACT.execution_definition(component, prop,
                    components[component]["properties"][prop], context["capabilities"]["propertyRules"])
                self.assertTrue(definition["savedLock"], definition)

    def test_pre_fix_profile_reference_requires_coordinated_host_upgrade(self):
        for ref in (
            "sha256:64a3811a150756e92acd02227d2f44837718179414a269c10403d2a553ea3bed",
            "sha256:12bc8559ba41bb561e7610a66511958b840b7eabf4f76b0b79dff1bda6483742",
        ):
            with self.subTest(profileRef=ref):
                context = host()
                context["capabilities"]["profileRef"] = ref
                self.refused(compile_proposal(context), "CAPABILITY_PROFILE_MISMATCH")

    def test_model_view_exposes_effective_saved_editability(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            context = saved_dropdown_context(component)
            visible = MODEL.model_host_context(context, {
                "components": [component],
                "properties": [{"component_name": component, "property": prop}
                               for prop in ("options", "enableColor", "relatedParentField")],
                "node_ids": ["existing"],
            })
            properties = visible["capabilities"]["components"][component]["properties"]
            for prop in ("options", "enableColor", "relatedParentField"):
                with self.subTest(component=component, prop=prop):
                    self.assertFalse(properties[prop]["savedLock"])
                    self.assertTrue(properties[prop]["editableAfterSave"])

        context = host()
        context["currentSchema"]["fields"][0].update(componentName="NumberPicker", saved=True)
        context["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-number"
        context["nodePolicies"]["existing"] = policy("NumberPicker") | {"saved": True}
        visible = MODEL.model_host_context(context, {
            "components": ["NumberPicker"],
            "properties": [{"component_name": "NumberPicker", "property": "precision"}],
            "node_ids": ["existing"],
        })
        self.assertTrue(visible["capabilities"]["components"]["NumberPicker"]["properties"]["precision"]["savedLock"])
        self.assertFalse(visible["capabilities"]["components"]["NumberPicker"]["properties"]["precision"]["editableAfterSave"])

    def test_model_view_keeps_local_saved_lock_without_host_saved_lock(self):
        context = PROPOSAL.normalize_host_context(host())
        metadata = context["capabilities"]["components"]["NumberPicker"]
        definition = CONTRACT.execution_definition("NumberPicker", "precision",
            metadata["properties"]["precision"], context["capabilities"]["propertyRules"])
        definition["savedLock"] = False
        with patch.object(MODEL, "execution_definition", return_value=definition):
            visible = MODEL._property_view("NumberPicker", "precision", metadata, context)
        self.assertTrue(visible["savedLock"])
        self.assertFalse(visible["editableAfterSave"])

    def test_reference_only_wire_supports_create_raw_and_semantic_requests(self):
        context = host()
        self.assertEqual(set(context["capabilities"]), {"contextVersion", "profileRef"})
        for ir in (field_ir(), raw_ir(), property_ir()):
            with self.subTest(capability=ir["plan_items"][1]["capability"]):
                self.ready(compile_proposal(context, ir))
        direct = self.ready(compile_property(context))[0]
        self.assertEqual(direct["preconditions"]["before"], {"exists": True, "value": "原姓名"})

    def test_current_designer_student_form_passes_reference_only_authorization(self):
        """复现真实设计器引用下姓名、性别和兴趣的完整新建提案。"""
        context = host()
        # 固定本次设计器真实导出的引用，避免随包内旧快照一起回退而掩盖失配。
        context["capabilities"]["profileRef"] = "sha256:f12a9a9f381ab81bb33683c33aea1da1663506d159acceb3064aa43d07577b36"
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        context["nodePolicies"] = {}
        context.pop("selection")
        fields = [
            {"client_ref": "student_name", "component_name": "Input", "label": "姓名", "name": "student_name"},
            {"client_ref": "gender", "component_name": "Radio.Group", "label": "性别", "name": "gender",
             "options": [{"label": "男", "value": "男"}, {"label": "女", "value": "女"}]},
            {"client_ref": "hobbies", "component_name": "CheckboxGroup", "label": "兴趣", "name": "hobbies",
             "options": [{"label": "阅读", "value": "阅读"}, {"label": "运动", "value": "运动"}]},
        ]
        ir = {"plan_items": [
            begin("form_fields", mode="replace_empty_form", request_intent="form_creation"),
            *({"capability": "form.field.define", "slots": field} for field in fields),
        ]}
        before = deepcopy(context)
        actions = self.ready(compile_proposal(context, ir))
        self.assertEqual([action["action"] for action in actions], ["form.add_component"] * 3)
        self.assertEqual([action["payload"]["props"]["label"] for action in actions], ["姓名", "性别", "兴趣"])
        for action, field in zip(actions[1:], fields[1:]):
            self.assertEqual(action["payload"]["props"]["options"], [
                {**option, "value": str(index)} for index, option in enumerate(field["options"], 1)])
        self.assertEqual(context, before)

    def test_real_profile_authorizes_creation_properties_and_keeps_restrictions(self):
        """真实基线必须支持新增语义属性，收窄协议或版本后仍整批拒绝。"""
        for mode, version in (("append", "form_change_actions.v2"), ("replace_empty_form", "1.1")):
            with self.subTest(mode=mode):
                context = host()
                if mode == "replace_empty_form":
                    context["currentSchema"]["fields"] = []
                    context["canvas"]["isBlank"] = True
                ir = field_ir(mode=mode)
                ir["plan_items"][1]["slots"].update(
                    component_name="Input.TextArea", properties={"rows": 5, "description": "填写兴趣说明"})
                result = compile_proposal(context, ir)
                actions = self.ready(result)
                self.assertEqual(result["actionVersion"], version)
                self.assertEqual(len(actions), 1)
                self.assertEqual(actions[0]["payload"]["props"]["rows"], 5)
                self.assertEqual(actions[0]["payload"]["props"]["description"], "填写兴趣说明")
                disabled = restrict(deepcopy(context), {"componentCreation": {"atomic": False}})
                self.refused(compile_proposal(disabled, ir))
                old_versions = restrict(deepcopy(context), supportedActionVersions={
                    "form.add_component": ["1.0", "form_change_actions.v1"]})
                self.refused(compile_proposal(old_versions, ir))

    def test_real_profile_replacement_keeps_node_permission_and_persistence_gates(self):
        """快照同步授予转换协议，但不能替代节点许可或绕过已保存身份。"""
        context = host()
        context["nodePolicies"]["existing"].update(canConvert=True, bindingState="temporary")
        ir = raw_ir("form.convert_component", {
            "nodeId": "existing", "componentName": "Input.TextArea", "props": {"rows": 5}})
        before = deepcopy(context)
        actions = self.ready(compile_proposal(context, ir))
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["action"], "form.convert_component")
        self.assertEqual(actions[0]["payload"]["props"]["rows"], 5)
        self.assertEqual(actions[0]["payload"]["props"]["label"], "原姓名")
        self.assertEqual(context, before)
        denied = deepcopy(context)
        denied["nodePolicies"]["existing"]["canConvert"] = False
        self.refused(compile_proposal(denied, ir))
        persisted = deepcopy(context)
        persisted["currentSchema"]["fields"][0]["props"]["sourceFieldId"] = "stored-student-name"
        self.refused(compile_proposal(persisted, ir), "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN")

    def test_description_display_editing_is_independent_of_form_mode_and_saved_state(self):
        components = BASELINE.CAPABILITY_PROFILES["pc/flow"]["capabilities"]["components"]
        for component, metadata in components.items():
            if "descriptionDisplay" not in metadata.get("properties", {}):
                continue
            for form_mode in ("text", "icon"):
                for operation, value in (("set", "text"), ("set", "icon"), ("reset", None)):
                    with self.subTest(component=component, form_mode=form_mode, operation=operation, value=value):
                        context = host()
                        context["currentSchema"]["props"] = {"extraType": form_mode, "keep": "unchanged"}
                        node = context["currentSchema"]["fields"][0]
                        node.update(componentName=component, saved=True)
                        previous = "icon" if value == "text" else "text"
                        node["props"].update(sourceFieldId="stored-field", disabledName=True, extraType=previous)
                        context["nodePolicies"]["existing"] = {**policy(component), "saved": True, "disabledName": True}
                        before = deepcopy(context)
                        actions = self.ready(compile_proposal(context, property_ir(
                            change("描述显示方式", value, operation=operation))))
                        self.assertEqual(len(actions), 1)
                        self.assertEqual(actions[0]["payload"]["property"], "descriptionDisplay")
                        self.assertEqual(actions[0]["preconditions"]["before"], {"exists": True, "value": previous})
                        if operation == "set":
                            self.assertEqual(actions[0]["payload"]["value"], value)
                        else:
                            self.assertNotIn("value", actions[0]["payload"])
                        self.assertEqual(context, before)
        context = host()
        context["currentSchema"]["props"] = {"extraType": "icon"}
        context["nodePolicies"]["existing"]["readOnlyProperties"] = ["descriptionDisplay"]
        self.refused(compile_proposal(context, property_ir(change("descriptionDisplay", "text"))), "PROPERTY_READ_ONLY")
        context["nodePolicies"]["existing"].pop("readOnlyProperties")
        self.refused(compile_proposal(context, property_ir(change("descriptionDisplay", "unknown"))), "INVALID_VALUE")

    def test_description_display_creation_does_not_require_changing_form_mode(self):
        for component in ("Input", "Input.TextArea", "NumberPicker"):
            for form_mode in ("text", "icon"):
                for value in ("text", "icon"):
                    with self.subTest(component=component, form_mode=form_mode, value=value):
                        context = host()
                        context["currentSchema"]["props"] = {"extraType": form_mode}
                        before = deepcopy(context)
                        ir = field_ir()
                        ir["plan_items"][1]["slots"].update(component_name=component,
                            properties={"descriptionDisplay": value})
                        actions = self.ready(compile_proposal(context, ir))
                        self.assertEqual(len(actions), 1)
                        self.assertEqual(actions[0]["action"], "form.add_component")
                        self.assertEqual(actions[0]["payload"]["props"]["descriptionDisplay"], value)
                        self.assertEqual(context, before)

    def test_expanded_verified_profile_schema_uses_bounded_metadata_budget(self):
        """已解析创建 Schema 可超过网络预算，但不跳过整个能力对象的校验。"""
        context = host()
        baseline = deepcopy(BASELINE.CAPABILITY_PROFILES["pc/flow"])
        nested_metadata = {"type": "string"}
        for _ in range(31):
            nested_metadata = {"type": "array", "items": nested_metadata}
        baseline["capabilities"]["components"]["SelectSingle"]["create"] = {
            "writableProps": [], "properties": {"verifiedStaticMetadata": {"valueSchema": nested_metadata}},
        }
        with patch.dict(BASELINE.CAPABILITY_PROFILES, {"pc/flow": baseline}):
            result = compile_proposal(context)
        self.ready(result)

    def test_saved_choice_options_and_color_use_production_profile(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for state in ("persisted", "unbound", "invalid"):
                with self.subTest(component=component, state=state):
                    context = saved_dropdown_context(component)
                    field = context["currentSchema"]["fields"][0]
                    node_policy = context["nodePolicies"]["existing"]
                    field["saved"] = node_policy["saved"] = node_policy["disabledName"] = state != "persisted"
                    if state == "unbound":
                        field["props"].pop("sourceFieldId")
                    elif state == "invalid":
                        field["props"]["sourceFieldId"] = []
                    before = deepcopy(context)
                    patches = [{"primaryKey": "pk-a", "label": "新甲", "color": "#abcdef"}]
                    actions = self.ready(compile_proposal(context, property_ir(
                        change("自定义选项", patches), change("颜色", True))))
                    self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
                    rules = load_compiler_module("components").get_component_rules(component)
                    candidate = deepcopy(field)
                    for action in actions:
                        payload = action["payload"]
                        rules.simulate(candidate, payload["property"], {"exists": True, "value": payload["value"]})
                    expected = deepcopy(field["props"]["options"])
                    expected["dataSource"][0].update(label="新甲", color="#abcdef")
                    expected["isColor"] = True
                    self.assertEqual(candidate["props"]["options"], expected)
                    self.assertTrue(candidate["props"]["enableColor"])
                    expected_default = ["1"] if component in ("SelectMulti", "CheckboxGroup") else "1"
                    self.assertEqual(candidate["props"]["defaultValue"], expected_default)
                    self.assertEqual(context, before)
                    context["currentSchema"]["fields"][0] = candidate
                    normalized = PROPOSAL.normalize_host_context(context)
                    caps = normalized["capabilities"]
                    definition = CONTRACT.execution_definition(component, "enableColor",
                        caps["components"][component]["properties"]["enableColor"], caps["propertyRules"])
                    for operation in ("set", "clear", "reset"):
                        disabled = deepcopy(candidate)
                        action = self.ready(compile_proposal(context, property_ir(
                            change("颜色", False, operation=operation))))[0]
                        after = rules.after(disabled, "enableColor", operation,
                            {"value": action["payload"]["value"]} if operation == "set" else {}, definition)
                        rules.simulate(disabled, "enableColor", after)
                        self.assertFalse(disabled["props"]["options"]["isColor"])
                        self.assertFalse(disabled["props"]["enableColor"])
                        self.assertTrue(all(item["color"] is None for item in disabled["props"]["options"]["dataSource"]))

    def test_radio_option_colors_normalize_without_relaxing_compiler_guards(self):
        context = saved_dropdown_context("Radio.Group")
        before = deepcopy(context)
        patches = [{"primaryKey": "pk-a", "color": "红色"}, {"primaryKey": "pk-b", "color": "浅蓝色"}]
        actions = self.ready(compile_proposal(context, property_ir(change("options", patches), change("enableColor", True))))
        self.assertEqual(actions[0]["payload"]["value"], [
            {"primaryKey": "pk-a", "color": "#FF0000"}, {"primaryKey": "pk-b", "color": "#ADD8E6"}])
        self.assertEqual(actions[1]["dependsOn"], [actions[0]["actionId"]])
        self.assertEqual(context, before)
        for color in ("#abc", "#aBcDeF", "#11223344"):
            action = self.ready(compile_proposal(context, property_ir(
                change("options", [{"primaryKey": "pk-a", "color": color}]))))[0]
            self.assertEqual(action["payload"]["value"][0]["color"], color)
        for color in ("比较喜庆的颜色", "#xyzxyz", "#12345", "", None):
            result = compile_proposal(context, property_ir(change("options", [{"primaryKey": "pk-a", "color": color}])))
            self.assertNotEqual(result["status"], "ready", result)
            self.assertNotIn("actions", result)
        unselected = change("options", patches)
        unselected["slots"]["selected"] = False
        result = compile_proposal(context, property_ir(unselected, change("enableColor", True)))
        self.assertNotEqual(result["status"], "ready", result)
        self.assertNotIn("actions", result)
        for prop in ("options", "enableColor"):
            locked = deepcopy(context)
            locked["nodePolicies"]["existing"]["lockedProperties"] = [prop]
            self.refused(compile_proposal(locked, property_ir(change("options", patches), change("enableColor", True))), "PROPERTY_READ_ONLY")
        context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"][0]["value"] = "legacy"
        self.refused(compile_proposal(context, property_ir(change("options", patches))), "SAVED_OPTION_VALUE_LOCKED")

    def test_saved_parent_relation_uses_production_profile(self):
        relation = {"parentFieldName": "parent_choice", "parentFieldLabel": "父选择",
                    "parentComponentId": "parent",
                    "relations": [{"parentOptionValue": "parent-a", "parentOptionLabel": "父甲",
                                   "childOptionValues": ["1"]}]}
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for state in ("persisted", "unbound", "invalid"):
                with self.subTest(component=component, state=state):
                    context = saved_dropdown_context(component)
                    field = context["currentSchema"]["fields"][0]
                    node_policy = context["nodePolicies"]["existing"]
                    field["saved"] = node_policy["saved"] = node_policy["disabledName"] = state != "persisted"
                    if state == "unbound":
                        field["props"].pop("sourceFieldId")
                    elif state == "invalid":
                        field["props"]["sourceFieldId"] = []
                    parent = deepcopy(field)
                    parent.update(id="parent", saved=False)
                    parent["props"].pop("sourceFieldId", None)
                    parent["props"].update(name="parent_choice", label="父选择",
                        options={"dataSource": [
                            {"primaryKey": "parent-pk-a", "value": "parent-a", "label": "父甲", "disabled": False, "activeKey": False, "color": "#112233"},
                            {"primaryKey": "parent-pk-b", "value": "parent-b", "label": "父乙", "disabled": False, "activeKey": False, "color": "#445566"}],
                            "isColor": False, "nextValueSeed": 9})
                    context["currentSchema"]["fields"].append(parent)
                    context["nodePolicies"]["parent"] = policy(component)
                    actions = self.ready(compile_proposal(context, property_ir(
                        change("关联父字段", relation))))
                    self.assertEqual(actions[0]["payload"]["property"], "relatedParentField")
                    field["props"]["options"]["relatedParentField"] = deepcopy(relation)
                    for operation in ("clear", "reset"):
                        cleared = self.ready(compile_proposal(context, property_ir(
                            change("关联父字段", operation=operation))))
                        self.assertEqual(cleared[0]["payload"]["operation"], operation)

    def test_choice_numeric_migration_uses_only_props_source_field_id(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for state, source_field_id in (("persisted", "stored-choice"), ("absent", None),
                                          ("blank", " "), ("zero", 0), ("invalid", [])):
                with self.subTest(component=component, state=state):
                    context = saved_dropdown_context(component)
                    field = context["currentSchema"]["fields"][0]
                    node_policy = context["nodePolicies"]["existing"]
                    field["saved"] = node_policy["saved"] = node_policy["disabledName"] = state not in ("persisted", "invalid")
                    if state == "absent":
                        field["props"].pop("sourceFieldId")
                    else:
                        field["props"]["sourceFieldId"] = source_field_id
                    field["props"]["options"]["dataSource"][0]["value"] = "legacy"
                    multiple = component in ("SelectMulti", "CheckboxGroup")
                    field["props"]["defaultValue"] = ["legacy"] if multiple else "legacy"
                    before = deepcopy(context)
                    result = compile_proposal(context, property_ir(
                        change("options", [{"primaryKey": "pk-a", "label": "新甲"}])))
                    if state in ("persisted", "invalid"):
                        self.refused(result, "SAVED_OPTION_VALUE_LOCKED")
                    else:
                        actions = self.ready(result)
                        self.assertEqual(actions[0]["payload"]["value"],
                                         [{"primaryKey": "pk-a", "label": "新甲", "value": "9"}])
                        rules = load_compiler_module("components").get_component_rules(component)
                        candidate = deepcopy(field)
                        rules.simulate(candidate, "options", {"exists": True, "value": actions[0]["payload"]["value"]})
                        self.assertEqual(candidate["props"]["defaultValue"], ["9"] if multiple else "9")
                    self.assertEqual(context, before)

    def test_saved_choice_properties_retain_explicit_locks_and_authorization(self):
        for component in ("SelectSingle", "SelectMulti", "Radio.Group", "CheckboxGroup"):
            for prop, value in (("options", [{"primaryKey": "pk-a", "label": "新甲"}]), ("enableColor", True)):
                with self.subTest(component=component, prop=prop):
                    for lock in ("lockedProperties", "readOnlyProperties"):
                        context = saved_dropdown_context(component)
                        context["nodePolicies"]["existing"][lock] = [prop]
                        self.refused(compile_proposal(context, property_ir(change(prop, value))), "PROPERTY_READ_ONLY")
                    context = saved_dropdown_context(component)
                    context["nodePolicies"]["existing"].pop("saved")
                    context["nodePolicies"]["existing"].pop("disabledName")
                    self.ready(compile_proposal(context, property_ir(change(prop, value))))
                    for key in ("canModify", "allowedProperties"):
                        missing_permission = deepcopy(context)
                        missing_permission["nodePolicies"]["existing"].pop(key)
                        self.refused(compile_proposal(missing_permission, property_ir(change(prop, value))), "MISSING_NODE_POLICY")
                    context["nodePolicies"]["existing"]["canModify"] = False
                    self.refused(compile_proposal(context, property_ir(change(prop, value))), "NODE_READ_ONLY")
                    context = saved_dropdown_context(component)
                    restrict(context, {"components": {component: {"properties": {prop: None}}}})
                    self.refused(compile_proposal(context, property_ir(change(prop, value))), "UNSUPPORTED_PROPERTY")
                    self.ready(compile_proposal(saved_dropdown_context(component), property_ir(change(prop, value))))
        context = saved_dropdown_context()
        malformed = [{"primaryKey": "pk-a", "value": "changed"}]
        self.refused(compile_proposal(context, property_ir(change("options", malformed))), "INVALID_VALUE")
        for patch in ([{"primaryKey": "unknown", "label": "未知"}],
                      [{"primaryKey": "pk-a", "disabled": True}]):
            result = compile_proposal(context, property_ir(change("options", patch)))
            self.refused(result)
        self.refused(compile_proposal(context, raw_ir("form.update_component_options", {
            "nodeId": "existing", "options": [{"label": "替换", "value": "replacement"}],
        })), "SAVED_PROPERTY_LOCKED")
        self.refused(compile_proposal(context, raw_ir("form.update_component", {
            "nodeId": "existing", "changes": {"options": {"dataSource": []}},
        })), "SAVED_PROPERTY_LOCKED")
        context["currentSchema"]["fields"][0]["props"]["options"]["dataSource"][0].pop("color")
        result = compile_proposal(context, property_ir(change("enableColor", True)))
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertEqual(result["diagnostics"][0]["code"], "OPTION_COLORS_REQUIRED")
        patch = change("options", [{"primaryKey": "pk-a", "color": "#abcdef"}])
        patch["slots"]["selected"] = False
        result = compile_proposal(context, property_ir(patch, change("enableColor", True)))
        self.assertEqual(result["status"], "needs_clarification", result)
        self.assertEqual(result["diagnostics"][0]["code"], "SELECTION_DEPENDENCY")

    def test_complete_select_single_batch_uses_real_target_and_option_identities(self):
        context = host()
        context["currentSchema"]["props"] = {"extraType": "icon"}
        field = context["currentSchema"]["fields"][0]
        field.update(componentName="SelectSingle", id="target-select", saved=True)
        field["props"].update({
            "sourceFieldId": "stored-target-select",
            "label": "测试下拉单选", "enableCustomTitle": False, "customTitle": "",
            "extra": "", "extraType": "icon", "required": False, "requiredMessage": "",
            "edit": True, "display": True, "disableManualEdit": False, "hideTitle": False,
            "readOnlyDisplay": False, "textAlign": "left", "labelPosition": "top", "size": "middle",
            "allowClear": False, "popupMatchSelectWidth": False, "showSearch": False,
            "options": {"isColor": False, "unknown": {"keep": True}, "dataSource": [
                {"primaryKey": "option-ordinary", "value": "1", "label": "普通",
                 "disabled": False, "activeKey": False, "custom": "keep-a"},
                {"primaryKey": "option-urgent", "value": "2", "label": "加急",
                 "disabled": True, "activeKey": False, "custom": "keep-b"},
            ]},
        })
        context["currentSchema"]["fields"].append({
            "id": "scene-select", "componentName": "SelectSingle", "saved": False,
            "props": {"name": "scene", "label": "测试审批场景", "options": {"dataSource": [
                {"primaryKey": "scene-daily", "value": "business-daily", "label": "日常"},
                {"primaryKey": "scene-special", "value": "business-special", "label": "专项"},
            ]}},
        })
        context["selection"] = {"nodeId": "scene-select"}
        context["nodePolicies"] = {
            "target-select": {**policy("SelectSingle"), "saved": True}, "scene-select": policy("SelectSingle"),
        }
        options = field["props"]["options"]["dataSource"]
        patches = [
            {"primaryKey": options[0]["primaryKey"], "label": "普通审批", "disabled": False, "color": "#1677FF"},
            {"primaryKey": options[1]["primaryKey"], "label": "加急审批", "disabled": False, "color": "#52C41A"},
        ]
        updates = [
            ("label", "审批类型"), ("enableCustomTitle", True), ("customTitle", "请选择审批类型"),
            ("description", "请选择一项审批类型。"), ("descriptionDisplay", "text"),
            ("required", True), ("requiredMessage", "请选择审批类型"), ("display", True),
            ("edit", True), ("disableManualEdit", False), ("titleHidden", False),
            ("readOnlyDisplay", True), ("titleAlign", "right"), ("titlePosition", "left"),
            ("size", "large"), ("placeholder", "请选择一项审批类型"), ("allowClear", True),
            ("popupMatchSelectWidth", True), ("showSearch", True), ("options", patches),
            ("defaultValue", "1"), ("enableColor", True),
        ]
        items = [change(prop, value, node="target-select") for prop, value in updates]
        proposal = compile_proposal(context, property_ir(*items))
        actions = self.ready(proposal)
        self.assertEqual(len(actions), len(updates), proposal)
        self.assertEqual({action["payload"]["nodeId"] for action in actions}, {"target-select"})
        by_property = {action["payload"]["property"]: action for action in actions}
        self.assertEqual(by_property["options"]["payload"]["value"], patches)
        self.assertEqual(by_property["defaultValue"]["payload"]["value"], "1")
        self.assertEqual(by_property["options"]["preconditions"]["before"]["value"], field["props"]["options"])
        for prop in ("defaultValue", "enableColor"):
            self.assertIn(by_property["options"]["actionId"], by_property[prop]["dependsOn"])
        rules = load_compiler_module("components").get_component_rules("SelectSingle")
        candidate = deepcopy(field)
        for action in actions:
            payload = action["payload"]
            rules.simulate(candidate, payload["property"], {"exists": True, "value": payload["value"]})
        result_options = candidate["props"]["options"]
        result_items = result_options["dataSource"]
        self.assertEqual(result_options["unknown"], {"keep": True})
        self.assertEqual([item["primaryKey"] for item in result_items], ["option-ordinary", "option-urgent"])
        self.assertEqual([item["value"] for item in result_items], ["1", "2"])
        self.assertEqual([item["custom"] for item in result_items], ["keep-a", "keep-b"])
        self.assertEqual([item["label"] for item in result_items], ["普通审批", "加急审批"])
        self.assertEqual([item["color"] for item in result_items], ["#1677FF", "#52C41A"])
        self.assertEqual([item["activeKey"] for item in result_items], [True, False])
        self.assertEqual([item["disabled"] for item in result_items], [False, False])
        self.assertTrue(result_options["isColor"])

    def test_normalization_preserves_profile_mismatch_without_granting_missing_capabilities(self):
        context = host()
        context["capabilities"]["profileRef"] = "sha256:unknown"
        normalized = PROPOSAL.normalize_host_context(context)
        self.assertEqual(normalized["capabilities"].diagnostic[0], "CAPABILITY_PROFILE_MISMATCH")
        self.assertEqual(PROPOSAL._supported_actions(normalized), set())
        context["capabilities"].pop("profileRef")
        normalized = PROPOSAL.normalize_host_context(context)
        self.assertEqual(normalized["capabilities"].diagnostic[0], "CAPABILITY_PROFILE_MISMATCH")
        self.assertEqual(PROPOSAL._supported_actions(normalized), set())
        context.pop("capabilities")
        normalized = PROPOSAL.normalize_host_context(context)
        self.assertEqual(normalized["capabilities"], {})
        self.assertEqual(PROPOSAL._supported_actions(normalized), set())

    def test_missing_mismatched_or_malformed_reference_never_grants_actions(self):
        for reference in (None, "", "sha256:unknown", BASELINE.PROFILE_REF.upper(),
                          BASELINE.PROFILE_REF[:-1] + ("0" if BASELINE.PROFILE_REF[-1] != "0" else "1"),
                          {"profileRef": BASELINE.PROFILE_REF}):
            with self.subTest(reference=reference):
                context = host()
                if reference is None:
                    context["capabilities"].pop("profileRef")
                else:
                    context["capabilities"]["profileRef"] = reference
                self.refused(compile_proposal(context), "CAPABILITY_PROFILE_MISMATCH")
                self.refused(compile_property(context), "CAPABILITY_PROFILE_MISMATCH")

    def test_old_versions_full_catalogs_and_unknown_wire_keys_are_rejected(self):
        mutations = [{"contextVersion": "form_context.v1"}, {"contextVersion": None},
                     {"components": {}}, {"propertyRules": {}}, {"handlers": []},
                     {"propertyCatalog": {}}, {"supportedActionVersions": []},
                     {"profileVersion": "designer-capabilities.v1"}]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                context = host()
                context["capabilities"].update(mutation)
                self.refused(compile_proposal(context), "CONTEXT_CONTRACT_UNSUPPORTED")
        context = host()
        context["capabilities"] = deepcopy(BASELINE.CAPABILITY_PROFILES["pc/flow"]["capabilities"])
        self.refused(compile_proposal(context), "CONTEXT_CONTRACT_UNSUPPORTED")

    def test_no_profile_or_empty_capabilities_cannot_fall_back_to_local_authority(self):
        for value in (None, {}, [], "form_context.v2"):
            with self.subTest(capabilities=value):
                context = host()
                context["capabilities"] = value
                self.refused(compile_proposal(context, field_ir()))
                self.refused(compile_property(context))

    def test_top_level_static_overrides_are_rejected_not_silently_ignored(self):
        overrides = {"supportedActionVersions": {}, "supportedProposalVersions": [],
                     "fieldNameRules": {}, "optionRules": {}, "components": {},
                     "propertyRules": {}, "handlers": [], "propertyCatalog": {}}
        for key, value in overrides.items():
            with self.subTest(key=key):
                context = host()
                context[key] = value
                self.refused(compile_proposal(context), "CONTEXT_CONTRACT_UNSUPPORTED")

    def test_full_snapshot_marker_is_mandatory_for_every_compiler_path(self):
        for scope in (None, "", "selected", "partial", "FULL", False):
            with self.subTest(scope=scope):
                context = host()
                if scope is None:
                    context.pop("snapshotScope")
                else:
                    context["snapshotScope"] = scope
                for ir in (property_ir(), field_ir(), raw_ir()):
                    self.refused(compile_proposal(context, ir), "FULL_SNAPSHOT_REQUIRED")
                self.refused(compile_property(context), "FULL_SNAPSHOT_REQUIRED")

    def test_full_snapshot_requires_explicit_current_fields_even_for_empty_canvas(self):
        for schema in (None, {}, {"fields": None}, {"fields": {}}, {"fields": "[]"}):
            with self.subTest(schema=schema):
                context = host()
                context["canvas"]["isBlank"] = True
                context["currentSchema"] = schema
                self.refused(compile_proposal(context), "FULL_SNAPSHOT_REQUIRED")
        context = host()
        context["currentSchema"] = {"fields": []}
        context["canvas"]["isBlank"] = True
        self.ready(compile_proposal(context, field_ir(mode="replace_empty_form")))

    def test_sparse_omissions_and_empty_restrictions_inherit_without_erasing_grants(self):
        baseline = PROPOSAL.normalize_host_context(host())
        for restrictions in ({}, {"capabilities": {}}, {"capabilities": {"components": {"Input": {}}}},
                             {"supportedActionVersions": {}}):
            with self.subTest(restrictions=restrictions):
                context = host()
                context["capabilities"]["restrictions"] = restrictions
                self.assertEqual(PROPOSAL.normalize_host_context(context), baseline)
                self.ready(compile_proposal(context))

    def test_resolving_and_compiling_leave_wire_and_packaged_baseline_detached(self):
        context = host()
        before, baseline = deepcopy(context), deepcopy(BASELINE.CAPABILITY_PROFILES)
        normalized = PROPOSAL.normalize_host_context(context)
        normalized["currentSchema"]["fields"][0]["props"]["label"] = "只改副本"
        normalized["nodePolicies"]["existing"]["allowedProperties"].clear()
        normalized["capabilities"]["components"]["Input"]["properties"].clear()
        self.assertEqual(context, before)
        self.assertEqual(BASELINE.CAPABILITY_PROFILES, baseline)
        first = compile_proposal(context)
        self.assertEqual(first, compile_proposal(context))
        first["actions"][0]["preconditions"]["before"]["value"] = "只改提案"
        self.assertEqual(context, before)
        self.assertEqual(BASELINE.CAPABILITY_PROFILES, baseline)
        self.assertEqual(compile_proposal(context)["actions"][0]["preconditions"]["before"]["value"], "原姓名")

    def test_repeat_normalization_preserves_versions_and_compiler_results(self):
        context = host()
        once = PROPOSAL.normalize_host_context(context)
        twice = PROPOSAL.normalize_host_context(once)
        self.assertEqual(twice, once)
        self.assertEqual(PROPOSAL.normalize_host_context(twice), once)
        self.assertEqual(compile_proposal(once), compile_proposal(context))
        self.assertEqual(compile_property(once), compile_property(context))

    def test_json_roundtrip_of_expanded_internal_capabilities_cannot_forge_authority(self):
        normalized = PROPOSAL.normalize_host_context(host())
        forged = json.loads(json.dumps(normalized, ensure_ascii=False))
        self.assertIs(type(forged["capabilities"]), dict)
        self.refused(compile_proposal(forged), "CONTEXT_CONTRACT_UNSUPPORTED")
        # 展开的新建树形 Schema 不再具有包内类型标记，先被网络 JSON 预算拒绝。
        direct = compile_property(forged)
        self.refused(direct, "INVALID_INPUT")
        self.assertEqual(direct["diagnostics"][0]["reason"], "max_depth_exceeded")
        self.assertEqual(direct["diagnostics"][0]["limit"], 30)
        forged["capabilities"].update(contextVersion="form_context.v2", profileRef=BASELINE.PROFILE_REF)
        self.refused(compile_proposal(forged), "CONTEXT_CONTRACT_UNSUPPORTED")
        self.refused(compile_property(forged), "INVALID_INPUT")

    def test_resolved_creation_schemas_do_not_expand_business_or_metadata_limits(self):
        """内部树形 Schema 可有界展开，其他数据及非法元数据仍拒绝。"""
        def nested(depth):
            value = {}
            for _ in range(depth):
                value = {"children": value}
            return value

        for location in ("snapshot", "request", "default", "schema-depth", "schema-key", "schema-number"):
            with self.subTest(location=location):
                context = PROPOSAL.normalize_host_context(host())
                ir = property_ir()
                definition = context["capabilities"]["components"]["Input"]["create"]["properties"]["description"]
                if location == "snapshot":
                    context["currentSchema"]["fields"][0]["props"]["opaque"] = nested(31)
                elif location == "request":
                    ir["plan_items"][1]["slots"]["value"] = nested(31)
                elif location == "default":
                    definition["defaultValue"] = nested(31)
                elif location == "schema-depth":
                    definition["valueSchema"] = nested(97)
                elif location == "schema-key":
                    definition["valueSchema"] = {"__proto__": {}}
                else:
                    definition["valueSchema"] = {"maximum": float("inf")}
                result = compile_property(context, ir)
                self.refused(result, "INVALID_INPUT")
                diagnostic = result["diagnostics"][0]
                if location in ("snapshot", "request", "default", "schema-depth"):
                    self.assertEqual(diagnostic["reason"], "max_depth_exceeded")
                    self.assertEqual(diagnostic["limit"], 96 if location == "schema-depth" else 30)
                else:
                    self.assertEqual(diagnostic["reason"],
                                     "forbidden_key" if location == "schema-key" else "non_finite_number")

    def test_component_null_deletes_only_that_component_and_other_components_still_work(self):
        source = host()
        source["nodePolicies"]["existing"]["canMove"] = True
        context = restrict(deepcopy(source), {"components": {"Input": None}})
        normalized = PROPOSAL.normalize_host_context(context)
        self.assertNotIn("Input", normalized["capabilities"]["components"])
        self.assertIn("Input.TextArea", normalized["capabilities"]["components"])
        for ir in (field_ir(), raw_ir(), property_ir()):
            self.refused(compile_proposal(context, ir))
        other = field_ir()
        other["plan_items"][1]["slots"]["component_name"] = "Input.TextArea"
        self.ready(compile_proposal(context, other))
        self.ready(compile_proposal(host(), raw_ir("form.remove_component", {"nodeId": "existing"})))
        self.refused(compile_proposal(context, raw_ir("form.remove_component", {"nodeId": "existing"})), "UNSUPPORTED_COMPONENT")
        for action, payload in (("form.remove_component", {"nodeId": "existing"}),
                                ("form.move_component", {"nodeId": "existing", "target": {"kind": "root", "index": 0}})):
            with self.subTest(action=action):
                ACTIONS.validate_action(action, deepcopy(payload), PROPOSAL.normalize_host_context(source), set())
                with self.assertRaises(MODES.CapabilityUnavailable) as caught:
                    ACTIONS.validate_action(action, deepcopy(payload), normalized, set())
                self.assertEqual(caught.exception.code, "UNSUPPORTED_COMPONENT")
        self.refused(compile_proposal(host(), raw_ir("form.move_component", {
            "nodeId": "existing", "target": {"kind": "root", "index": 0}})), "FIELD_MOVE_FORBIDDEN")

    def test_create_null_denies_creation_without_revoking_raw_or_semantic_rights(self):
        context = restrict(host(), {"components": {"Input": {"create": None}}})
        self.refused(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, raw_ir()))
        self.ready(compile_property(context))

    def test_raw_writable_props_null_never_falls_back_to_creation_or_editable_alias(self):
        context = restrict(host(), {"components": {"Input": {"writableProps": None}}})
        self.refused(compile_proposal(context, raw_ir()), "MISSING_WRITABLE_PROPS")
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_property(context))

    def test_semantic_property_null_does_not_synthesize_permission_from_raw_grants(self):
        context = restrict(host(), {"components": {"Input": {"properties": {"label": None}}}})
        self.refused(compile_proposal(context), "UNSUPPORTED_PROPERTY")
        self.refused(compile_property(context), "UNSUPPORTED_PROPERTY")
        self.ready(compile_proposal(context, raw_ir()))
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, property_ir(change("placeholder", "其他属性仍可修改"))))

    def test_creation_subset_does_not_narrow_raw_or_semantic_props(self):
        context = restrict(host(), {"components": {"Input": {"create": {"writableProps": ["label", "name", "required"]}}}})
        self.refused(compile_proposal(context, field_ir(placeholder="不再允许新增提示")))
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, raw_ir(payload={"nodeId": "existing", "changes": {"placeholder": "仍可原始修改"}})))
        self.ready(compile_property(context, property_ir(change("placeholder", "仍可语义修改"))))

    def test_raw_prop_subset_does_not_narrow_semantic_operations(self):
        context = restrict(host(), {"components": {"Input": {"writableProps": ["label"]}}})
        self.refused(compile_proposal(context, raw_ir(payload={"nodeId": "existing", "changes": {"placeholder": "被收窄"}})))
        self.ready(compile_proposal(context, raw_ir()))
        self.ready(compile_property(context, property_ir(change("placeholder", "语义修改独立"))))
        self.ready(compile_proposal(context, field_ir(placeholder="新增独立")))

    def test_semantic_operation_subset_denies_set_but_keeps_reset(self):
        context = restrict(host(), {"components": {"Input": {"properties": {"placeholder": {"operations": ["reset"]}}}}})
        self.refused(compile_property(context, property_ir(change("placeholder", "不允许set"))))
        self.ready(compile_property(context, property_ir(change("placeholder", operation="reset"))))
        self.ready(compile_proposal(context, raw_ir()))

    def test_action_list_subset_is_enforced_independently_of_component_grants(self):
        actions = BASELINE.CAPABILITY_PROFILES["pc/flow"]["capabilities"]["actions"]
        context = restrict(host(), {"actions": [action for action in actions if action != "form.add_component"]})
        self.refused(compile_proposal(context, field_ir()), "ACTION_UNSUPPORTED")
        self.ready(compile_proposal(context, raw_ir()))
        self.ready(compile_property(context))
        context = restrict(host(), {"actions": [action for action in actions if action != "form.apply_property_change"]})
        self.refused(compile_property(context), "ACTION_VERSION_UNSUPPORTED")
        self.refused(compile_proposal(context), "ACTION_VERSION_UNSUPPORTED")
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, raw_ir()))

    def test_action_version_null_deletion_is_enforced_for_raw_create_and_semantic_paths(self):
        for action, ir in (("form.add_component", field_ir()), ("form.update_component", raw_ir()),
                           ("form.apply_property_change", property_ir())):
            with self.subTest(action=action):
                context = restrict(host(), supportedActionVersions={action: None})
                self.refused(compile_proposal(context, ir))
                if action == "form.apply_property_change":
                    self.refused(compile_property(context), "ACTION_VERSION_UNSUPPORTED")

    def test_action_version_subset_preserves_create_version_but_denies_append_version(self):
        context = restrict(host(), supportedActionVersions={"form.add_component": ["1.0"]})
        self.refused(compile_proposal(context, field_ir()), "ACTION_VERSION_UNSUPPORTED")
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        self.ready(compile_proposal(context, field_ir(mode="replace_empty_form")))

    def test_property_editing_false_denies_semantics_but_not_creation_or_raw_changes(self):
        context = restrict(host(), {"propertyEditing": {"enabled": False}})
        self.refused(compile_property(context), "PROPERTY_EDITING_DISABLED")
        self.refused(compile_proposal(context), "PROPERTY_EDITING_DISABLED")
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, raw_ir()))

    def test_query_flag_cannot_grant_unexported_query_or_block_independent_writes(self):
        ir = {"plan_items": [begin("property_query"), {"capability": "form.property.query",
              "slots": {"node_id": "existing", "property": "label"}}]}
        baseline = compile_property(host(), ir)
        self.refused(baseline, "QUERY_UNSUPPORTED")
        self.assertIn("宿主不允许读取此属性", baseline["summary"])
        disabled = restrict(host(), {"propertyEditing": {"query": False}})
        for result in (compile_property(disabled, ir), compile_proposal(disabled, ir)):
            self.refused(result, "QUERY_UNSUPPORTED")
            self.assertIn("本轮宿主未启用属性读取", result["summary"])
        self.ready(compile_property(disabled))
        self.ready(compile_proposal(disabled, field_ir()))
        self.ready(compile_proposal(disabled, raw_ir()))
        disabled = restrict(host(), {"propertyEditing": {"enabled": False}})
        self.refused(compile_property(disabled, ir), "PROPERTY_EDITING_DISABLED")

    def test_undo_flag_never_synthesizes_missing_real_undo_action_or_version(self):
        context = host()
        context["history"] = {"current": {"transactionId": "tx-current", "revision": "r1", "canUndo": True}}
        ir = {"plan_items": [begin("property_undo"), {"capability": "form.property.undo",
              "slots": {"transaction_id": "tx-current"}}]}
        self.refused(compile_property(context, ir), "ACTION_VERSION_UNSUPPORTED")
        disabled = deepcopy(context)
        restrict(disabled, {"propertyEditing": {"transactionUndo": False}})
        self.refused(compile_property(disabled, ir), "UNDO_UNAVAILABLE")
        self.refused(compile_proposal(disabled, ir), "UNDO_UNAVAILABLE")
        self.ready(compile_property(disabled))
        restrict(disabled, {"propertyEditing": {"enabled": False}})
        self.refused(compile_property(disabled, ir), "PROPERTY_EDITING_DISABLED")
        restrict(disabled, {"actions": ["form.undo_property_transaction"]})
        self.refused(compile_property(disabled, ir), "INVALID_CAPABILITY_RESTRICTION")

    def test_property_editing_operation_subset_is_an_effective_permission_not_display_metadata(self):
        context = restrict(host(), {"propertyEditing": {"operations": ["reset"]}})
        self.refused(compile_property(context))
        self.refused(compile_proposal(context))
        self.ready(compile_property(context, property_ir(change("placeholder", operation="reset"))))
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, raw_ir()))

    def test_confirmation_and_proposal_version_restrictions_are_not_ignored(self):
        for restrictions in ({"capabilities": {"supportedProposalContracts": []}},
                             {"capabilities": {"supportedPresentationKinds": []}},
                             {"capabilities": {"supportedActionVersions": []}},
                             {"supportedProposalVersions": []}):
            with self.subTest(restrictions=restrictions):
                context = host()
                context["capabilities"]["restrictions"] = restrictions
                for ir in (field_ir(), raw_ir(), property_ir()):
                    with self.subTest(capability=ir["plan_items"][1]["capability"]):
                        self.refused(compile_proposal(context, ir))
                self.refused(compile_property(context))

    def test_handler_subset_revokes_the_actual_semantic_handler_only(self):
        handlers = BASELINE.CAPABILITY_PROFILES["pc/flow"]["capabilities"]["propertyRules"]["handlers"]
        context = restrict(host(), {"propertyRules": {"handlers": [item for item in handlers if item != "scalar.v1"]}})
        self.refused(compile_property(context), "MISSING_COMPOUND_HANDLER")
        self.ready(compile_proposal(context, field_ir()))
        self.ready(compile_proposal(context, raw_ir()))

    def test_only_documented_null_deletions_are_accepted_not_constraint_removal(self):
        restrictions = [
            {"capabilities": None}, {"capabilities": {"components": None}},
            {"capabilities": {"actions": None}}, {"capabilities": {"fieldNameRules": None}},
            {"capabilities": {"fieldNameRules": {"pattern": None}}},
            {"capabilities": {"optionRules": None}}, {"capabilities": {"propertyEditing": None}},
            {"capabilities": {"propertyRules": None}}, {"capabilities": {"propertyRules": {"definitionRef": None}}},
            {"capabilities": {"components": {"Input": {"devices": None}}}},
            {"capabilities": {"components": {"Input": {"properties": None}}}},
            {"capabilities": {"components": {"Input": {"properties": {"label": {"operations": None}}}}}},
            {"capabilities": {"components": {"Input": {"create": {"writableProps": None}}}}},
            {"supportedActionVersions": None}, {"supportedProposalVersions": None},
        ]
        for restriction in restrictions:
            with self.subTest(restriction=restriction):
                context = host()
                context["capabilities"]["restrictions"] = restriction
                self.refused(compile_proposal(context), "INVALID_CAPABILITY_RESTRICTION")

    def test_unknown_restriction_keys_and_full_rule_replacements_fail_closed(self):
        restrictions = [
            {"unknown": {}}, {"capabilities": {"unknown": False}},
            {"capabilities": {"components": {"UnverifiedComponent": None}}},
            {"capabilities": {"components": {"Input": {"editableProps": ["label"]}}}},
            {"capabilities": {"components": {"Input": {"properties": {"unverified": None}}}}},
            {"capabilities": {"components": {"Input": {"properties": {"label": {"valueSchema": {"type": "string"}}}}}}},
            {"capabilities": {"components": {"Input": {"properties": {"label": {"handlerId": "scalar.v1"}}}}}},
            {"capabilities": {"propertyRules": {"definitionRef": "sha256:unverified"}}},
            {"capabilities": {"nodePolicies": {"existing": policy("Input")}}},
            {"capabilities": {"resolvedProperties": {}}},
            {"capabilities": {"components": {"NumberPicker": {"properties": {"numericRange": {"valueSchema": None}}}}}},
            {"capabilities": {"components": {"NumberPicker": {"properties": {"numericRange": {"minimum": None}}}}}},
            {"capabilities": {"components": {"Input": {"properties": {"label": {"handlerId": None}}}}}},
            {"supportedActionVersions": {"form.unverified_action": None}},
        ]
        for restriction in restrictions:
            with self.subTest(restriction=restriction):
                context = host()
                context["capabilities"]["restrictions"] = restriction
                self.refused(compile_proposal(context), "INVALID_CAPABILITY_RESTRICTION")

    def test_arrays_cannot_widen_duplicate_or_change_element_types(self):
        for change_value in (["set", "copy"], ["set", "set"], [True], "set", {"set": True}):
            with self.subTest(operations=change_value):
                context = restrict(host(), {"components": {"Input": {"properties": {"label": {"operations": change_value}}}}})
                self.refused(compile_proposal(context), "INVALID_CAPABILITY_RESTRICTION")
        for restriction in (
            {"capabilities": {"actions": ["form.unverified_action"]}},
            {"capabilities": {"propertyRules": {"handlers": ["unverified.v1"]}}},
            {"supportedActionVersions": {"form.add_component": ["9.9"]}},
            {"supportedProposalVersions": ["unverified_proposal.v1"]},
        ):
            with self.subTest(restriction=restriction):
                context = host()
                context["capabilities"]["restrictions"] = restriction
                self.refused(compile_proposal(context), "INVALID_CAPABILITY_RESTRICTION")

    def test_scalar_restrictions_must_be_type_exact_and_cannot_remove_name_constraints(self):
        baseline = BASELINE.CAPABILITY_PROFILES["pc/flow"]["capabilities"]
        context = restrict(host(), {"catalogVersion": baseline["catalogVersion"],
                                   "fieldNameRules": deepcopy(baseline["fieldNameRules"])})
        with self.subTest(restriction="complete exact constraints"):
            self.ready(compile_proposal(context))
        float_length = deepcopy(baseline["fieldNameRules"])
        float_length["maxLength"] = float(float_length["maxLength"])
        integer_boolean = deepcopy(baseline["fieldNameRules"])
        integer_boolean["existingFieldRename"] = 0
        for restriction in (
            {"propertyEditing": {"enabled": 0}},
            {"catalogVersion": "other.v1"},
            {"fieldNameRules": float_length},
            {"fieldNameRules": integer_boolean},
            {"fieldNameRules": {"maxLength": baseline["fieldNameRules"]["maxLength"]}},
            {"fieldNameRules": {"maxLength": baseline["fieldNameRules"]["maxLength"] + 1}},
            {"fieldNameRules": {"maxLength": float(baseline["fieldNameRules"]["maxLength"])}},
            {"fieldNameRules": {"reserved": []}},
            {"fieldNameRules": {"existingFieldRename": True}},
            {"unsupportedIntents": []},
        ):
            with self.subTest(restriction=restriction):
                self.refused(compile_proposal(restrict(host(), restriction)), "INVALID_CAPABILITY_RESTRICTION")

    def test_profile_mode_does_not_expand_existing_flow_or_pc_property_gates(self):
        for device in ("pc", "mobile"):
            for layout in ("flow", "grid"):
                with self.subTest(device=device, layout=layout):
                    context = host(device, layout)
                    for ir in (field_ir(), raw_ir()):
                        result = compile_proposal(context, ir)
                        if layout == "flow":
                            self.ready(result)
                        else:
                            self.refused(result)
                    result = compile_property(context)
                    if (device, layout) == ("pc", "flow"):
                        self.ready(result)
                    else:
                        self.refused(result)

    def test_default_modes_select_pc_flow_but_invalid_or_conflicting_modes_fail(self):
        for canvas in ({"isBlank": False}, {"deviceMode": None, "layoutMode": "", "isBlank": False}):
            context = host()
            context["canvas"] = canvas
            self.assertEqual(PROPOSAL.normalize_host_context(context)["capabilities"], BASELINE.CAPABILITY_PROFILES["pc/flow"]["capabilities"])
            self.ready(compile_proposal(context))
        for key, value, code in (("deviceMode", "PC", "INVALID_DEVICE_MODE"),
                                 ("layoutMode", "table", "INVALID_LAYOUT_MODE")):
            context = host()
            context["canvas"][key] = value
            self.refused(compile_proposal(context), code)
        context = host()
        context["currentSchema"]["layoutMode"] = "grid"
        self.refused(compile_proposal(context), "LAYOUT_MODE_CONFLICT")

    def test_false_mode_baseline_cannot_be_reenabled_by_a_runtime_boolean(self):
        for mode in ("pc/grid", "mobile/flow", "mobile/grid"):
            with self.subTest(mode=mode):
                context = restrict(host(*mode.split("/")), {"propertyEditing": {"enabled": True}})
                self.refused(compile_proposal(context), "INVALID_CAPABILITY_RESTRICTION")

    def test_top_level_dynamic_node_policies_are_current_and_never_part_of_profile(self):
        context = host()
        self.ready(compile_property(context))
        for policy_value, code in ((None, "MISSING_NODE_POLICY"),
                                   ({**policy("Input"), "canModify": False}, "NODE_READ_ONLY"),
                                   ({**policy("Input"), "allowedProperties": ["placeholder"]}, "PROPERTY_READ_ONLY")):
            with self.subTest(policy=policy_value):
                current = deepcopy(context)
                current["nodePolicies"] = {} if policy_value is None else {"existing": policy_value}
                self.refused(compile_property(current), code)
        self.ready(compile_property(context))

    def test_top_level_resolved_properties_supply_stored_before_not_inherited_display_value(self):
        context = host()
        context["resolvedProperties"] = {"existing": {"placeholder": {
            "stored": {"exists": True, "value": "宿主未保存值"},
            "source": "inherited", "resolvedValue": "继承显示值",
        }}}
        action = self.ready(compile_property(context, property_ir(change("placeholder", "用户新提示"))))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": "宿主未保存值"})
        current = deepcopy(context)
        current["target"]["revision"] = "r2"
        current["resolvedProperties"]["existing"]["placeholder"]["stored"] = {"exists": False}
        action = self.ready(compile_property(current, property_ir(change("placeholder", "用户新提示"))))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": False})

    def test_second_round_uses_latest_unsaved_existing_values_and_revision(self):
        first = host()
        action = self.ready(compile_proposal(first))[0]
        self.assertEqual(action["preconditions"]["before"]["value"], "原姓名")
        second = deepcopy(first)
        second["requestId"] = "profile-round-2"
        second["target"]["revision"] = "r2"
        second["currentSchema"]["fields"][0]["props"].update(label="用户在画布未保存改名", placeholder="第二轮未保存提示")
        result = compile_proposal(second)
        self.assertEqual(result["target"]["baseRevision"], "r2")
        self.assertNotEqual(result["proposalId"], compile_proposal(first)["proposalId"])
        self.assertEqual(self.ready(result)[0]["preconditions"]["before"], {"exists": True, "value": "用户在画布未保存改名"})
        placeholder = self.ready(compile_property(second, property_ir(change("placeholder", "再次修改"))))[0]
        self.assertEqual(placeholder["preconditions"]["before"]["value"], "第二轮未保存提示")
        self.assertEqual(first["currentSchema"]["fields"][0]["props"]["label"], "原姓名")

    def test_second_round_includes_new_unsaved_nodes_order_and_names(self):
        first = host()
        self.assertEqual(self.ready(compile_proposal(first, field_ir()))[0]["payload"]["target"]["index"], 1)
        second = deepcopy(first)
        second["target"]["revision"] = "r2"
        unsaved = {"id": "new-on-canvas", "componentName": "Input", "saved": False,
                   "props": {"name": "unsaved_name", "label": "新加未保存字段", "placeholder": "新字段提示"}}
        second["currentSchema"]["fields"].insert(0, unsaved)
        second["nodePolicies"]["new-on-canvas"] = policy("Input")
        second["selection"]["nodeId"] = "new-on-canvas"
        action = self.ready(compile_property(second, property_ir(change(node="new-on-canvas"))))[0]
        self.assertEqual(action["payload"]["nodeId"], "new-on-canvas")
        self.assertEqual(action["preconditions"]["before"]["value"], "新加未保存字段")
        added = self.ready(compile_proposal(second, field_ir()))[0]
        self.assertEqual(added["payload"]["target"], {"kind": "root", "index": 2})
        duplicate = field_ir()
        duplicate["plan_items"][1]["slots"]["name"] = "unsaved_name"
        with self.assertRaisesRegex(ValueError, "字段 name 重复: unsaved_name"):
            compile_proposal(second, duplicate)
        normalized = PROPOSAL.normalize_host_context(second)
        self.assertEqual([node["id"] for node in normalized["currentSchema"]["fields"]], ["new-on-canvas", "existing"])

    def test_second_round_option_patch_before_tracks_current_order_identity_and_metadata(self):
        first = host()
        node = first["currentSchema"]["fields"][0]
        node["componentName"] = "SelectSingle"
        node["props"] = {"label": "选项", "name": "choice", "options": {"dataSource": [
            {"primaryKey": "pk-a", "value": "a", "label": "甲", "disabled": False},
            {"primaryKey": "pk-b", "value": "b", "label": "乙", "disabled": False},
        ], "unknownMetadata": {"keep": True}}}
        first["nodePolicies"]["existing"] = policy("SelectSingle")
        ir = property_ir(change("options", [{"primaryKey": "pk-a", "label": "提案甲"}]))
        first_action = self.ready(compile_property(first, ir))[0]
        second = deepcopy(first)
        second["target"]["revision"] = "r2"
        options = second["currentSchema"]["fields"][0]["props"]["options"]
        options["dataSource"].reverse()
        options["dataSource"][1]["label"] = "用户未保存甲"
        options["dataSource"].insert(1, {"primaryKey": "pk-new", "value": "new", "label": "用户未保存新增", "disabled": False})
        options["unknownMetadata"]["round"] = 2
        second_action = self.ready(compile_property(second, ir))[0]
        self.assertEqual(second_action["preconditions"]["before"], {"exists": True, "value": options})
        self.assertNotEqual(second_action["preconditions"]["before"], first_action["preconditions"]["before"])
        new_option_ir = property_ir(change("options", [{"primaryKey": "pk-new", "label": "修改新增项"}]))
        self.ready(compile_property(second, new_option_ir))
        self.refused(compile_property(first, new_option_ir))

    def test_internal_scoped_projection_cannot_replace_or_mutate_full_compiler_snapshot(self):
        context = host()
        context["currentSchema"]["fields"].append({"id": "unrelated", "componentName": "Input", "saved": False,
            "props": {"label": "范围外字段", "name": "unrelated", "placeholder": "必须保留的值", "extra": "范围外描述"}})
        context["nodePolicies"]["unrelated"] = policy("Input")
        before = deepcopy(context)
        scoped = MODEL.model_host_context(context, {"components": ["Input"], "node_ids": ["existing"],
            "properties": [{"component_name": "Input", "property": "label"}]})
        scoped["currentSchema"]["fields"].clear()
        self.assertEqual(context, before)
        action = self.ready(compile_proposal(context, property_ir(change("placeholder", "修改范围外字段", node="unrelated"))))[0]
        self.assertEqual(action["preconditions"]["before"], {"exists": True, "value": "必须保留的值"})
        self.assertEqual(PROPOSAL.normalize_host_context(context)["currentSchema"], before["currentSchema"])


if __name__ == "__main__":
    unittest.main()
