"""Reuse the registered four-stage runner without inheriting its test cases."""
from copy import deepcopy
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from compiler_package import load_compiler_module
import test_component_workflow as _workflow_tests
from test_component_workflow import creation, fragment, item, plan

workflow = load_compiler_module("component_workflow")


class WorkflowTestCase(IsolatedAsyncioTestCase):
    runner = _workflow_tests.ComponentWorkflowTests.runner
    run_step = _workflow_tests.ComponentWorkflowTests.run_step
    finish = _workflow_tests.ComponentWorkflowTests.finish

    async def run_workflow(self, work_plan, responses=(), *, context=None, answers=(), user_input="整理表单配置"):
        run = self.runner(work_plan, responses, context=context, answers=answers)
        run.step.inputs = deepcopy(user_input)
        result = await self.finish(run)
        return result, run


def native_context(generate, *, run_id="11111111-2222-4333-8444-555555555555"):
    return SimpleNamespace(run_id=run_id,
                           native_capability=SimpleNamespace(generate=AsyncMock(side_effect=generate)))
