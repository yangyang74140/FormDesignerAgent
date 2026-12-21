"""New fields share component semantics without borrowing existing-node authority."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module, load_fixture_compiler_module
from test_form_proposal import compile_items, host_context
from test_field_guidance import choose

creation = load_compiler_module("creation")
guidance = load_fixture_compiler_module("field_guidance")
questions = load_compiler_module("field_questions")
proposal_module = load_fixture_compiler_module("proposal")
metadata = load_fixture_compiler_module("model_context")

BOUND = {"type": "object", "properties": {"value": {"type": "number"},
    "message": {"type": "string", "maxLength": 200}}, "required": ["value"], "additionalProperties": False}
DEFAULT = {"oneOf": [
    {"type": "object", "properties": {"mode": {"const": "undefined"}}, "required": ["mode"], "additionalProperties": False},
    {"type": "object", "properties": {"mode": {"const": "custom"}, "value": {"type": "number"}},
     "required": ["mode", "value"], "additionalProperties": False},
]}


def context():
    host = host_context()
    host.context["currentSchema"]["fields"] = host.context["currentSchema"]["fields"][:1]
    caps = host.context["capabilities"]
    caps["componentCreation"] = {"contractVersion": creation.CREATION_CONTRACT, "atomic": True,
                                "actionVersions": deepcopy(creation.CREATION_VERSIONS)}
    caps["supportedActionVersions"].extend(creation.CREATION_VERSIONS.values())
    components = {}
    for component, schemas in {
        "Input.TextArea": {"description": {"type": "string", "maxLength": 200},
            "rows": {"type": "integer", "minimum": 3, "maximum": 10},
            "enableCustomTitle": {"type": "boolean"}, "customTitle": {"type": "string", "maxLength": 50},
            "edit": {"type": "boolean"}},
        "NumberPicker": {"precision": {"type": "integer", "minimum": 0, "maximum": 6},
            "numericRange": {"type": "object", "properties": {"min": BOUND, "max": BOUND}, "additionalProperties": False},
            "defaultValue": DEFAULT, "description": {"type": "string", "maxLength": 200}},
        "DatePicker": {"format": {"type": "string", "enum": ["YYYY", "YYYY-MM-DD"]}},
    }.items():
        handlers = {"numericRange": "numeric-range.v1", "defaultValue": "modeled-default.v1",
                    "format": "temporal-format.v1", "edit": "access.v1"}
        components[component] = {"create": {"writableProps": ["label", "name", "required", "placeholder"],
            "properties": {prop: {"operations": ["set"], "valueSchema": deepcopy(schema),
                                  "handlerId": handlers.get(prop, "scalar.v1")} for prop, schema in schemas.items()}}}
    caps["components"] = components
    return host


def field(component="Input.TextArea", **properties):
    return {"client_ref": "application_note", "name": "application_note",
            "label": "申请说明", "component_name": component, "properties": properties}


def items(value=None, kind="form_fields", mode="append"):
    return [{"capability": "proposal.begin", "slots": {"summary": "新增字段配置", "result_kind": kind, "mode": mode}},
            {"capability": "form.field.define", "slots": value or field(description="填写申请原因", rows=5)}]


class CreationPropertiesTests(unittest.TestCase):
    def refused(self, value, code=None, *, host=None):
        result = compile_items(items(value), host or context())
        self.assertEqual(result["status"], "unsupported", result)
        self.assertNotIn("actions", result)
        self.assertIn(value["label"], result["summary"])
        if code:
            self.assertEqual(result["diagnostics"][0]["code"], code, result)
        return result

    def test_description_rows_and_titles_compile_to_one_add_without_mutation(self):
        host = context()
        value = field(description="说明用途", rows=6, enableCustomTitle=True, customTitle="申请理由")
        before = deepcopy((host.context, value))
        result = compile_items(items(value), host)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual((host.context, value), before)
        self.assertEqual(result["actionVersion"], "form_change_actions.v2")
        self.assertEqual(result["catalogVersion"], host.context["capabilities"]["catalogVersion"])
        self.assertEqual(len(result["actions"]), 1)
        self.assertEqual(result["actions"][0]["payload"]["props"], {
            "name": "application_note", "label": "申请说明", **value["properties"]})

    def test_new_form_and_mixed_batches_keep_the_semantic_version(self):
        for kind, mode, version in (("form_fields", "replace_empty_form", "1.1"),
                                    ("form_changes", "append", "form_change_actions.v2")):
            host = context()
            if mode == "replace_empty_form":
                host.context["currentSchema"]["fields"] = []
                host.context["canvas"]["isBlank"] = True
            result = compile_items(items(kind=kind, mode=mode), host)
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["actionVersion"], version)

    def test_numeric_compounds_use_semantics_and_final_default_range(self):
        value = field("NumberPicker", precision=2, numericRange={"min": {"value": 0}, "max": {"value": 100}},
                      defaultValue={"mode": "custom", "value": 0})
        result = compile_items(items(value), context())
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actions"][0]["payload"]["props"]["defaultValue"]["value"], 0)
        value["properties"]["defaultValue"]["value"] = 101
        self.refused(value, "INVALID_DEFAULT_RANGE")
        value["properties"]["defaultValue"]["value"] = 0
        value["properties"]["precision"] = 7
        result = self.refused(value, "INVALID_VALUE")
        diagnostic = result["diagnostics"][0]
        self.assertEqual(diagnostic["propertyLabel"], "小数位数")
        self.assertEqual(diagnostic["actionId"], "add-field-001")
        self.assertTrue(diagnostic["path"].endswith(".props.precision"))

    def test_authority_does_not_come_from_modification_or_raw_catalog(self):
        for mutation in ("contract", "catalog", "property", "raw", "handler", "unknown-handler", "version"):
            host = context()
            caps = host.context["capabilities"]
            create = caps["components"]["Input.TextArea"]["create"]
            if mutation == "contract":
                caps.pop("componentCreation")
            elif mutation == "catalog":
                caps.pop("catalogVersion")
            elif mutation == "property":
                caps["components"]["Input.TextArea"]["properties"] = create.pop("properties")
            elif mutation == "raw":
                create["writableProps"].append("rows")
                create["properties"].pop("rows")
            elif mutation == "handler":
                create["properties"]["rows"].pop("handlerId")
            elif mutation == "unknown-handler":
                create["properties"]["rows"]["handlerId"] = "arbitrary-handler.v1"
            else:
                caps["supportedActionVersions"].remove("form_change_actions.v2")
            with self.subTest(mutation=mutation):
                self.refused(field(rows=5), host=host)

    def test_component_specific_constraints_identity_and_alias_conflicts(self):
        for properties in ({"rows": 2}, {"rows": "5"}, {"rows": 5.5}, {"precision": 2},
                           {"customTitle": "标题"}, {"label": "另一个标题"}, {"name": "renamed"},
                           {"extra": "甲", "description": "乙"}, {"props.rows": 5},
                           {"defaultValue": {"mode": "formula", "value": "a+1"}}):
            with self.subTest(properties=properties):
                self.refused(field(**properties))
        self.refused(field("NumberPicker", min=1), "UNSUPPORTED_PROPERTY")
        self.refused(field("NumberPicker", relatedField={"formId": "x"}), "CONFIGURATION_DEFERRED")
        self.refused(field("NumberPicker", **{"提示内容": "请输入金额"}), "AMBIGUOUS_PROPERTY")

    def test_basic_and_derived_intentions_cannot_conflict(self):
        value = field(edit=False)
        value["required"] = True
        self.refused(value, "SEMANTIC_CONFLICT")
        value = field("DatePicker", format="YYYY")
        value["placeholder"] = "请选择日期"
        result = self.refused(value, "SEMANTIC_CONFLICT")
        self.assertIn("占位提示", result["summary"])

    def test_creation_scope_and_explicit_empty_authority_fail_closed(self):
        for mutation in ("mobile", "grid", "empty", "disabled", "property-scope"):
            host = context()
            create = host.context["capabilities"]["components"]["Input.TextArea"]["create"]
            if mutation in ("mobile", "grid"):
                host.context["canvas"]["deviceMode" if mutation == "mobile" else "layoutMode"] = mutation
            elif mutation == "empty":
                create["properties"] = {}
            elif mutation == "disabled":
                create["supported"] = False
            else:
                create["properties"]["rows"]["devices"] = ["mobile"]
            result = compile_items(items(field(rows=5)), host)
            self.assertEqual(result["status"], "unsupported", result)
            self.assertNotIn("actions", result)

    def test_model_and_requirements_keep_controlled_properties(self):
        host = context()
        capabilities = proposal_module.proposal_capabilities(host.context)
        schemas = {entry["capability"]: entry["slots_schema"] for entry in capabilities}
        field_schema = schemas["form.field.define"]["properties"]["properties"]
        self.assertFalse(field_schema["additionalProperties"])
        self.assertIn("rows", field_schema["properties"])
        self.assertNotIn("label", field_schema["properties"])
        preview = metadata.model_host_context(host.context, {"components": ["Input.TextArea"],
            "properties": [{"component_name": "Input.TextArea", "property": "rows"}], "node_ids": []})
        self.assertEqual(list(preview["capabilities"]["components"]["Input.TextArea"]["create"]["properties"]), ["rows"])
        with self.assertRaisesRegex(ValueError, "申请说明.*字段类型"):
            guidance._validate_fields([{**field(), "component_name": {"invalid": "type"}}])

    def test_raw_and_mixed_adds_cannot_bypass_semantic_creation(self):
        host = context()
        request = items()
        raw = {"capability": "form.add_component", "slots": {"payload": {
            "clientRef": "second", "componentName": "NumberPicker",
            "props": {"name": "amount", "label": "金额", "precision": 2}, "target": {"kind": "root"}}}}
        result = compile_items([dict(request[0], slots={**request[0]["slots"], "result_kind": "form_actions"}), raw], host)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_change_actions.v2")
        raw["slots"]["payload"]["props"]["precision"] = 9
        result = compile_items([dict(request[0], slots={**request[0]["slots"], "result_kind": "form_actions"}), raw], host)
        self.assertEqual(result["status"], "unsupported", result)

    def test_compound_creation_supplies_a_detached_original_candidate(self):
        host = context()
        components = host.context["capabilities"]["components"]
        components["AreaCascader"] = {"create": {"writableProps": ["name", "label"], "properties": {
            "multiple": {"operations": ["set"], "handlerId": "scalar.v1", "valueSchema": {"type": "boolean"}},
            "showCountry": {"operations": ["set"], "handlerId": "scalar.v1", "valueSchema": {"type": "boolean"}},
        }}}
        components["CustomDatasourceCascader"] = {"create": {"writableProps": ["name", "label"], "properties": {
            "customOption": {"operations": ["set"], "handlerId": "structured-customOption.v1", "valueSchema": {
                "type": "object", "properties": {"dataSource": {"type": "array", "maxItems": 0, "items": {"type": "null"}}},
                "required": ["dataSource"], "additionalProperties": False}},
        }}}
        for value in (field("AreaCascader", multiple=False, showCountry=True),
                      field("CustomDatasourceCascader", customOption={"dataSource": []})):
            before = deepcopy(host.context)
            result = compile_items(items(value), host)
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(host.context, before)

    def test_raw_semantic_add_missing_options_keeps_complete_field_for_clarification(self):
        host = context()
        host.context["capabilities"]["components"]["Radio.Group"] = {"create": {
            "writableProps": ["label", "name", "options"],
            "properties": {"description": {"operations": ["set"], "handlerId": "scalar.v1",
                "valueSchema": {"type": "string", "maxLength": 200}}}}}
        props = {"label": "分类", "name": "category", "options": [], "description": "选择所属分类"}
        request = [
            {"capability": "proposal.begin", "slots": {"summary": "新增分类", "result_kind": "form_actions", "mode": "append"}},
            {"capability": "form.add_component", "slots": {"payload": {"clientRef": "category",
                "componentName": "Radio.Group", "props": props, "target": {"kind": "root"}}}},
        ]
        proposal = compile_items(request, host)
        self.assertEqual(proposal["status"], "needs_clarification", proposal)
        state = proposal["formCompletion"]
        self.assertEqual(state["slot"], "options")
        self.assertEqual(state["path"], ["plan_items", 1, "slots", "payload", "props"])
        self.assertEqual(state["ir"]["plan_items"][1]["slots"]["payload"]["props"], props)
        self.assertNotIn("actions", proposal)

    def test_mixed_semantic_batches_honor_each_actions_explicit_version(self):
        host = context()
        caps = host.context["capabilities"]
        caps["actions"] = {
            "form.add_component": {"versions": ["1.0", "form_change_actions.v1", "form_change_actions.v2"]},
            "form.remove_component": {"versions": ["form_change_actions.v1"]},
        }
        request = items(kind="form_changes")
        # Removing a temporary field is independently authorized; the envelope still needs v2.
        host.context["currentSchema"]["fields"][0]["isSaved"] = False
        host.context["currentSchema"]["fields"][0]["props"].pop("sourceFieldId")
        request.append({"capability": "form.remove_component", "slots": {"payload": {"nodeId": "reason"}}})
        result = compile_items(request, host)
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], "ACTION_VERSION_UNSUPPORTED")
        caps["actions"]["form.remove_component"]["versions"].append("form_change_actions.v2")
        result = compile_items(request, host)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_change_actions.v2")

    def test_deep_bounded_catalog_does_not_relax_business_value_depth(self):
        properties = load_compiler_module("properties")
        schema = {"type": "string"}
        for _ in range(16):
            schema = {"type": "array", "maxItems": 1000, "items": {
                "type": "object", "additionalProperties": False,
                "properties": {"children": schema}}}
        host = context().context
        host["capabilities"]["components"]["CustomDatasourceCascader"] = {
            "create": {"properties": {"customOption": {"valueSchema": schema}}}}
        self.assertFalse(properties._json_safe(host))
        self.assertTrue(properties._context_json_safe(host))
        value = "叶子"
        for _ in range(31):
            value = {"child": value}
        self.assertFalse(properties._json_safe(value))
        host["currentSchema"]["fields"][0]["props"]["defaultValue"] = value
        self.assertFalse(properties._context_json_safe(host))
        self.assertFalse(properties._context_json_safe({"capabilities": {"components": {
            "Input": {"schema": {"constructor": "forbidden"}}}}}))

class CreationClarificationTests(unittest.IsolatedAsyncioTestCase):
    def draft(self):
        return {"prefill": "确认申请说明的配置", "begin": items()[0]["slots"],
                "fields": [field(description="保留说明", rows=3)],
                "groups": [{"field": 0, "slot": "properties", "property": prop, "reason": "需确认", "options": [
                    {"label": label, "patch": {"properties": {prop: value}}}]}
                    for prop, value, label in (("rows", 5, "五行"), ("description", "填写原因", "原因说明"))]}

    async def test_properties_merge_and_custom_business_answers_replay(self):
        host = context()
        frozen = guidance.freeze_draft(self.draft(), host)
        async def answer(**kw):
            return {"kind": "group", "answers": {q["id"]: {"kind": "text", "text": text}
                for q, text in zip(kw["questions"], ("6", "说明申请原因"))}}
        host.clarification = SimpleNamespace(request_group=AsyncMock(side_effect=answer),
            request=AsyncMock(side_effect=lambda **kw: {"kind": "selected", "selected_option_id": kw["options"][0]["id"]}))
        data = {"proposal": {"fieldGuidance": frozen}}
        before = deepcopy(data)
        result = await guidance.collect_field_guidance(host, data)
        self.assertEqual(result["status"], "completed", result)
        selected = result["output"]["fieldSelection"]["fields"]
        self.assertEqual(selected[0]["properties"], {"rows": 6, "description": "说明申请原因"})
        self.assertEqual(before["proposal"], data["proposal"])
        compiled = guidance.compile_draft(frozen, selected, host)
        self.assertEqual(compiled["actionVersion"], "form_change_actions.v2")
        review = host.clarification.request.await_args.kwargs["question"]
        self.assertIn("行数：6", review)
        self.assertIn("描述信息：说明申请原因", review)
        self.assertNotIn("properties", review)
        replay = await guidance.collect_field_guidance(host, before)
        self.assertEqual(replay["output"]["fieldSelection"]["fields"], selected)

    def test_duplicate_property_groups_and_incompatible_type_do_not_drop_values(self):
        host = context()
        draft = self.draft()
        draft["groups"].append(deepcopy(draft["groups"][0]))
        with self.assertRaisesRegex(ValueError, "重复分组"):
            guidance.freeze_draft(draft, host)
        draft = self.draft()
        draft["groups"] = [{"field": 0, "slot": "control", "reason": "选择类型",
                            "options": [{"label": "数字", "patch": {"component_name": "NumberPicker"}}]}]
        with self.assertRaisesRegex(ValueError, "申请说明.*行数"):
            guidance.freeze_draft(draft, host)

    async def test_empty_canvas_addition_preserves_properties_and_do_not_guess_optional_values(self):
        clarification = load_fixture_compiler_module("field_clarification")
        from_form = load_fixture_compiler_module("guidance")
        host = context()
        host.context["currentSchema"]["fields"] = []
        host.context["canvas"]["isBlank"] = True
        normalized = proposal_module.normalize_host_context(host)
        state = clarification.freeze_requirements({"fields": [field(rows=5, description="申请用途")]},
            "proposal-test", from_form.form_creation_fingerprint(normalized))
        state["deferred"] = [["required", "placeholder"]]
        state["status"] = "complete"
        result = clarification.compile_collected(state, host)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["actionVersion"], "form_change_actions.v2")
        self.assertEqual(result["actions"][0]["payload"]["props"]["rows"], 5)
        self.assertNotIn("required", result["actions"][0]["payload"]["props"])

    async def test_compound_range_and_default_use_business_subquestions(self):
        property_questions = load_compiler_module("field_property_questions")
        host = context()
        calls = []
        async def answer(**kw):
            calls.append(kw)
            question = kw["question"]
            if "需要设置最小值吗" in question or "需要设置最大值吗" in question:
                return {"kind": "selected", "selected_option_id": kw["options"][0]["id"]}
            if "需要设置提示内容吗" in question:
                return {"kind": "selected", "selected_option_id": kw["options"][1]["id"]}
            return {"kind": "text", "text": "0" if "最小值" in question else "100"}
        facade = SimpleNamespace(request=AsyncMock(side_effect=answer))
        result = await property_questions.collect_property(facade, "range", field("NumberPicker"), "numericRange",
                                                           host.context, None)
        self.assertEqual(result["value"], {"min": {"value": 0}, "max": {"value": 100}})
        self.assertTrue(all("JSON" not in call["question"] and "numericRange" not in call["question"] for call in calls))
        values = []
        async def default_answer(**kw):
            values.append(kw)
            if kw["options"]:
                custom = next(option for option in kw["options"] if option["label"] == "自定义")
                return {"kind": "selected", "selected_option_id": custom["id"]}
            return {"kind": "text", "text": "0"}
        facade.request.side_effect = default_answer
        result = await property_questions.collect_property(facade, "default", field("NumberPicker"), "defaultValue",
                                                           host.context, None)
        self.assertEqual(result["value"], {"mode": "custom", "value": 0})
        self.assertEqual(len(values), 2)
        self.assertNotIn("mode", questions.describe_field(field("NumberPicker", defaultValue=result["value"])))


if __name__ == "__main__":
    unittest.main()
