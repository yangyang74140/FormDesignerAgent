"""Local Mock measurements, not platform latency or token measurements.

Run: python3 -B specialized-agent-package/tests/benchmark_workflow_efficiency.py
"""
import argparse
import asyncio
import json
from statistics import median
from time import perf_counter
from unittest.mock import AsyncMock, patch

from compiler_package import load_compiler_module
from test_capability_profile import host, policy
from workflow_fixtures import WorkflowTestCase, creation, fragment, item, plan, workflow

checkpoints = load_compiler_module("work_checkpoint")
proposal = load_compiler_module("proposal")


class Waiting(Exception):
    pass


def edge_scenario(kind):
    complete = {"configuration_complete": True} if "configuration_complete" in workflow._ITEM_SCHEMA["properties"] else {}
    if kind in {"resume", "authorization_change"}:
        currents = [item(label="电话", properties=["required"],
            confirmed=[{"property": "required", "value": True}], **complete),
            item("property_changes", "原姓名", "Input", "existing", ["required"], **complete)]
        responses = ([] if complete else [creation(label="电话", required=True)]) + [fragment(
            "proposal.needs_clarification", summary="需要明确必填设置", question="原姓名字段必填吗？")]
        return plan(*currents), responses, host()
    if kind == "invalid_value":
        current = item("property_changes", "原姓名", "Input", "existing", ["label"],
            confirmed=[{"property": "label", "value": ""}], **complete)
        return plan(current), [fragment("form.property.change", node_id="existing",
            property="label", operation="set", value="")], host()
    context = host()
    draft = proposal.compile_form_proposal({"plan_items": [
        {"capability": "proposal.begin", "slots": {"summary": "新增电话", "request_intent": "field_change",
            "mode": "append", "result_kind": "form_fields"}},
        {"capability": "form.field.define", "slots": {"label": "电话", "name": "phone",
            "client_ref": "phone", "component_name": "Input"}},
    ]}, context)["output"]["form_proposal"]
    context["proposalDraft"] = draft
    current = item("property_changes", "电话", "Input", properties=["label"],
        confirmed=[{"property": "label", "value": "联系电话"}], **complete)
    return plan(current, base_proposal_id=draft["proposalId"]), [fragment("proposal.begin",
        summary="修改标题", result_kind="form_changes", mode="append", request_intent="field_change",
        draft_revision={"proposal_id": draft["proposalId"], "updates": [{
            "action_id": draft["actions"][0]["actionId"], "payload": {"props": {"label": "联系电话"}}}],
            "remove_action_ids": []})], context


def scenario(kind, size):
    context = host()
    scoped = "shared_requirements" in workflow._PLAN_SCHEMA["properties"]
    complete = "configuration_complete" in workflow._ITEM_SCHEMA["properties"]
    items, responses = [], []
    for index in range(size):
        label, node = f"字段{index + 1}", f"node-{index + 1}"
        known = [{"property": "required", "value": True}]
        extra = {"configuration_complete": True} if complete else {}
        if kind in {"create", "semantic"}:
            current = item(label=label, properties=["required"], confirmed=known,
                           **(extra if kind == "create" else {}))
            responses.append(creation(label=label, required=True))
        else:
            context["currentSchema"]["fields"].append({"id": node, "componentName": "Input",
                "props": {"label": label, "name": f"field_{index}", "placeholder": "当前提示"}})
            context["nodePolicies"][node] = policy("Input")
            operation = "property_changes" if kind == "property" else "property_query"
            prop = "required" if kind == "property" else "placeholder"
            current = item(operation, label, "Input", node, [prop],
                           confirmed=known if kind == "property" else [], **extra)
            responses.append(fragment("form.property.change", node_id=node, property=prop,
                operation="set", value=True) if kind == "property" else
                fragment("form.property.query", node_id=node, property=prop))
        items.append(current)
    if kind == "description":
        items = [item("component_description", None, "Input", properties=["placeholder"])]
        responses = [fragment("form.component.describe", component_name="Input", property="placeholder")]
    return plan(*items, **({"shared_requirements": "保留原顺序，不修改其他字段。"} if scoped else {})), responses, context


def request_bytes(request):
    payload = {key: value for key, value in request.items() if key != "compiler"}
    return len(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode())


async def measure(kind, size):
    harness = WorkflowTestCase()
    edge = kind in {"resume", "authorization_change", "revision", "invalid_value"}
    work_plan, responses, context = edge_scenario(kind) if edge else scenario(kind, size)
    run = harness.runner(work_plan, responses, context=context)
    run.step.inputs = ("把待确认电话标题改为联系电话" if kind == "revision" else
        "将原姓名字段标题设为空" if kind == "invalid_value" else
        "新增必填电话字段；调整原姓名的必填设置，具体值待确认" if edge else
        "说明单行文本的占位提示规则，不读取当前值" if kind == "description" else
        "；".join(f"查询字段{i + 1}的占位提示" if kind == "query" else
                 f"将字段{i + 1}设为必填" if kind == "property" else
                 f"新增字段{i + 1}，使用单行文本并设为必填" for i in range(size)))
    saved_bytes, save_ms, load_ms, budget_ms, checkpoint_ms = 0, 0.0, 0.0, 0.0, 0.0
    saves, loads = 0, 0
    save, load = run.step.checkpoint_store.save, run.step.checkpoint_store.load
    budget = workflow._budget
    checkpoint_save = checkpoints.WorkCheckpoint.save

    async def recording_checkpoint(runtime):
        nonlocal checkpoint_ms
        start = perf_counter()
        try:
            return await checkpoint_save(runtime)
        finally:
            checkpoint_ms += (perf_counter() - start) * 1000

    async def recording_save(**kwargs):
        nonlocal saves, saved_bytes, save_ms
        saves += 1
        saved_bytes += len(json.dumps(kwargs["output"], ensure_ascii=False).encode())
        start = perf_counter()
        try:
            return await save(**kwargs)
        finally:
            save_ms += (perf_counter() - start) * 1000

    async def recording_load(**kwargs):
        nonlocal loads, load_ms
        loads += 1
        start = perf_counter()
        try:
            return await load(**kwargs)
        finally:
            load_ms += (perf_counter() - start) * 1000

    def recording_budget(value):
        nonlocal budget_ms
        start = perf_counter()
        try:
            return budget(value)
        finally:
            budget_ms += (perf_counter() - start) * 1000

    run.step.checkpoint_store.save, run.step.checkpoint_store.load = recording_save, recording_load
    start = perf_counter()
    with patch.object(workflow, "_budget", recording_budget), patch.object(
            checkpoints.WorkCheckpoint, "save", recording_checkpoint):
        if kind in {"resume", "authorization_change"}:
            await harness.run_step(run, workflow.WORK_PLAN_STEP)
            run.step.clarification.request = AsyncMock(side_effect=Waiting())
            for attempt in range(2):
                try:
                    await harness.run_step(run, workflow.PROCESS_STEP)
                except Waiting:
                    prompt = run.step.clarification.request.await_args.kwargs
                    run.step.resume_metadata = {"clarification_key": prompt["key"]}
                    if attempt == 0:
                        calls_before_replay = len(run.calls)
                    elif len(run.calls) != calls_before_replay:
                        raise AssertionError("waiting replay repeated completed generation")
                else:
                    raise AssertionError("expected native waiting checkpoint")
            run.step.clarification.request.side_effect = None
            run.step.clarification.request.return_value = {"kind": "text", "text": "必填"}
            if kind == "authorization_change":
                run.step.context["nodePolicies"]["existing"]["canModify"] = False
            for key in run.keys[1:]:
                result = await harness.run_step(run, key)
                if result.get("status") != "completed":
                    break
        else:
            result = await harness.finish(run)
    elapsed = (perf_counter() - start) * 1000
    output = (result.get("output") or {}).get("form_proposal", {})
    status = output.get("status", result.get("status"))
    expected = "unsupported" if kind in {"query", "invalid_value"} else (
        "failed" if kind == "authorization_change" else "no_change" if kind == "description" else "ready")
    if status != expected:
        raise AssertionError(result)
    if expected != "ready" and output.get("actions"):
        raise AssertionError("failed work returned actions")
    return {"case": kind, "size": size, "status": status,
        "native_calls": len(run.calls) + len(run.evidence_calls),
        "request_bytes": sum(map(request_bytes, [*run.calls, *run.evidence_calls])),
        "checkpoint_saves": saves, "checkpoint_loads": loads, "checkpoint_bytes": saved_bytes,
        "checkpoint_ms": round(checkpoint_ms, 3), "checkpoint_load_ms": round(load_ms, 3),
        "checkpoint_store_ms": round(save_ms, 3), "budget_ms": round(budget_ms, 3),
        "local_ms": round(elapsed, 3)}


async def main(args):
    results = []
    for kind in ("create", "property", "semantic", "query", "description"):
        for size in args.sizes:
            samples = [await measure(kind, size) for _ in range(args.repeats)]
            row = {key: median(sample[key] for sample in samples) if key.endswith("_ms")
                   else samples[0][key] for key in samples[0]}
            results.append(row)
    for kind in ("resume", "authorization_change", "revision", "invalid_value"):
        samples = [await measure(kind, 2 if kind in {"resume", "authorization_change"} else 1)
                   for _ in range(args.repeats)]
        results.append({key: median(sample[key] for sample in samples) if key.endswith("_ms")
                        else samples[0][key] for key in samples[0]})
    print(json.dumps({"environment": "local Mock; UTF-8 request bytes, not tokens; no network latency",
                      "repeats": args.repeats, "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1, 10, 30])
    parser.add_argument("--repeats", type=int, default=3)
    asyncio.run(main(parser.parse_args()))
