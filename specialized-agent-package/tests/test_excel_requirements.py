"""Native XLSX material to frozen requirements, clarification and real compilation."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module
import test_compact_context as compact

compact_host = compact.compact_host
EXCEL = load_compiler_module("excel_requirements")

def source(**changes):
    value = {
        "status": "ready", "request_intent": "form_creation", "file_name": "入职登记.xlsx",
        "sheet_name": "字段说明", "header_row": 1, "complete": True, "table_kind": "field_spec",
        "columns": ["字段名称", "类型", "必填", "选项", "说明"],
        "rows": [["员工姓名", "单行文本", "是", "", "与证件一致"],
                 ["性别", "下拉单选", "否", "男、女", ""],
                 ["申请说明", "多行文本", "", "", ""]],
    }
    value.update(changes)
    return value


def data_source(**changes):
    value = source(table_kind="data_table", columns=["姓名", "手机号", "金额"],
                   rows=[["张三", "013800000000", 18], ["李四", "013800000001", 20]],
                   type_hints=[
                       {"column_index": 0, "component_name": "Input", "reason": "姓名为自由文本"},
                       {"column_index": 1, "component_name": "Input", "reason": "手机号需保留前导零"},
                       {"column_index": 2, "component_name": "NumberPicker", "reason": "金额为数值"},
                   ])
    value.update(changes)
    return value


def import_template_source():
    columns = ["数据库表名", "字段名称", "数据库字段名称", "字段类型", "字段长度", "选项"]
    return {
        "status": "ready", "request_intent": "form_creation",
        "file_name": "表单设计器导入模版.xlsx", "complete": True, "flatten_subforms": True,
        "tables": [
            {"sheet_name": "主表", "table_kind": "field_spec", "header_row": 2, "complete": True,
             "columns": columns, "rows": [["示例：yxgrzdjb", "示例：姓名", "xm", "单行文本", 200, ""]]},
            {"sheet_name": "子表单-子表单1", "table_kind": "field_spec", "header_row": 1, "complete": True,
             "columns": columns, "rows": [
                 ["示例：yxgrzdjb_zbd1", "性别", "sb", "单选框", "", "0:男\n1:女"],
                 ["示例：yxgrzdjb_zbd1", "工作内容", "gznr", "多行文本", 2000, ""],
                 ["示例：yxgrzdjb_zbd1", "公司名称", "gsmc", "单行文本", 200, ""],
             ]},
            {"sheet_name": "辅助", "table_kind": "field_spec", "header_row": 1, "complete": True,
             "columns": columns[:-1], "rows": [["示例：yxgrzdjb", "示例：确认", "qran", "按钮", ""]]},
        ],
    }


class ExcelExtractionTests(unittest.TestCase):
    def test_generic_file_request_routes_current_xlsx_attachment_to_excel_evidence(self):
        request = {"user_input": "解析这个文件",
                   "attachments": [{"filename": "活动报名表模板.xlsx"}]}
        self.assertTrue(EXCEL.requests_excel_material(request))
        self.assertFalse(EXCEL.requests_excel_material({
            "user_input": "解析这个文件", "attachments": [{"filename": "请假申请单.docx"}]}))
        self.assertFalse(EXCEL.requests_excel_material({
            "user_input": "普通表单生成",
            "previous_plan": {"user_input": "解析这个文件",
                              "attachments": [{"filename": "旧表.xlsx"}]}}))

    def test_uploaded_import_template_preserves_names_codes_order_and_source(self):
        raw = import_template_source()
        before = deepcopy(raw)
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["fields"], [
            {"label": "示例：姓名", "name": "xm", "component_name": "Input"},
            {"label": "性别", "name": "sb", "component_name": "Radio.Group",
             "options": [{"label": "男", "value": "0"}, {"label": "女", "value": "1"}]},
            {"label": "工作内容", "name": "gznr", "component_name": "Input.TextArea"},
            {"label": "公司名称", "name": "gsmc", "component_name": "Input"},
            {"label": "示例：确认", "component_name": "CustomButton"},
        ])
        self.assertEqual(result["locations"], ["主表!B3", "子表单-子表单1!B2", "子表单-子表单1!B3",
                                               "子表单-子表单1!B4", "辅助!B2"])
        self.assertIn("不写入画布", result["notes"][0])
        self.assertEqual(result["source"], before)
        self.assertEqual(raw, before)

    def test_option_syntax_preserves_explicit_codes_and_existing_equals_semantics(self):
        for options in ("001:研发\n002：销售", "001：研发；销售＝002", "研发=001,002:销售"):
            with self.subTest(options=options):
                result = EXCEL.extract_excel_requirements(source(rows=[["部门", "下拉单选", "", options, ""]]))
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["fields"][0]["options"],
                                 [{"label": "研发", "value": "001"}, {"label": "销售", "value": "002"}])
        result = EXCEL.extract_excel_requirements(source(rows=[
            ["地址类型", "下拉单选", "", "官网=https://example.com", ""]]))
        self.assertEqual(result["fields"][0]["options"], [{"label": "官网", "value": "https://example.com"}])
        for options in ("0:男\n1:", ":男\n1:女", "0:男\n女", "研发、销售"):
            with self.subTest(options=options):
                result = EXCEL.extract_excel_requirements(source(rows=[["性别", "单选框", "", options, ""]]))
                self.assertEqual(result["status"], "needs_clarification", result)

    def test_ignored_template_columns_never_become_configuration_or_formula_requests(self):
        raw = source(columns=["字段名称", "数据库字段名", "字段类型", "字段长度", "数据库表名"],
                     rows=[["备注", "bz", "多行文本", "=LEN(A1)", "示例：业务表"]])
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["fields"], [{"label": "备注", "name": "bz", "component_name": "Input.TextArea"}])

    def test_example_prefix_rows_are_preserved_and_field_length_is_not_required(self):
        raw = source(columns=["数据库表名", "字段名称", "数据库字段名称", "字段类型", "字段长度", "选项"],
                     rows=[
                         ["hlaiscbdcs", "测试导入的数据", "test123", "多行文本", 2000, ""],
                         ["hlaiscbdcs", "123465", "time111", "时间", "", ""],
                         ["hlaiscbdcs", "示例：入职日期", "example_date", "日期", "", ""],
                     ])
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["fields"], [
            {"label": "测试导入的数据", "name": "test123", "component_name": "Input.TextArea"},
            {"label": "123465", "name": "time111", "component_name": "TimePicker"},
            {"label": "示例：入职日期", "name": "example_date", "component_name": "DatePicker"},
        ])
        self.assertEqual(result["locations"], ["字段说明!B2", "字段说明!B3", "字段说明!B4"])

    def test_subform_fields_require_explicit_flattening(self):
        for multiple in (False, True):
            raw = import_template_source()
            raw.pop("flatten_subforms")
            if not multiple:
                raw = {key: value for key, value in raw.items() if key != "tables"}
                raw.update(import_template_source()["tables"][1])
            with self.subTest(multiple=multiple):
                result = EXCEL.extract_excel_requirements(raw)
                self.assertEqual(result["status"], "needs_clarification", result)
                self.assertIn("平级", result["question"])
                self.assertEqual(EXCEL.excel_proposal_ir(result, compact_host())["plan_items"][0]["capability"],
                                 "proposal.needs_clarification")

    def test_multi_table_scope_and_completeness_cannot_produce_partial_ready(self):
        for change, expected in (
            (lambda raw: raw["tables"][1].update(complete=False), "unavailable"),
            (lambda raw: raw["tables"][1]["rows"][0].__setitem__(5, "男、其他"), "needs_clarification"),
            (lambda raw: raw["tables"][1]["rows"][1].__setitem__(3, "未知控件"), "unsupported"),
        ):
            raw = import_template_source()
            change(raw)
            with self.subTest(expected=expected, raw=raw):
                result = EXCEL.extract_excel_requirements(raw)
                self.assertEqual(result["status"], expected, result)
                self.assertEqual(len(EXCEL.excel_proposal_ir(result, compact_host())["plan_items"]), 1)
        for change in (
            lambda raw: raw.update(sheet_name="不能同时出现单表范围"),
            lambda raw: raw["tables"].append(deepcopy(raw["tables"][0])),
        ):
            raw = import_template_source()
            change(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                EXCEL.extract_excel_requirements(raw)

    def test_explicit_spec_preserves_configuration_order_locations_and_unknown_required(self):
        raw = source()
        before = deepcopy(raw)
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["locations"], ["字段说明!A2", "字段说明!A3", "字段说明!A4"])
        self.assertEqual(result["fields"], [
            {"label": "员工姓名", "component_name": "Input", "required": True,
             "properties": {"description": "与证件一致"}},
            {"label": "性别", "component_name": "SelectSingle", "required": False,
             "options": [{"label": "男", "value": "男"}, {"label": "女", "value": "女"}]},
            {"label": "申请说明", "component_name": "Input.TextArea"},
        ])
        self.assertEqual(raw, before)

    def test_data_samples_only_provide_type_hints(self):
        result = EXCEL.extract_excel_requirements(data_source())
        self.assertEqual(result["fields"], [
            {"label": "姓名", "component_name": "Input"},
            {"label": "手机号", "component_name": "Input"},
            {"label": "金额", "component_name": "NumberPicker"},
        ])
        self.assertEqual(result["locations"], ["字段说明!A1", "字段说明!B1", "字段说明!C1"])

    def test_vertical_field_spec_extracts_activity_information_labels_in_order(self):
        raw = source(
            sheet_name="活动信息", table_kind="vertical_field_spec", header_row=3,
            columns=["A"], rows=[
                ["活动名称"], ["活动主题"], ["主办单位"], ["活动时间"], ["活动地点"],
                ["报名截止时间"], ["计划人数上限"], ["报名联系人"], ["联系电话"], ["报名费用（元/人）"],
            ],
        )
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual([field["label"] for field in result["fields"]], [
            "活动名称", "活动主题", "主办单位", "活动时间", "活动地点", "报名截止时间",
            "计划人数上限", "报名联系人", "联系电话", "报名费用（元/人）",
        ])
        self.assertEqual(result["locations"], [
            f"活动信息!A{row}" for row in range(3, 13)
        ])

    def test_vertical_field_spec_does_not_drop_unmapped_cells(self):
        raw = source(sheet_name="活动信息", table_kind="vertical_field_spec", header_row=3,
                     columns=["A", "B"], rows=[["活动名称", ""], ["主办单位", "用户填写"]])
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("字段名称列以外", result["question"])

    def test_incomplete_ambiguous_and_unsupported_material_never_becomes_partial_ready(self):
        cases = [
            (source(complete=False), "unavailable"),
            (source(columns=["姓名", "姓名"], rows=[["张三", "李四"]], table_kind="data_table"), "needs_clarification"),
            (source(columns=["姓名", ""], rows=[["张三", ""]], table_kind="data_table"), "needs_clarification"),
            (source(rows=[["部门", "下拉单选", "是", "研发、销售", ""]]), "needs_clarification"),
            (source(rows=[["姓名", "单行文本", "自动判断", "", ""]]), "needs_clarification"),
            (source(rows=[["姓名", "未知控件", "是", "", ""]]), "unsupported"),
            (source(columns=["字段名称", "类型", "监控字段"], rows=[["姓名", "单行文本", "身份"]]), "unsupported"),
            (source(rows=[["姓名", "单行文本", "是", "", "=SOME_FORMULA()"]]), "unsupported"),
            (source(rows=[]), "needs_clarification"),
        ]
        for raw, status in cases:
            with self.subTest(raw=raw):
                result = EXCEL.extract_excel_requirements(raw)
                self.assertEqual(result["status"], status)
                ir = EXCEL.excel_proposal_ir(result, compact_host())
                self.assertEqual(len(ir["plan_items"]), 1)
                self.assertNotEqual(ir["plan_items"][0]["capability"], "proposal.begin")

    def test_invalid_cells_or_hints_are_explicit_errors(self):
        for raw in (
            source(rows=[["缺列"]]),
            data_source(type_hints=[{"column_index": 3, "component_name": "Input", "reason": "无此列"}]),
            data_source(type_hints=[{"column_index": 0, "component_name": "CustomText", "reason": "不能取代字段"}]),
            source(type_hints=[{"column_index": 0, "component_name": "Input", "reason": "不覆盖说明表"}]),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                EXCEL.extract_excel_requirements(raw)

    def test_explicit_option_codes_and_empty_row_positions_are_preserved(self):
        raw = source(header_row=3, start_column=3, rows=[
            ["部门", "下拉单选", "是", "研发=001；销售=002", ""], ["", "", "", "", ""],
            ["备注", "多行文本", "", "", ""],
        ])
        result = EXCEL.extract_excel_requirements(raw)
        self.assertEqual(result["locations"], ["字段说明!C4", "字段说明!C6"])
        self.assertEqual(result["fields"][0]["options"], [
            {"label": "研发", "value": "001"}, {"label": "销售", "value": "002"}])

    def test_identity_allocation_avoids_existing_names_refs_and_helper_database_names(self):
        host = compact_host()
        host["currentSchema"]["fields"][0].update(id="excel_1", clientRef="excel_2")
        host["currentSchema"]["fields"][0]["props"]["name"] = "field_1"
        result = EXCEL.extract_excel_requirements(source(rows=[
            ["姓名", "单行文本", "", "", ""], ["分组线", "分割线", "", "", ""],
        ]))
        ir = EXCEL.excel_proposal_ir(result, host)
        fields = [item["slots"] for item in ir["plan_items"][1:]]
        self.assertEqual(fields[0]["name"], "field_2")
        self.assertEqual([field["client_ref"] for field in fields], ["excel_3", "excel_4"])
        self.assertNotIn("name", fields[1])


from workflow_fixtures import WorkflowTestCase, plan
from test_capability_profile import host as profile_host


class ExcelRegisteredWorkflowTests(WorkflowTestCase):
    async def test_import_template_delivers_all_five_ordered_fields_with_source_names(self):
        raw = import_template_source()
        context = profile_host()
        context["currentSchema"]["fields"] = []
        context["canvas"]["isBlank"] = True
        before = deepcopy((raw, context))
        result, run = await self.run_workflow(plan(intent="form_creation", excel_source=raw), [],
            context=context, user_input={"original_request": "排除子表单容器，按工作表顺序导入所有字段，保留按钮。",
                                         "excel_source": deepcopy(raw)})
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        actions = proposal["actions"]
        self.assertEqual([action["payload"]["componentName"] for action in actions],
                         ["Input", "Radio.Group", "Input.TextArea", "Input", "CustomButton"])
        self.assertEqual([action["payload"]["props"]["label"] for action in actions],
                         ["示例：姓名", "性别", "工作内容", "公司名称", "示例：确认"])
        self.assertEqual([action["payload"]["props"]["name"] for action in actions[:4]],
                         ["xm", "sb", "gznr", "gsmc"])
        self.assertNotIn("name", actions[4]["payload"]["props"])
        self.assertEqual(actions[1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "0"}, {"label": "女", "value": "1"}])
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-create-confirm")
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(len(run.delivered), 1)
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual((raw, context), before)


if __name__ == "__main__":
    unittest.main()
