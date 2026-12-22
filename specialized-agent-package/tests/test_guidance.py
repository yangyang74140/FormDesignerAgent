"""Scenario recommendations and checkpoint-safe native clarification."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from compiler_package import load_fixture_compiler_module as load_compiler_module
from test_form_proposal import compile_items

guidance = load_compiler_module("guidance")


def scenario():
    return {"capability": "proposal.needs_clarification", "slots": {
        "summary": "需要明确审批用途。", "question": "你希望生成哪类审批表单？",
        "scenario_options": [
            {"label": "请假审批表单", "description": "记录请假类型、时间和原因。"},
            {"label": "采购审批表单", "description": "记录采购物品、数量和预算。"},
            {"label": "报销审批表单", "description": "记录费用类型、金额和日期。"},
        ],
    }}


class GuidanceTests(unittest.IsolatedAsyncioTestCase):
    def context(self, *answers):
        return SimpleNamespace(
            inputs={"original_input": "生成一个审批表单", "proposal": compile_items([scenario()])},
            clarification=SimpleNamespace(request=AsyncMock(side_effect=list(answers))),
        )

    def test_four_options_are_compiled_without_actions(self):
        proposal = compile_items([scenario()])
        self.assertEqual([o["label"] for o in proposal["clarificationOptions"]],
                         ["请假审批表单", "采购审批表单", "报销审批表单", "其他"])
        self.assertEqual(len({o["id"] for o in proposal["clarificationOptions"]}), 4)
        self.assertNotIn("actions", proposal)
        self.assertNotIn("presentation", proposal)

    def test_invalid_recommendations_fail_closed(self):
        for options in ([], [{"label": "x", "description": "x"}] * 3,
                        [{"label": "其他", "description": "x"}] * 3,
                        [{"label": "x", "description": ""}] * 3):
            item = scenario()
            item["slots"]["scenario_options"] = options
            with self.subTest(options=options), self.assertRaises(ValueError):
                compile_items([item])
        item = scenario()
        item["slots"]["choices"] = ["重复菜单"]
        with self.assertRaises(ValueError):
            compile_items([item])
