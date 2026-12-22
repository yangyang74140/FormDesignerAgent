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


class ExcelPipelineTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        compact.RealDemandPipelineTests.setUpClass.__func__(cls)

    def context(self, materials, host=None, intent="根据上传的xlsx生成表单"):
        context = SimpleNamespace(
            inputs=intent, context=host or compact_host(), event_publisher=AsyncMock(),
            clarification=SimpleNamespace(request=AsyncMock()),
        )
        sources = iter(materials)

        async def generate(**kwargs):
            self.assertEqual(kwargs["output_type"], "internal")
            self.assertIn("excel_source", kwargs["allowed_capabilities"][0]["slots_schema"]["properties"])
            return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                "components": [], "properties": [], "node_ids": [], "knowledge_only": True,
                "excel_source": next(sources),
            }}, None)

        context.native_capability = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        return context

    async def test_parsed_text_example_reaches_final_field_proposal_without_raw_workbook(self):
        import json
        host = compact_host()
        before = deepcopy(host)

        async def generate(**kwargs):
            example = next(item for item in kwargs["examples"]
                           if isinstance(item["input"], dict)
                           and item["input"].get("user_request") == "根据上传的导入表追加字段")
            rules = "\n".join(kwargs["prompt_rules"])
            self.assertIn("不能因为字段标题以“示例：”开头", rules)
            self.assertIn("字段长度是来源信息，不是必填配置", rules)
            self.assertEqual(kwargs["input_data"]["user_input"], example["input"])
            return kwargs["compiler"](deepcopy(example["output"]), None)

        context = SimpleNamespace(context=host, event_publisher=AsyncMock(),
            clarification=SimpleNamespace(request=AsyncMock()),
            native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
        # The fixture represents model-visible parsed text, not a platform attachment API.
        context.inputs = {
            "user_request": "根据上传的导入表追加字段",
            "native_parsed_material": "文件：表单导入.xlsx；工作表：主表；完整选定范围A1:F4。\n"
                "|数据库表名|字段名称|数据库字段名称|字段类型|字段长度|选项|\n"
                "|---|---|---|---|---|---|\n"
                "|hlaiscbdcs|测试导入的数据|test123|多行文本|2000||\n"
                "|hlaiscbdcs|123465|time111|时间|||\n"
                "|hlaiscbdcs|示例：入职日期|example_date|日期|||",
        }
        for handler in (self.agent.analyze_form_requirement, self.agent.prepare_form_requirement,
                        self.agent.collect_guidance, self.agent.analyze_confirmed_requirement,
                        self.agent.prepare_confirmed_requirement):
            result = await handler(context)
            self.assertEqual(result["status"], "completed", result)
            context.inputs = json.loads(json.dumps(result["output"], ensure_ascii=False))
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["presentation"]["kind"], "shared.form-change-confirm")
        self.assertEqual([a["payload"]["componentName"] for a in proposal["actions"]],
                         ["Input.TextArea", "TimePicker", "DatePicker"])
        self.assertEqual([a["payload"]["props"] for a in proposal["actions"]],
                         [{"label": "测试导入的数据", "name": "test123"},
                          {"label": "123465", "name": "time111"},
                          {"label": "示例：入职日期", "name": "example_date"}])
        self.assertEqual(set(result["output"]), {"form_proposal"})
        self.assertEqual(context.context, before)
        context.native_capability.generate.assert_awaited_once()
        context.clarification.request.assert_not_awaited()
        context.event_publisher.assert_awaited_once()

    async def test_incomplete_selected_content_blocks_whole_batch_without_business_questions(self):
        for multiple in (False, True):
            with self.subTest(multiple=multiple):
                raw = import_template_source() if multiple else source(complete=False)
                if multiple:
                    raw["tables"][1]["complete"] = False
                context = self.context([raw])
                before = deepcopy(context.context)
                prepared = await self.agent.prepare_form_requirement(context)
                self.assertEqual(prepared["status"], "completed", prepared)
                proposal = prepared["output"]["proposal"]
                self.assertEqual(proposal["status"], "unsupported", proposal)
                self.assertNotIn("actions", proposal)
                self.assertNotIn("question", proposal)
                self.assertIn("完整表头或全部字段定义", proposal["summary"])
                self.assertIn("无需", proposal["summary"])
                self.assertEqual(proposal["diagnostics"][0]["code"], "EXCEL_CONTENT_INCOMPLETE")
                extraction = next(d for d in prepared["output"]["diagnostics"]
                                  if d.get("code") == "EXCEL_REQUIREMENTS_EXTRACTED")
                self.assertEqual(extraction["requirementStatus"], "unavailable")
                self.assertFalse(extraction["sourceComplete"])
                context.inputs = prepared["output"]
                collected = await self.agent.collect_guidance(context)
                self.assertEqual(collected["status"], "completed", collected)
                context.inputs = collected["output"]
                delivered = await self.agent.generate_confirmed_proposal(context)
                self.assertEqual(delivered["display_summary"], proposal["summary"])
                self.assertEqual(context.context, before)
                context.native_capability.generate.assert_awaited_once()
                context.clarification.request.assert_not_awaited()
                context.event_publisher.assert_awaited_once()

    async def test_uploaded_template_compiles_five_flat_components_with_real_profile(self):
        raw = import_template_source()
        context = self.context([raw], intent="按模板各工作表生成组件，除去子表单容器")
        before = deepcopy(context.context)
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        proposal = prepared["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        actions = proposal["actions"]
        self.assertEqual([a["payload"]["componentName"] for a in actions],
                         ["Input", "Radio.Group", "Input.TextArea", "Input", "CustomButton"])
        self.assertEqual([a["payload"]["props"].get("name") for a in actions],
                         ["xm", "sb", "gznr", "gsmc", None])
        self.assertEqual(actions[1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "0"}, {"label": "女", "value": "1"}])
        for action in actions:
            self.assertEqual(action["action"], "form.add_component")
            self.assertEqual(action["payload"]["target"]["kind"], "root")
            self.assertNotIn("required", action["payload"]["props"])
            self.assertLessEqual(set(action["payload"]["props"]), {"label", "name", "options"})
        self.assertEqual(prepared["output"]["original_input"]["excel_source"], raw)
        self.assertIn("不创建子表单容器", proposal["summary"])
        self.assertIn("不写入画布", proposal["summary"])
        self.assertEqual(context.context, before)
        context.native_capability.generate.assert_awaited_once()

    async def test_flattened_template_name_conflicts_are_not_renamed_or_partially_applied(self):
        raw = import_template_source()
        raw["tables"][1]["rows"][1][2] = "xm"
        context = self.context([raw])
        result = await self.agent.generate_form_proposal(context, publish=False)
        self.assertNotEqual(result.get("output", {}).get("form_proposal", {}).get("status"), "ready", result)
        self.assertNotIn("actions", result.get("output", {}).get("form_proposal", {}))
        self.assertIn("重复", str(result))

    async def test_template_option_clarification_retains_every_sheet_and_explicit_name(self):
        raw = import_template_source()
        raw["tables"][1]["rows"][0][5] = "男、其他"
        corrected = deepcopy(raw)
        corrected["tables"][1]["rows"][0][5] = "0:男\n2:其他"
        context = self.context([raw, corrected])
        context.clarification.request.return_value = {"kind": "text", "text": "男保存0，其他保存2"}
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["output"]["proposal"]["status"], "needs_clarification", prepared)
        self.assertNotIn("actions", prepared["output"]["proposal"])
        context.inputs = prepared["output"]
        collected = await self.agent.collect_guidance(context)
        context.inputs = collected["output"]
        validated = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(validated["status"], "completed", validated)
        proposal = validated["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(len(proposal["actions"]), 5)
        self.assertEqual(proposal["actions"][1]["payload"]["props"]["name"], "sb")
        self.assertEqual(proposal["actions"][1]["payload"]["props"]["options"],
                         [{"label": "男", "value": "0"}, {"label": "其他", "value": "2"}])
        followup = context.native_capability.generate.await_args.kwargs["input_data"]["user_input"]
        self.assertEqual(followup["original_request"]["excel_source"], raw)

    async def test_spec_compiles_all_fields_without_second_model_or_host_mutation(self):
        context = self.context([source()])
        before = deepcopy(context.context)
        result = await self.agent.prepare_form_requirement(context)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]],
                         ["员工姓名", "性别", "申请说明"])
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["description"], "与证件一致")
        self.assertNotIn("required", proposal["actions"][2]["payload"]["props"])
        self.assertIn("excel_source", result["output"]["original_input"])
        self.assertEqual(context.context, before)
        context.native_capability.generate.assert_awaited_once()
        context.event_publisher.assert_not_awaited()

    async def test_pipeline_checkpoint_preserves_excel_and_confirmed_answers_without_reanalysis(self):
        import json
        raw = source(rows=[["部门", "下拉单选", "是", "研发、销售", ""]])
        corrected = deepcopy(raw)
        corrected["rows"][0][3] = "研发=dev；销售=sales"
        context = self.context([raw, corrected])
        context.inputs = json.loads(json.dumps((await self.agent.analyze_form_requirement(context))["output"]))
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["output"]["proposal"]["status"], "needs_clarification", prepared)
        self.assertEqual(prepared["output"]["original_input"]["excel_source"], raw)
        context.native_capability.generate.assert_awaited_once()
        context.inputs = {**prepared["output"], "answer": {"kind": "text", "text": "研发保存dev，销售保存sales"}}
        analyzed = await self.agent.analyze_confirmed_requirement(context)
        context.inputs = json.loads(json.dumps(analyzed["output"]))
        validated = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(validated["status"], "completed", validated)
        proposal = validated["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["options"],
                         [{"label": "研发", "value": "1"}, {"label": "销售", "value": "2"}])
        self.assertEqual(context.native_capability.generate.await_count, 2)

    async def test_data_does_not_turn_samples_into_options_defaults_or_required(self):
        context = self.context([data_source()])
        result = await self.agent.generate_form_proposal(context, publish=False)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([a["payload"]["componentName"] for a in proposal["actions"]],
                         ["Input", "Input", "NumberPicker"])
        for action in proposal["actions"]:
            self.assertEqual(set(action["payload"]["props"]), {"label", "name"})

    async def test_missing_type_uses_native_completion_and_keeps_other_fields(self):
        raw = source(rows=[["姓名", "", "是", "", ""], ["备注", "多行文本", "", "", ""]])
        context = self.context([raw])
        context.clarification.request.return_value = {"kind": "selected", "selected_option_id": "component:Input"}
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["status"], "completed", prepared)
        self.assertEqual(prepared["output"]["proposal"]["clarificationKind"], "form_completion")
        context.inputs = prepared["output"]
        collected = await self.agent.collect_guidance(context)
        self.assertEqual(collected["status"], "completed", collected)
        context.inputs = collected["output"]
        result = await self.agent.generate_confirmed_proposal(context)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], ["姓名", "备注"])
        self.assertTrue(proposal["actions"][0]["payload"]["props"]["required"])
        self.assertNotIn("required", proposal["actions"][1]["payload"]["props"])
        context.native_capability.generate.assert_awaited_once()
        context.clarification.request.assert_awaited_once()
        context.event_publisher.assert_awaited_once()

    async def test_missing_codes_preserves_source_through_business_answer(self):
        raw = source(rows=[["部门", "下拉单选", "是", "研发、销售", ""]])
        corrected = deepcopy(raw)
        corrected["rows"][0][3] = "研发=dev；销售=sales"
        context = self.context([raw, corrected])
        context.clarification.request.return_value = {"kind": "text", "text": "研发保存dev，销售保存sales"}
        prepared = await self.agent.prepare_form_requirement(context)
        self.assertEqual(prepared["output"]["proposal"]["status"], "needs_clarification")
        context.inputs = prepared["output"]
        collected = await self.agent.collect_guidance(context)
        context.inputs = collected["output"]
        validated = await self.agent.prepare_confirmed_requirement(context)
        self.assertEqual(validated["status"], "completed", validated)
        proposal = validated["output"]["proposal"]
        self.assertEqual(proposal["status"], "ready", proposal)
        self.assertEqual(proposal["actions"][0]["payload"]["props"]["options"],
                         [{"label": "研发", "value": "1"}, {"label": "销售", "value": "2"}])
        followup = context.native_capability.generate.await_args.kwargs["input_data"]["user_input"]
        self.assertEqual(followup["original_request"]["excel_source"]["rows"], raw["rows"])

    async def test_unavailable_and_removed_create_grant_never_deliver_actions(self):
        context = self.context([{"status": "unavailable", "request_intent": "form_creation",
                                 "question": "未能读取附件完整表头，请重新上传可解析的xlsx。"}])
        result = await self.agent.generate_form_proposal(context, publish=False)
        self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported")
        self.assertNotIn("actions", result["output"]["form_proposal"])
        host = compact_host()
        host["capabilities"]["restrictions"] = {"capabilities": {"components": {"Input": {"create": None}}}}
        context = self.context([source()], host)
        result = await self.agent.generate_form_proposal(context, publish=False)
        self.assertEqual(result["output"]["form_proposal"]["status"], "unsupported", result)
        self.assertNotIn("actions", result["output"]["form_proposal"])

    async def test_blank_canvas_field_addition_keeps_existing_creation_confirmation(self):
        host = compact_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        host["selection"] = {}
        raw = source(request_intent="field_change", rows=[["姓名", "单行文本", "是", "", ""]])
        context = self.context([raw], host, "根据xlsx新增字段")
        prepared = await self.agent.prepare_form_requirement(context)
        proposal = prepared["output"]["proposal"]
        self.assertEqual(proposal["clarificationKind"], "form_creation_required", proposal)
        self.assertNotIn("actions", proposal)
        self.assertEqual(proposal["fieldClarification"]["fields"][0]["label"], "姓名")

    async def test_range_question_precedes_blank_canvas_creation_confirmation(self):
        host = compact_host()
        host["currentSchema"]["fields"] = []
        host["canvas"]["isBlank"] = True
        raw = {"status": "needs_clarification", "request_intent": "field_change",
               "question": "有员工和客户两个工作表，要使用哪一个？"}
        context = self.context([raw], host, "根据xlsx新增字段")
        result = await self.agent.prepare_form_requirement(context)
        proposal = result["output"]["proposal"]
        self.assertEqual(proposal["clarificationKind"], "other", proposal)
        self.assertEqual(proposal["question"], raw["question"])
        self.assertNotIn("fieldClarification", proposal)
        self.assertNotIn("actions", proposal)

    async def test_frozen_excel_material_cannot_fall_back_to_non_attachment_generation(self):
        context = self.context([])
        context.inputs = {"original_request": "根据xlsx生成表单", "excel_source": source()}

        async def generate(**kwargs):
            return kwargs["compiler"]({"capability": "form.requirements.analyze", "slots": {
                "components": ["Input"], "properties": [], "node_ids": [],
            }}, None)

        context.native_capability.generate.side_effect = generate
        result = await self.agent.generate_form_proposal(context, publish=False)
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["error_code"], "form_requirement_analysis_failed")
        self.assertNotIn("output", result)
        context.native_capability.generate.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
