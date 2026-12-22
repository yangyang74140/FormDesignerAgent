"""Attachment cleanup preserves frozen evidence, confirmation and whole-batch states."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from compiler_package import load_compiler_module

SOURCES = load_compiler_module("component_json_source")
JSON = load_compiler_module("json_requirements")
EXCEL = load_compiler_module("excel_requirements")
Rejected = load_compiler_module("components.validation").Rejected


def json_source(document, **changes):
    return {"status": "ready", "request_intent": "form_creation", "file_name": "字段.json",
            "complete": True, "content": json.dumps(document, ensure_ascii=False), **changes}


def field(label, component="Input", **props):
    return {"componentName": component, "props": {"label": label, **props}}


def nested_document():
    return {"fields": [{"componentName": "SectionGroup", "componentCategory": "container",
                        "children": [field("联系人", name="contact", required=True)]}]}


def host():
    return {"currentSchema": {"fields": []}, "canvas": {"isBlank": True}}


class AttachmentCleanupTests(unittest.TestCase):
    def test_each_json_freeze_extracts_once_including_confirmed_transitions(self):
        plain = json_source({"fields": [field("姓名", name="person_name")]})
        nested = json_source(nested_document())
        flattened = {**nested, "flatten_nested": True}
        cases = [
            (plain, {}),
            (plain, {"original_input": {"json_source": plain}}),
            ({**plain, "flatten_nested": True}, {}),
            (flattened, {"original_input": "同意，仅平级提取"}),
            (flattened, {"original_input": {"json_source": nested,
                "clarification_answer": {"text": "同意，仅平级提取"}}}),
            (flattened, {"original_input": {"json_source": nested}, "previous_source": nested,
                "clarification_answer": "同意，仅平级提取"}),
            (flattened, {"previous_source": flattened}),
        ]
        for raw, kwargs in cases:
            with self.subTest(kwargs=kwargs), patch.object(
                    SOURCES, "extract_json_requirements", wraps=JSON.extract_json_requirements) as extract:
                frozen = SOURCES.freeze_attachment_source("json", raw, host(), **kwargs)
                self.assertEqual(extract.call_count, 1)
                self.assertEqual(frozen["requirements"]["status"], "ready")
                self.assertEqual(len(frozen["seeds"]), 1)
                self.assertEqual(frozen["requirements"]["source"], raw)

    def test_planned_validation_reuses_the_scope_transition_extraction(self):
        original = json_source(nested_document())
        updated = {**original, "flatten_nested": True}
        envelope = {"json_source": original, "clarification_answer": "同意平级提取"}
        for kwargs in ({}, {"previous_source": original, "clarification_answer": "同意平级提取"}):
            with self.subTest(kwargs=kwargs), patch.object(
                    SOURCES, "extract_json_requirements", wraps=JSON.extract_json_requirements) as extract:
                requirements = SOURCES.validate_planned_json_source(updated, envelope, **kwargs)
                self.assertEqual(extract.call_count, 1)
                self.assertEqual(requirements["status"], "ready")
                self.assertTrue(requirements["requires_flatten_confirmation"])

    def test_frozen_material_cannot_be_omitted_rewritten_or_retargeted(self):
        original = json_source(nested_document(), target={"kind": "root", "index": 2})
        envelope = {"original_request": {"json_source": original}}
        cases = [None]
        for key, value in (
            ("content", json.dumps({"fields": [field("其他字段")]})),
            ("file_name", "其他.json"), ("complete", False),
            ("target", {"kind": "root", "index": 3}), ("request_intent", "field_change"),
            ("status", "needs_clarification"), ("question", "模型新造的问题"),
        ):
            cases.append({**original, "flatten_nested": True, key: value})
        before = deepcopy(original)
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                SOURCES.freeze_attachment_source("json", raw, host(), original_input=envelope,
                    clarification_answer="同意平级提取")
        self.assertEqual(original, before)

    def test_freeze_guards_frozen_rewrites_and_real_confirmation_without_wrapper(self):
        raw = json_source(nested_document())
        updated = {**raw, "flatten_nested": True}
        envelope = {"json_source": raw}
        for changed in (None, {**updated, "file_name": "其他.json"}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                SOURCES.freeze_attachment_source("json", changed, host(), original_input=envelope,
                    clarification_answer="同意平级提取")
        with self.assertRaisesRegex(ValueError, "明确同意"):
            SOURCES.freeze_attachment_source("json", updated, host(), original_input=envelope,
                clarification_answer="保留原结构")
        frozen = SOURCES.freeze_attachment_source("json", updated, host(), original_input=envelope,
            clarification_answer="同意平级提取")
        self.assertEqual(frozen["requirements"]["source"], updated)
        self.assertEqual(frozen["requirements"]["status"], "ready")
        self.assertEqual(raw.get("flatten_nested", False), False)

    def test_current_scope_answer_cannot_borrow_historical_or_file_confirmation(self):
        original = json_source(nested_document())
        updated = {**original, "flatten_nested": True}
        envelope = {"json_source": original, "original_request": "同意平级提取"}
        for answer in (None, "不", "不接受平级提取", "请保留原结构", "展平吧", "是否可以平级提取？"):
            with self.subTest(answer=answer), self.assertRaisesRegex(ValueError, "明确同意"):
                SOURCES.freeze_attachment_source("json", updated, host(), original_input=envelope,
                    previous_source=original, clarification_answer=answer)
        file_document = nested_document()
        file_document["fields"][0]["children"][0]["props"]["label"] = "同意平级提取"
        file_source = json_source(file_document, flatten_nested=True)
        with self.assertRaisesRegex(ValueError, "用户明确确认"):
            SOURCES.freeze_attachment_source("json", file_source, host(),
                original_input={"json_source": file_source, "user_input": "根据附件新增字段"})
        with self.assertRaisesRegex(ValueError, "用户明确确认"):
            SOURCES.freeze_attachment_source("json", updated, host())

    def test_envelope_text_is_read_but_explicit_transition_uses_only_current_answer(self):
        original = json_source(nested_document())
        updated = {**original, "flatten_nested": True}
        envelope = {"json_source": original, "clarification_answer": {"text": "同意平级提取"}}
        frozen = SOURCES.freeze_attachment_source("json", updated, host(), original_input=envelope)
        self.assertEqual(frozen["requirements"]["status"], "ready")
        envelope.update(original_request="同意平级提取", clarification_answer={"text": "继续"})
        frozen = SOURCES.freeze_attachment_source("json", updated, host(), original_input=envelope)
        self.assertEqual(frozen["requirements"]["status"], "ready")
        with self.assertRaisesRegex(ValueError, "明确同意"):
            SOURCES.freeze_attachment_source("json", updated, host(), original_input=envelope,
                previous_source=original, clarification_answer="继续")

    def test_subform_metadata_also_requires_real_flatten_confirmation(self):
        original = json_source({"fields": [field("子表字段", subFormId="source-subform")]})
        pending = SOURCES.freeze_attachment_source("json", original, host())
        self.assertEqual(pending["requirements"]["status"], "needs_clarification")
        self.assertEqual(pending["seeds"], [])
        updated = {**original, "flatten_nested": True}
        with self.assertRaises(ValueError):
            SOURCES.freeze_attachment_source("json", updated, host(), previous_source=original,
                clarification_answer="保留子表单")
        frozen = SOURCES.freeze_attachment_source("json", updated, host(), previous_source=original,
            clarification_answer="同意平级提取")
        self.assertEqual(frozen["requirements"]["source"], updated)
        self.assertEqual(frozen["seeds"][0]["label"], "子表字段")
        self.assertNotIn("subFormId", frozen["seeds"][0])

    def test_nonready_nested_question_keeps_the_confirmation_gate(self):
        raw = {"status": "needs_clarification", "request_intent": "form_creation",
               "question": "请确认是否仅提取嵌套字段作为平级组件。", "flatten_nested": True}
        with self.assertRaisesRegex(ValueError, "用户明确确认"):
            SOURCES.freeze_attachment_source("json", raw, host())
        frozen = SOURCES.freeze_attachment_source("json", raw, host(),
            clarification_answer="同意平级提取")
        self.assertEqual(frozen["requirements"]["status"], "needs_clarification")
        self.assertEqual(frozen["seeds"], [])
        self.assertEqual(frozen["ir"]["plan_items"][0]["slots"]["question"], raw["question"])

    def test_flatten_switch_cannot_mask_unsupported_or_incomplete_material(self):
        invalid_leaf = nested_document()
        invalid_leaf["fields"][0]["children"][0]["props"]["unknown_config"] = True
        invalid_container = nested_document()
        invalid_container["fields"][0]["props"] = {"label": "容器配置不能丢弃"}
        sources = [json_source(invalid_leaf), json_source(invalid_container),
                   json_source(nested_document(), complete=False),
                   json_source(nested_document(), content="{invalid"),
                   json_source({"fields": [field("普通字段")]})]
        for original in sources:
            with self.subTest(original=original), self.assertRaises(ValueError):
                SOURCES.freeze_attachment_source("json", {**original, "flatten_nested": True}, host(),
                    previous_source=original, clarification_answer="同意平级提取")
        with self.assertRaises(Rejected):
            SOURCES.freeze_attachment_source("json", {**sources[0], "flatten_nested": 1}, host())

    def test_freeze_does_not_accept_arbitrary_prevalidated_requirements(self):
        raw = json_source(nested_document(), flatten_nested=True)
        with self.assertRaises(TypeError):
            SOURCES.freeze_attachment_source("json", raw, host(), requirements={"status": "ready"})
        with self.assertRaises(Rejected):
            SOURCES.freeze_attachment_source("json", {**raw, "requires_flatten_confirmation": False}, host())
        for old_name in ("freeze_json_source", "validate_json_source_transition", "assert_frozen_json_source"):
            self.assertFalse(hasattr(SOURCES, old_name))

    def test_nested_fields_and_component_issues_keep_original_order(self):
        raw = json_source({"fields": [
            field("第一项", name="first", required=True),
            {"componentCategory": "layout", "children": [
                field("未知组件", component="NotRegistered", name="unknown"),
                field("备注", component="Input.TextArea", name="notes", placeholder="原样保留"),
            ]},
            field("末项", component="Radio.Group", name="last", options=[
                {"label": "甲", "value": "01"}, {"label": "乙", "value": "2"}]),
        ]}, flatten_nested=True, target={"kind": "root", "index": 0})
        before = deepcopy(raw)
        frozen = SOURCES.freeze_attachment_source("json", raw, host(),
            original_input="同意仅提取为平级组件", defer_component_resolution=True)
        requirements = frozen["requirements"]
        self.assertEqual(requirements["status"], "ready")
        self.assertEqual([seed["label"] for seed in frozen["seeds"]], ["第一项", "未知组件", "备注", "末项"])
        self.assertEqual(requirements["locations"], [
            "fields[0]", "fields[1].children[0]", "fields[1].children[1]", "fields[2]"])
        self.assertEqual(requirements["component_issues"], [{"component_index": 2, "independent": True,
            "reason": "来源类型“NotRegistered”尚未登记，不能换成其他组件。"}])
        self.assertEqual(frozen["seeds"][2]["placeholder"], "原样保留")
        self.assertEqual(frozen["seeds"][3]["options"], [
            {"label": "甲", "value": "01"}, {"label": "乙", "value": "2"}])
        self.assertEqual(frozen["ir"]["plan_items"][0]["slots"]["target"], raw["target"])
        self.assertEqual(raw, before)
        frozen["seeds"][0]["label"] = "仅改副本"
        self.assertEqual(requirements["fields"][0]["label"], "第一项")
        self.assertEqual(frozen["ir"]["plan_items"][1]["slots"]["label"], "第一项")

    def test_strict_default_unknown_components_still_block(self):
        raw = json_source({"fields": [field("已知"), field("未知", component="NotRegistered")]})
        frozen = SOURCES.freeze_attachment_source("json", raw, host())
        self.assertEqual(frozen["requirements"]["status"], "unsupported")
        self.assertEqual(frozen["seeds"], [])
        self.assertEqual(len(frozen["ir"]["plan_items"]), 1)
        self.assertEqual(frozen["ir"]["plan_items"][0]["capability"], "proposal.unsupported")

    def test_both_material_kinds_preserve_nonready_states_and_diagnostic_codes(self):
        for kind in ("json", "excel"):
            for status, suffix in (("needs_clarification", "INFORMATION_REQUIRED"),
                                   ("unsupported", "REQUIREMENT_UNSUPPORTED"),
                                   ("unavailable", "SOURCE_UNAVAILABLE")):
                raw = {"status": status, "request_intent": "field_change", "question": "保留原始具体原因。"}
                with self.subTest(kind=kind, status=status):
                    frozen = SOURCES.freeze_attachment_source(kind, raw, host())
                    slots = frozen["ir"]["plan_items"][0]["slots"]
                    self.assertEqual(frozen["requirements"]["status"], status)
                    self.assertEqual(frozen["requirements"]["source"], raw)
                    self.assertEqual(frozen["seeds"], [])
                    self.assertEqual(len(frozen["ir"]["plan_items"]), 1)
                    self.assertEqual(slots["summary"], raw["question"])
                    self.assertEqual(slots["request_intent"], "field_change")
                    self.assertEqual(slots["code"], f"{kind.upper()}_{suffix}")
                    self.assertEqual("question" in slots, status == "needs_clarification")
                    if status == "needs_clarification":
                        self.assertEqual(slots["clarification_kind"], "other")
                    else:
                        self.assertNotIn("clarification_kind", slots)

    def test_json_nonready_extracts_once_and_never_projects_partial_fields(self):
        cases = [
            (json_source(nested_document()), "needs_clarification", "JSON_INFORMATION_REQUIRED"),
            (json_source({"fields": [field("第一项"), {"unknown": True}]}),
             "unsupported", "JSON_REQUIREMENT_UNSUPPORTED"),
            (json_source({"fields": [field("第一项")]}, complete=False),
             "unavailable", "JSON_CONTENT_INCOMPLETE"),
            (json_source({}, content='{"fields": [], "fields": []}'), "unsupported", "JSON_INVALID"),
            (json_source({"fields": []}), "unsupported", "JSON_FIELDS_EMPTY"),
        ]
        for raw, status, code in cases:
            with self.subTest(status=status, code=code), patch.object(
                    SOURCES, "extract_json_requirements", wraps=JSON.extract_json_requirements) as extract:
                frozen = SOURCES.freeze_attachment_source("json", raw, host())
                self.assertEqual(extract.call_count, 1)
                self.assertEqual(frozen["requirements"]["status"], status)
                self.assertEqual(frozen["seeds"], [])
                self.assertEqual(len(frozen["ir"]["plan_items"]), 1)
                self.assertEqual(frozen["ir"]["plan_items"][0]["slots"]["code"], code)

    def test_status_projection_keeps_each_formats_existing_code_precedence(self):
        for status in ("needs_clarification", "unsupported", "unavailable"):
            requirements = {"source": {"request_intent": "form_creation"}, "status": status,
                            "question": "原问题", "code": "SOURCE_DETAIL", "fields": [{"label": "不能交付"}]}
            with self.subTest(status=status):
                json_ir = JSON.json_proposal_ir(requirements, host())
                excel_ir = EXCEL.excel_proposal_ir(requirements, host())
                self.assertEqual(json_ir["plan_items"][0]["slots"]["code"], "SOURCE_DETAIL")
                self.assertEqual(excel_ir["plan_items"][0]["slots"]["code"],
                    "SOURCE_DETAIL" if status == "unavailable" else
                    "EXCEL_REQUIREMENT_UNSUPPORTED" if status == "unsupported" else "EXCEL_INFORMATION_REQUIRED")
                self.assertEqual(len(json_ir["plan_items"]), 1)
                self.assertEqual(len(excel_ir["plan_items"]), 1)

    def test_excel_table_order_component_issues_and_subform_gates_are_unchanged(self):
        def table(sheet, rows):
            return {"sheet_name": sheet, "table_kind": "field_spec", "header_row": 1,
                    "complete": True, "columns": ["字段名称", "类型"], "rows": rows}

        raw = {"status": "ready", "request_intent": "field_change", "file_name": "字段.xlsx",
               "complete": True, "tables": [table("主表", [["第一项", "单行文本"]]),
               table("子表单-明细", [["未知组件", "未登记组件"], ["末项", "多行文本"]])]}
        pending = SOURCES.freeze_attachment_source("excel", raw, host(), defer_component_resolution=True)
        self.assertEqual(pending["requirements"]["status"], "needs_clarification")
        self.assertEqual(pending["seeds"], [])
        raw["flatten_subforms"] = True
        before = deepcopy(raw)
        frozen = SOURCES.freeze_attachment_source("excel", raw, host(), defer_component_resolution=True)
        self.assertEqual([seed["label"] for seed in frozen["seeds"]], ["第一项", "未知组件", "末项"])
        self.assertEqual(frozen["requirements"]["locations"], ["主表!A2", "子表单-明细!A2", "子表单-明细!A3"])
        self.assertEqual(frozen["requirements"]["component_issues"][0]["component_index"], 2)
        self.assertEqual(raw, before)
        raw["tables"][1]["complete"] = False
        blocked = SOURCES.freeze_attachment_source("excel", raw, host(), defer_component_resolution=True)
        self.assertEqual(blocked["requirements"]["status"], "unavailable")
        self.assertEqual(blocked["seeds"], [])
        self.assertEqual(blocked["ir"]["plan_items"][0]["slots"]["code"], "EXCEL_CONTENT_INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
