"""Ordinary requests and attachment ranges stay separate in the registered workflow."""
from copy import deepcopy

from workflow_fixtures import WorkflowTestCase, creation, item, plan
from test_capability_profile import host


class RequirementSourceTests(WorkflowTestCase):
    async def test_plain_approval_can_clarify_business_scope_without_attachment_read(self):
        question = "哪些审批字段需要保留？"
        fields = [("审批事项", "Input"), ("申请部门", "DepartmentSelect"), ("申请人", "PersonSelect"),
                  ("审批意见", "Input.TextArea"), ("审批日期", "DatePicker"), ("审批状态", "SelectSingle")]
        resolved = plan(*(item(label=label, component=component) for label, component in fields), intent="form_creation")
        responses = [resolved, *[creation(label, component, **({"options": [{"label": "待审批", "value": "1"},
            {"label": "已审批", "value": "2"}]} if component == "SelectSingle" else {})) for label, component in fields]]
        result, run = await self.run_workflow(plan(intent="form_creation", question=question), responses,
            answers=[{"kind": "text", "text": "全部"}], user_input="生成一个审批表")
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], [f[0] for f in fields])
        self.assertEqual([a["payload"]["componentName"] for a in proposal["actions"]], [f[1] for f in fields])
        self.assertIsNone(run.step.document_evidence)
        self.assertEqual(run.evidence_calls, [])
        run.step.clarification.request.assert_awaited_once()
        self.assertEqual(run.calls[1]["input_data"]["user_input"]["clarification_answer"]["text"], "全部")
        self.assertNotIn("工作表", proposal["summary"])

    async def test_plain_creation_never_requests_or_reads_missing_xlsx(self):
        for request in ("生成一个学生表", "新增上传附件字段"):
            result, run = await self.run_workflow(plan(item()), [creation(required=False)], user_input=request)
            self.assertEqual(result["output"]["form_proposal"]["status"], "ready", result)
            self.assertEqual(run.evidence_calls, [])
            run.step.clarification.request.assert_not_awaited()
            self.assertTrue(all("excel_source" not in call["input_data"] for call in run.calls))

    async def test_explicit_unavailable_xlsx_keeps_source_failure_without_partial_fields(self):
        from test_excel_requirements import source
        raw = source(status="unavailable", question="当前未能读取完整字段内容。")
        result, run = await self.run_workflow(plan(intent="form_creation", excel_source=raw), [])
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "unsupported", result)
        self.assertNotIn("actions", proposal)
        self.assertIn("EXCEL", str(proposal["diagnostics"]))
        run.step.clarification.request.assert_not_awaited()

    async def test_complete_json_material_retains_order_names_options_and_source(self):
        from test_json_requirements import source
        raw = source({"fields": [{"componentName": "Input", "props": {"label": "学号", "name": "student_no"}},
                                 {"componentName": "Radio.Group", "props": {"label": "类别", "name": "category",
                                  "options": [{"label": "在校", "value": "01"}, {"label": "毕业", "value": "0"}]}}]},
                     request_intent="form_creation")
        before = deepcopy(raw)
        result, run = await self.run_workflow(plan(intent="form_creation", json_source=raw), [],
            user_input={"original_request": "根据完整JSON字段材料生成表单", "json_source": deepcopy(raw)})
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual(raw, before)
        self.assertTrue(proposal["actions"])
        self.assertEqual(len(run.calls), 1)
        run.step.clarification.request.assert_not_awaited()
