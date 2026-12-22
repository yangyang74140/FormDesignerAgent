"""Native same-question custom fields use the registered workflow and current grants."""
from copy import deepcopy
import json
from unittest.mock import AsyncMock

from workflow_fixtures import WorkflowTestCase, creation, item, plan
from test_capability_profile import host, restrict


class FieldEntryTests(WorkflowTestCase):
    async def test_custom_title_and_type_submit_together_and_generate_stable_name(self):
        context = host()
        restrict(context, {"components": {"Upload": {"create": None}}})
        work = plan(item(label=None, component=None))
        run = self.runner(work, [creation("家属联系人", "Input", required=False)], context=context)
        async def answer(**kwargs):
            question, = kwargs["questions"]
            custom = question["options"][-1]
            self.assertEqual(custom["label"], "自定义")
            self.assertFalse(custom["selectable"])
            self.assertTrue(all(option["label"] != "附件" for option in custom["children"]))
            type_id = next(option["id"] for option in custom["children"] if option["id"].endswith(":component:Input"))
            return {"kind": "group", "answers": {question["id"]: {"kind": "text", "text": json.dumps({
                "schema": "form_field.custom.v1", "title": "家属联系人", "typeOptionId": type_id})}}}
        run.step.clarification.request_group = AsyncMock(side_effect=answer)
        result = await self.finish(run)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        props = proposal["actions"][0]["payload"]["props"]
        self.assertEqual(props["label"], "家属联系人")
        self.assertRegex(props["name"], r"^jslxr_[a-z0-9]{4}$")
        run.step.clarification.request_group.assert_awaited_once()
        run.step.clarification.request.assert_not_awaited()
        self.assertEqual(len(run.delivered), 1)

    async def test_named_type_question_preserves_other_fields_and_order(self):
        run = self.runner(plan(item(label="采购事项", component=None), item(label="采购物品", component="Input")),
            [creation("采购事项", "Input.TextArea", required=True), creation("采购物品", required=False)])
        run.step.clarification.request_group = AsyncMock(return_value={"kind": "group", "answers": {
            "component_01:identity:control": {"kind": "selected", "selected_option_id": "component:Input.TextArea"}}})
        result = await self.finish(run)
        self.assertEqual(result["status"], "completed", result)
        proposal = result["output"]["form_proposal"]
        self.assertEqual(proposal["status"], "ready", result)
        self.assertEqual([a["payload"]["props"]["label"] for a in proposal["actions"]], ["采购事项", "采购物品"])
        self.assertEqual([a["payload"]["componentName"] for a in proposal["actions"]], ["Input.TextArea", "Input"])
