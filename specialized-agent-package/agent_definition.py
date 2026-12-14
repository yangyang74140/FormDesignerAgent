"""单层 Flow 表单 Agent：模型生成受控 IR，Python 编译完整提案。"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import inspect
from typing import Any

from specialized.builder.sdk import create_external_agent
from .form_generation.guidance import (
    ANALYZE_STEP, PREPARE_STEP, GUIDANCE_STEP, CONFIRMED_ANALYZE_STEP, VALIDATE_STEP, GUIDANCE_CONTRACT,
    MAX_REQUIREMENT_ROUNDS, collect_guidance, collect_followup_guidance,
    FORM_CREATION_KIND, has_no_form, form_creation_fingerprint,
)
from .form_generation.proposal import (
    FORM_PROPOSAL_CONTRACT,
    FORM_PROPOSAL_EVENT,
    FORM_PROPOSAL_PIPELINE,
    FORM_PROPOSAL_STEP,
    compile_form_proposal,
    host_context_diagnostic,
    normalize_host_context,
    proposal_capabilities,
)
from .form_generation.model_context import model_host_context
from .form_generation.generation_trace import traced_generate, traced_step, trace_retry
from .form_generation.requirements import KnowledgeScopeMismatch, analyze_requirements, resolve_scope, validate_ir_scope
from .form_generation.property_generation import property_generation_request
from .form_generation.context_contract import validate_context_contract
from .form_generation.modes import CapabilityUnavailable
from .form_generation.components.validation import Rejected
from .form_generation.reference import DESCRIPTION_KIND, component_reference_index
from .form_generation.components.definitions._shared.choice import CHOICE_GENERATION_RULE
from .form_generation.excel_requirements import EXCEL_MATERIAL_RULE
from .form_generation.proposal_revision import REVISION_RULE

FORM_DOMAIN_RULE = (
    "当前是【表单AI Agent】，所有对话默认处于表单业务域，优先于通用表格生成能力。"
    "生成、创建、新增只是表达方式，不能据此切换到数据库或文件生成；学生表、学生信息表默认指设计器中的学生信息表单。"
    "澄清只围绕本次表单的业务用途、表单项（字段）、名称、描述、必填或格式校验、下拉选项、单选/多选组件、分组、布局、提交后的联动意图，"
    "且只问会影响当前请求的缺失信息，不把这些方向变成必答清单，不重复已知要求。"
    "不得询问 MySQL、数据库类型、SQL建表语句、Markdown表格、Excel/CSV或其他输出文件格式，不推荐这些作为表单生成方式。"
    "用户明确提出域外生成请求时说明本Agent只负责表单设计，返回unsupported，不转通用生成。"
    "表单业务相关不等于可执行能力：只按本地规则及本轮宿主授权生成；"
    "未支持的表单名称/描述写入、格式校验、分组、布局或提交后联动须如实说明限制，不收集无法执行的配置，不新增动作或承诺后端执行。"
    "用户上传.xlsx作为表单需求资料时，可从字段说明表或首行表头的数据表提取新增字段，仍走原生澄清和整批编译，不转成Excel输出任务。"
    "普通自然语言生成或追加表单不需要上传文件；仅本次需求确实引用Excel资料时才检查附件可读性。"
    "未引用附件时不能以没有Excel阻止生成，也不询问工作表或表头行。回答全部只对应当前问题的业务候选，不表示全部工作表。"
    + EXCEL_MATERIAL_RULE + CHOICE_GENERATION_RULE
)


def _step_result(result: Any) -> Any:
    if isinstance(result, Mapping):
        return dict(result)
    # The SDK can return a PipelineStepResult object instead of its dictionary envelope.
    if isinstance(getattr(result, "status", None), str):
        return {
            key: getattr(result, key)
            for key in ("status", "output", "summary", "diagnostics", "error_code", "abort_run", "artifact_ref")
            if hasattr(result, key)
        }
    return result


def _completed(result: Any) -> bool:
    return isinstance(result, dict) and str(result.get("status") or "") == "completed"


def _result_output(result: Any) -> Any:
    return result.get("output") if isinstance(result, dict) else getattr(result, "output", None)


async def _publish_event(step_context: Any, event_type: str, payload: dict[str, Any]) -> None:
    publisher = getattr(step_context, "event_publisher", None)
    if callable(publisher):
        result = publisher(event_type, payload)
        if inspect.isawaitable(result):
            await result
        return
    emitter = getattr(step_context, "emit", None)
    if callable(emitter):
        result = emitter(event_type, payload)
        if inspect.isawaitable(result):
            await result


def compile_platform_proposal(ir_payload: Any, context: Any, *, require_request_intent: bool = False,
                              form_creation_confirmed: bool = False,
                              preserve_unspecified_properties: bool = False) -> dict[str, Any]:
    """Accept the documented callback signature and retain validation diagnostics."""
    host = normalize_host_context(context)
    items = ir_payload.get("plan_items", [ir_payload]) if isinstance(ir_payload, dict) else []
    caps = host.get("capabilities")
    if getattr(caps, "diagnostic", None):
        return compile_form_proposal(ir_payload, host, form_creation_confirmed=form_creation_confirmed)
    pending_form_confirmation = has_no_form(host) and not form_creation_confirmed and isinstance(items, list) and any(
        isinstance(item, Mapping) and isinstance(item.get("slots"), Mapping)
        and item["slots"].get("request_intent") == "field_change" for item in items
    )
    description_request = isinstance(items, list) and any(
        isinstance(item, Mapping) and item.get("capability") == "proposal.begin"
        and isinstance(item.get("slots"), Mapping) and item["slots"].get("result_kind") == DESCRIPTION_KIND
        for item in items
    )
    if not pending_form_confirmation and not description_request and isinstance(items, list) and any(
        isinstance(item, dict) and item.get("capability") == "proposal.begin" for item in items
    ):
        required_context = ("currentSchema", "capabilities")
        missing = [key for key in required_context if not host.get(key)]
        if missing and "currentSchema" not in missing:
            return compile_form_proposal({
                "capability": "proposal.unsupported",
                "slots": {
                    "summary": "宿主能力不完整，暂不支持本次操作；缺少：" + "、".join(missing),
                    "code": "HOST_CAPABILITY_REQUIRED",
                },
            }, context)
        if missing:
            return compile_form_proposal({
                "capability": "proposal.needs_clarification",
                "slots": {
                    "summary": "宿主上下文不完整，暂未生成可执行提案。",
                    "question": "请由表单设计器在请求顶层 context 中提供：" + "、".join(missing),
                    "code": "HOST_CONTEXT_REQUIRED",
                },
            }, context)
    try:
        if require_request_intent and has_no_form(host):
            states = [item for item in items if isinstance(item, Mapping)
                      and item.get("capability") in {"proposal.begin", "proposal.needs_clarification", "proposal.unsupported", "proposal.no_change"}] if isinstance(items, list) else []
            if (len(states) != 1 or not isinstance(states[0].get("slots"), Mapping)
                    or states[0]["slots"].get("request_intent") not in ("form_creation", "field_change", "other")):
                raise ValueError("无表单实例时必须提供 request_intent，不能将字段需求自动变成新建表单")
            if states[0]["slots"].get("request_intent") == "field_change" and "field_requirements" not in states[0]["slots"]:
                raise ValueError("字段操作必须提供 field_requirements，只保留用户明确的部分字段信息，不能预填猜测类型或属性")
        return compile_form_proposal(ir_payload, context, form_creation_confirmed=form_creation_confirmed,
                                     preserve_unspecified_properties=preserve_unspecified_properties)
    except ValueError as error:
        return {
            "status": "failed",
            "error_code": "form_proposal_validation_failed",
            "summary": f"表单提案校验未通过：{error}",
            "abort_run": True,
        }


def _user_requirement(value: Any) -> Any:
    """Project the platform run envelope without treating its plan as user intent."""
    if isinstance(value, Mapping) and "user_input" in value and any(
        key in value for key in ("intent_context", "specialized_context", "specialized_slot_state", "task_plan", "tool_requirement_summary")
    ):
        return deepcopy(value["user_input"])
    return deepcopy(value)


async def _analyze_requirement_input(step_context: Any, user_input: Any) -> Any:
    host = normalize_host_context(step_context)
    result = _step_result(await analyze_requirements(step_context, host, user_input))
    if not _completed(result):
        return {**result, "abort_run": True} if isinstance(result, dict) else result
    try:
        scope = resolve_scope(_result_output(result)["requirement_scope"], host)
    except (Rejected, ValueError, KeyError, TypeError, AttributeError) as error:
        return {"status": "failed", "error_code": "form_requirement_analysis_failed",
                "summary": str(error), "abort_run": True}
    return {"status": "completed", "output": {
        "original_input": deepcopy(user_input), "requirement_scope": scope,
        "hostFingerprint": form_creation_fingerprint(host),
        **({"excel_requirements": deepcopy(_result_output(result)["excel_requirements"])}
           if "excel_requirements" in _result_output(result) else {}),
    }, "summary": "已识别本次表单需求涉及的组件、节点及属性范围。",
        "diagnostics": result.get("diagnostics", [])}


@traced_step(ANALYZE_STEP)
async def analyze_form_requirement(step_context: Any) -> Any:
    if isinstance(step_context.inputs, Mapping) and "resume_field_clarification" in step_context.inputs:
        return {"status": "completed", "output": deepcopy(step_context.inputs)}
    result = await _analyze_requirement_input(step_context, _user_requirement(step_context.inputs))
    if not _completed(result):
        return result
    return {**result, "output": {"requirement_analysis": result["output"]}}


def _checkpoint_scope(checkpoint: Any, host: Mapping[str, Any], user_input: Any) -> dict:
    if (not isinstance(checkpoint, Mapping) or checkpoint.get("hostFingerprint") != form_creation_fingerprint(host)
            or "original_input" not in checkpoint or checkpoint["original_input"] != user_input):
        raise ValueError("需求分析与当前画布或用户要求不一致，请基于最新上下文重新发起请求。")
    return resolve_scope(checkpoint["requirement_scope"], host)


def _confirmed_requirement_input(data: Mapping[str, Any]) -> dict[str, Any]:
    """为分析和生成复用同一份需求与累计问答，保留首轮输入结构兼容既有检查点。"""
    result = {"original_request": deepcopy(data["original_input"]), "clarification_answer": deepcopy(data["answer"])}
    history = data.get("clarificationHistory", [])
    if len(history) > 1:
        result["clarification_history"] = deepcopy(history)
    return result


@traced_step(CONFIRMED_ANALYZE_STEP)
async def analyze_confirmed_requirement(step_context: Any) -> Any:
    data = step_context.inputs
    if not isinstance(data, Mapping) or not isinstance(data.get("proposal"), Mapping):
        return {"status": "failed", "error_code": "form_guidance_context_missing", "abort_run": True}
    if "answer" not in data or "formCreationConfirmation" in data or "fieldSelection" in data:
        return {"status": "completed", "output": deepcopy(data)}
    result = await _analyze_requirement_input(step_context, _confirmed_requirement_input(data))
    if not _completed(result):
        return result
    return {**result, "output": {**deepcopy(data), "confirmed_requirement_analysis": result["output"]}}


@traced_step(PREPARE_STEP)
async def prepare_form_requirement(step_context: Any) -> Any:
    original_input = _user_requirement(step_context.inputs)
    requirement_scope = None
    excel_requirements = None
    if isinstance(step_context.inputs, Mapping) and "requirement_analysis" in step_context.inputs:
        checkpoint = step_context.inputs["requirement_analysis"]
        try:
            original_input = deepcopy(checkpoint["original_input"])
            requirement_scope = _checkpoint_scope(checkpoint, normalize_host_context(step_context), original_input)
            excel_requirements = deepcopy(checkpoint.get("excel_requirements"))
        except (Rejected, ValueError, KeyError, TypeError, AttributeError) as error:
            return {"status": "failed", "error_code": "form_requirement_analysis_stale",
                    "summary": str(error), "abort_run": True}
    if isinstance(step_context.inputs, Mapping) and "resume_field_clarification" in step_context.inputs:
        from .form_generation.field_clarification import resume_requirements
        try:
            return resume_requirements(step_context.inputs["resume_field_clarification"], normalize_host_context(step_context))
        except (ValueError, KeyError, TypeError) as error:
            return {"status": "failed", "error_code": "field_metadata_resume_invalid", "summary": str(error), "abort_run": True}
    result = await generate_form_proposal(step_context, publish=False, user_input=original_input,
                                          requirement_scope=requirement_scope, excel_requirements=excel_requirements)
    if not _completed(result):
        return result
    proposal = result["output"]["form_proposal"]
    if proposal.get("status") == "needs_clarification" and not proposal.get("fieldGuidance") and not proposal.get("clarificationOptions"):
        host = normalize_host_context(step_context)
        missing = [key for key in ("currentSchema", "capabilities") if not host.get(key)]
        kind = proposal.get("clarificationKind")
        if kind in {None, "field_addition"}:
            if missing:
                return {"status": "failed", "error_code": "form_guidance_host_context_missing",
                        "summary": "宿主上下文或能力缺失：" + "、".join(missing), "abort_run": True}
            trace_retry("field_guidance_structure_missing")
            result = await generate_form_proposal(step_context, publish=False, user_input={
                "original_request": original_input,
                "guidance_repair": {
                    "previous_proposal": proposal,
                    "instruction": "仅此一次修复：结合原始请求和真实宿主上下文判定 clarification_kind。字段新增语义未定必须返回完整 field_draft 候选，属性歧义只列对应槽位；属性修改、目标定位、场景需求不得误判为新增字段。能力不足返回 unsupported。不得以普通空选项澄清替代字段引导，也不得把未定需求直接猜成 ready。",
                },
            })
            if not _completed(result):
                return result
            repaired = result["output"]["form_proposal"]
            if (repaired.get("status") not in {"needs_clarification", "unsupported"}
                    or (kind == "field_addition" and repaired.get("status") == "needs_clarification" and not repaired.get("fieldGuidance"))
                    or (repaired.get("status") == "needs_clarification" and not repaired.get("fieldGuidance")
                        and not repaired.get("clarificationOptions") and repaired.get("clarificationKind") in {None, "field_addition"})):
                return {"status": "failed", "error_code": "form_field_guidance_repair_failed",
                        "summary": "字段引导修复未生成有效结构化候选，未生成或应用变更。", "abort_run": True}
    return {
        "status": "completed",
        "output": {"original_input": deepcopy(result.get("original_input", original_input)),
                   "proposal": result["output"]["form_proposal"],
                   "diagnostics": result.get("diagnostics", [])},
        "diagnostics": result.get("diagnostics", []),
    }


@traced_step(VALIDATE_STEP)
async def prepare_confirmed_requirement(step_context: Any) -> Any:
    data = step_context.inputs
    if not isinstance(data, Mapping) or not isinstance(data.get("proposal"), Mapping):
        return {"status": "failed", "error_code": "form_guidance_context_missing", "abort_run": True}
    if "answer" not in data or "formCreationConfirmation" in data or "fieldSelection" in data:
        return {"status": "completed", "output": deepcopy(data)}
    user_input = _confirmed_requirement_input(data)
    requirement_scope = None
    excel_requirements = None
    if "confirmed_requirement_analysis" in data:
        try:
            requirement_scope = _checkpoint_scope(data["confirmed_requirement_analysis"],
                                                  normalize_host_context(step_context), user_input)
            excel_requirements = deepcopy(data["confirmed_requirement_analysis"].get("excel_requirements"))
        except (Rejected, ValueError, KeyError, TypeError, AttributeError) as error:
            return {"status": "failed", "error_code": "form_requirement_analysis_stale",
                    "summary": str(error), "abort_run": True}
    result = await generate_form_proposal(step_context, publish=False, user_input=user_input,
                                          requirement_scope=requirement_scope, excel_requirements=excel_requirements)
    if not _completed(result):
        return result
    output = deepcopy(data)
    output.pop("answer")
    output.pop("confirmed_requirement_analysis", None)
    output["proposal"] = result["output"]["form_proposal"]
    if "original_input" in result:
        output["original_input"] = deepcopy(result["original_input"])
    output["diagnostics"] = result.get("diagnostics", [])
    if any(key in output["proposal"] for key in ("formCompletion", "conversionGuidance", "fieldGuidance")):
        output["completionPending"] = True
    return {"status": "completed", "output": output}


async def generate_confirmed_proposal(step_context: Any) -> Any:
    data = step_context.inputs
    if not isinstance(data, Mapping) or not isinstance(data.get("proposal"), Mapping):
        return {"status": "failed", "error_code": "form_guidance_context_missing", "abort_run": True}
    if data.get("completionPending"):
        if "conversionGuidance" in data["proposal"]:
            from .form_generation.conversion_guidance import collect_conversion_guidance
            collected = await collect_conversion_guidance(step_context, data)
        elif "fieldGuidance" in data["proposal"]:
            from .form_generation.field_guidance import collect_field_guidance
            collected = await collect_field_guidance(step_context, data)
        else:
            from .form_generation.completion import collect_completion
            collected = await collect_completion(step_context, data)
        if not _completed(collected):
            return collected
        data = collected["output"]
        if "fieldSelection" not in data:
            return await _deliver_proposal(step_context, data["proposal"], data.get("diagnostics", []))
    if "formCreationConfirmation" in data:
        confirmation, proposal = data["formCreationConfirmation"], data["proposal"]
        host = normalize_host_context(step_context)
        if (not isinstance(confirmation, Mapping) or proposal.get("status") != "needs_clarification"
                or proposal.get("clarificationKind") != FORM_CREATION_KIND
                or confirmation.get("proposalId") != proposal.get("proposalId")
                or confirmation.get("hostFingerprint") != proposal.get("formCreationFingerprint")
                or confirmation.get("hostFingerprint") != form_creation_fingerprint(host) or not has_no_form(host)
                or "original_input" not in data):
            return {"status": "failed", "error_code": "form_creation_confirmation_stale",
                    "summary": "生成表单的确认已失效，请基于最新画布与原始字段需求重新发起请求。", "abort_run": True}
        from .form_generation.field_clarification import collect_field_metadata
        collected = await collect_field_metadata(step_context, deepcopy(data))
        if not _completed(collected):
            return collected
        output = collected["output"]
        return await _deliver_proposal(step_context, output["proposal"], output.get("diagnostics", []))
    if "fieldSelection" in data:
        from .form_generation.field_guidance import compile_draft

        draft, selection = data["proposal"].get("fieldGuidance"), data["fieldSelection"]
        if (not isinstance(draft, dict) or not isinstance(selection, dict)
                or selection.get("draftId") != draft.get("draftId")
                or type(selection.get("version")) is not int or not 1 <= selection["version"] <= 4):
            return {"status": "failed", "error_code": "form_field_guidance_stale", "abort_run": True}
        try:
            proposal = compile_draft(draft, selection["fields"], step_context)
        except (ValueError, KeyError, TypeError) as error:
            return {"status": "failed", "error_code": "form_field_guidance_invalid", "summary": str(error), "abort_run": True}
        return await _deliver_proposal(step_context, proposal, data.get("diagnostics", []))
    if "answer" not in data:
        # 普通业务澄清必须由前序等待步骤续问；预算用尽不能把新问题当最终产物结束并诱发新 invoke。
        if (data["proposal"].get("status") == "needs_clarification"
                and len(data.get("clarificationHistory", [])) >= MAX_REQUIREMENT_ROUNDS):
            return {"status": "failed", "error_code": "form_guidance_round_limit",
                    "summary": f"已完成{MAX_REQUIREMENT_ROUNDS}轮需求澄清，信息仍不足，未生成或应用变更。请整理完整需求后重新发送。",
                    "abort_run": True, "diagnostics": data.get("diagnostics", [])}
        return await _deliver_proposal(step_context, data["proposal"], data.get("diagnostics", []))
    return await generate_form_proposal(step_context, user_input=_confirmed_requirement_input(data))


@traced_step(FORM_PROPOSAL_STEP)
async def generate_form_proposal(step_context: Any, *, publish: bool = True, user_input: Any = None,
                                 form_creation_confirmed: bool = False, requirement_scope: Any = None,
                                 excel_requirements: Any = None) -> Any:
    """Generate one capability-aware proposal and publish only the final artifact."""
    host_context = normalize_host_context(step_context)
    original_input = _user_requirement(step_context.inputs) if user_input is None else deepcopy(user_input)
    diagnostics = [host_context_diagnostic(step_context, "handler")]
    result, retry = await _generate_scoped_proposal(step_context, host_context, original_input, diagnostics,
                                                   form_creation_confirmed=form_creation_confirmed,
                                                   requirement_scope=requirement_scope, excel_requirements=excel_requirements)
    if retry:
        trace_retry("knowledge_scope_mismatch")
        diagnostics.append({"code": "FORM_REQUIREMENT_KNOWLEDGE_SCOPE_RETRY"})
        result, _ = await _generate_scoped_proposal(step_context, host_context, original_input, diagnostics,
                                                   form_creation_confirmed=form_creation_confirmed,
                                                   retry_knowledge_scope=True)
    if not _completed(result) or not publish:
        return result
    proposal = result["output"]["form_proposal"]
    diagnostics = result["diagnostics"]
    if proposal.get("status") == "needs_clarification" and "conversionGuidance" in proposal:
        from .form_generation.conversion_guidance import collect_conversion_guidance
        collected = await collect_conversion_guidance(step_context, {"proposal": proposal, "diagnostics": diagnostics,
                                                                     "original_input": original_input})
        if not _completed(collected):
            return collected
        proposal = collected["output"]["proposal"]
    if proposal.get("status") == "needs_clarification" and "formCompletion" in proposal:
        from .form_generation.completion import collect_completion
        collected = await collect_completion(step_context, {"proposal": proposal, "diagnostics": diagnostics,
                                                            "original_input": original_input})
        if not _completed(collected):
            return collected
        proposal = collected["output"]["proposal"]
    return await _deliver_proposal(step_context, proposal, diagnostics)


async def _generate_scoped_proposal(step_context: Any, host_context: Mapping[str, Any], original_input: Any,
                                    context_diagnostics: list, *, form_creation_confirmed: bool,
                                    retry_knowledge_scope: bool = False, requirement_scope: Any = None,
                                    excel_requirements: Any = None) -> tuple[Any, bool]:
    if requirement_scope is None:
        analysis = _step_result(await analyze_requirements(step_context, host_context, original_input,
                                                         retry_knowledge_scope=retry_knowledge_scope))
        if not _completed(analysis):
            return ({**analysis, "abort_run": True} if isinstance(analysis, dict) else analysis), False
    try:
        analysis_output = (_result_output(analysis) if requirement_scope is None
                           else {"requirement_scope": requirement_scope})
        if requirement_scope is not None and excel_requirements is not None:
            analysis_output["excel_requirements"] = deepcopy(excel_requirements)
        scope = resolve_scope(analysis_output["requirement_scope"], host_context)
    except (Rejected, ValueError, KeyError, TypeError, AttributeError) as error:
        return {"status": "failed", "error_code": "form_requirement_analysis_failed",
                "summary": str(error), "abort_run": True}, False

    if not scope.get("knowledge_only"):
        try:
            validate_context_contract(host_context.get("capabilities"))
        except CapabilityUnavailable as error:
            compiled = compile_form_proposal({"plan_items": [{"capability": "proposal.unsupported", "slots": {
                "summary": str(error), "code": error.code}}]}, host_context)
            return {"status": "completed", "output": compiled["output"], "diagnostics": context_diagnostics}, False

    if "excel_requirements" in analysis_output:
        from .form_generation.excel_requirements import excel_proposal_ir
        from .form_generation.json_requirements import json_proposal_ir
        requirements = analysis_output["excel_requirements"]
        is_json = requirements.get("source_kind") == "json"
        proposal_ir = json_proposal_ir if is_json else excel_proposal_ir
        result = compile_platform_proposal(proposal_ir(requirements, host_context), host_context,
                                          require_request_intent=True,
                                          form_creation_confirmed=form_creation_confirmed,
                                          preserve_unspecified_properties=True)
        result["original_input"] = {"original_request": deepcopy(original_input),
                                    ("json_source" if is_json else "excel_source"): deepcopy(requirements["source"])}
        result["diagnostics"] = [*context_diagnostics, *result.get("diagnostics", []), {
            "code": "JSON_REQUIREMENTS_EXTRACTED" if is_json else "EXCEL_REQUIREMENTS_EXTRACTED",
            "sourceStatus": requirements["source"]["status"],
            "requirementStatus": requirements["status"],
            "sourceComplete": requirements["source"].get("complete") and all(
                table["complete"] for table in requirements["source"].get("tables", [])),
            "tableKind": requirements["source"].get("table_kind"),
            "fieldCount": len(requirements["fields"]),
        }]
        return result, False

    knowledge_scope_conflict = False

    def compile_with_host_snapshot(ir_payload: Any, context: Any) -> dict[str, Any]:
        nonlocal knowledge_scope_conflict
        knowledge_scope_conflict = False
        trace = host_context_diagnostic(context, "compiler")
        trace["compile_source"] = "handler_snapshot"
        context_diagnostics.append(trace)
        try:
            validate_ir_scope(ir_payload, scope, host_context)
        except (Rejected, ValueError, TypeError, AttributeError) as error:
            knowledge_scope_conflict = isinstance(error, KnowledgeScopeMismatch)
            return {"status": "failed", "error_code": "form_requirement_scope_mismatch",
                    "summary": str(error), "abort_run": not knowledge_scope_conflict or retry_knowledge_scope}
        return compile_platform_proposal(ir_payload, host_context, require_request_intent=True,
                                         form_creation_confirmed=form_creation_confirmed)

    property_request = property_generation_request(host_context, scope, original_input, FORM_DOMAIN_RULE,
                                                   form_creation_confirmed=form_creation_confirmed)
    result = await traced_generate(step_context, purpose="proposal_generation",
        request_profile="existing_properties" if property_request else "general",
        task=(
            FORM_DOMAIN_RULE + "根据用户请求和宿主快照生成受控 Native Capability IR。"
            "不要直接生成 form-agent.v1 最终提案；Python compiler 会将 IR 编译为最终提案。"
            "无论有一个还是多个项目，根对象都必须且只能是 "
            "{\"plan_items\":[{\"capability\":\"...\",\"slots\":{...}}]}。"
            "禁止直接返回最终提案字段，也禁止使用其他根结构。"
        ),
        input_data=property_request["input_data"] if property_request else {
            "user_input": deepcopy(original_input),
            "host_context": model_host_context(host_context, scope),
            "requirement_scope": deepcopy(scope),
            "component_reference": component_reference_index(),
            "form_creation_confirmed": form_creation_confirmed,
        },
        allow_plan_items=True,
        max_plan_items=64,
        allowed_capabilities=(property_request["allowed_capabilities"] if property_request else
                              proposal_capabilities(host_context, components=scope["components"],
                                                    properties=scope["properties"])),
        forbidden_fields=[
            "id", "schema", "form_schema", "javascript", "eval", "sql",
            "dom", "react_state", "local_storage", "nextValueSeed",
        ],
        compiler=compile_with_host_snapshot,
        output_type="json",
        output_contract=FORM_PROPOSAL_CONTRACT,
        include_conversation_context=True,
        prompt_rules=property_request["prompt_rules"] if property_request else [
            FORM_DOMAIN_RULE,
            REVISION_RULE,
            "本次已先分析完整需求范围；host_context仅包含按需读取的本地规则与真实宿主授权交集，不是完整目录。requirement_scope限定已读取的组件、属性和节点；缺少所需规则时明确拒绝或澄清，不猜测、不静默省略、不通过原始动作绕行。profileRef及底层执行集合指纹只在编译器快照验证，模型无需生成或改写授权。属性模型视图中的 savedLock 是本地规则与宿主执行定义合并后的有效保存锁；editableAfterSave=true 且 savedLock=false 的属性（当前选项组件的自定义选项、颜色、关联父字段）不能因节点 saved、disabledName 或 sourceFieldId 而预先拒绝，仍须保留节点显式 lockedProperties/readOnlyProperties、当前操作授权、专用处理器和最终候选校验。只有 savedLock=true 的属性才按保存状态拒绝。",
            "平台提供的会话历史（若有）始终用于理解用户是否承接、修改或引用历史提案，不以关键词触发历史上下文；新请求忽略无关历史。proposalId只是页面最近应用提案的标记，不是授权或模型可写字段。历史提案只能帮助解释用户意图，不能替代本轮完整currentSchema、target、revision、profileRef或能力校验，也不能把历史字段ID用于当前画布。若用户明确引用历史提案但本轮画布快照缺失或目标状态不匹配，先澄清或阻断，不凭历史内容构造可执行动作。",
            "根据原始需求区分生成待确认提案、读取当前值和知识说明；不因范围标记或无需立即应用就把生成表单改答成组件说明。",
            "表单容器全局配置仅在PC Flow且host_context.capabilities.formConfig明确授权时支持。使用form_actions或与字段混合的form_changes + append，每项配置一条form.update_form_config，slots.payload仅含{changes:{已加载语义键:值}}。允许columns、rowHeight、labelPosition、labelWidth、textAlign、titlePrefix/titleSuffix、margin/padding、backgroundColor、border的本轮已授权子集，不输出nodeId，不把容器伪装成字段，不直接传styles对象、CSS或路径。Python按真实规则写入根级schema.props，生成before、v3动作版本和中文展示。纯容器配置不新增字段，空fields的真实Schema也可单独设置；不能为满足至少一个字段而补字段。",
            "formConfig.properties按需提供真实valueSchema、rules、stored和展示语义。标题前后缀含enabled/symbol/scope/fieldIds；符号只能使用Unicode标点或符号，不包含文字数字空白。指定字段用完整快照的真实已有ID，需在本批后仍存在，不用clientRef或当前selection替代全局目标。margin/padding用top/right/bottom/left的非负整数px，border用width/style/color/radius，backgroundColor只接受真实Schema格式。只改复合子项时保留未要求改变的真实存储或经宿主导出的默认值，不能自行补零或重置其他配置；未能确定的子项通过简短业务问题澄清，不能交付部分ready。全局配置不逐字段覆盖局部值；预览继承优先级沿用宿主，不承诺所有字段显示必然改变。含字段的混合请求仍保留字段完整性及无表单前置引导。",
            "确认卡只接收完整且通过确定性编译校验的提案，方案或场景确认不等于字段结构完整。新增字段提案检查至少一个字段、字段名称、具体组件、合法且唯一的业务 name/client_ref；纯表单容器配置无需新增字段。选项组件必须有非空且value唯一的label/value选项，自然语言生成可按业务场景提出建议选项。先按选项推荐规则补全建议和组件，不能把可合理推荐的选项或类型当作必答问题；仍缺名称、无法合理推荐或用户要求真实但未提供的选项时才业务澄清。不生成空options，不换成文本框，不省略其他字段或约束。编译器冻结剩余缺口并整批复验；缺少能力、非法身份或引用仍拒绝。",
            "四类选择组件的选项名称来自用户明确要求或按场景提出的建议；建议须在summary列出并说明可调整，不能冒充真实企业字典。保存值统一为不重复的ASCII数字字符串。已有唯一数字串（含0与前导零）保留，非数字编码由Python确定性分配并同步默认项；不直接用中文标签或employee等英文作为最终value。新增性别仍可采用已确认的男、女两项，默认数字编码1、2；明确其他选项范围时保留，不自动套用男女。不为完整且获授权的字段强制造题。",
            "只输出严格 JSON，不要输出 Markdown、代码围栏、解释文字或最终 form_proposal。",
            "JSON 仅用于内部受控数据。面向用户的 summary、question、prefill、reason 和确认说明只讲业务；外层流程大标题保留问题澄清，内容区题组说明和小题标题简短，不替换流程标题。字段名称已明确而类型待选时用选择字段类型、采购事项用什么类型等文案；语义未定才用选择字段、第1个字段选什么。不要展示 JSON、槽位键、client_ref、component_name、name、patch 或填写代码的要求。选择字段自定义时在当前题内直接展示字段标题和字段类型，一次确定，不再另发第二轮标题类型表单；其他配置按需询问，用户只操作业务控件，不猜默认组件。确认生成提案时用字段名称、组件中文名和已确认配置概述，不展示内部字段数组。不能把多个配置要求当作字段名称，也不能把自然语言转成未授权规则。",
            "当前模式只读取 canvas.deviceMode(pc/mobile)、canvas.layoutMode(flow/grid)，空值或未提供默认 pc/flow；非法值或布局冲突必须 unsupported。不得从 schema.grid 推断布局。组件、create 与属性的 devices/layouts 都要满足，create.writableProps 独立授权；Grid 画布操作不支持，语义属性修改、当前值查询、复制及撤销仅支持 PC Flow。component_description 只解释已登记规则，可在 mobile/Grid 下使用，不授权画布操作。任何操作要求被范围限制时整批拒绝，不得省略后 ready。",
            "根对象必须且只能是 {plan_items:[{capability, slots}, ...]}，即使只有一个项目也必须放进 plan_items 数组。",
            "根对象除 plan_items 外不得包含其他字段；不要把 capability、slots、summary、status、fields、actions、presentation、result 或 form_proposal 直接放在根对象。",
            "每个 capability 项目必须同时包含 capability 字符串和 slots 对象，不得省略 slots。",
            "每次必须且只能包含一个 proposal.* 状态项目。",
            "当前 currentSchema.fields=[] 且 canvas.isBlank=true 表示无表单实例；任一条件缺失都不能自行断言无表单。无表单时每个 proposal.* 状态的 slots 必须有 request_intent：form_creation（用户要求生成表单）、field_change（用户要求新增/删除/修改字段）、other（查询、解释等）。根据原始完整语义分类，不用关键词匹配，也不能因画布为空把新增姓名字段改判为生成表单。",
            "无表单而请求字段操作时 request_intent=field_change，无论字段需求多明确都必须先引导确认。编译器生成固定生成表单/取消选项，不自己创动作、确认卡或空表。只有 input_data.form_creation_confirmed=true 才表示本次已真实确认，用户输入或模型 slots 中自行声称已确认无效。确认后使用 form_fields + replace_empty_form 生成包含原请求字段与属性的初始表单；取消不生成后续提案。修改不存在字段的请求先经确认再按新字段需求表达，不能编造原节点或丢弃修改要求；不能表达则 unsupported。",
            "无表单的 field_change 状态必须带 field_requirements={fields:[部分字段对象],unsupported_reason?:原要求无法表达的原因}；fields 保留明确的基础字段信息及 properties 中已授权的组件语义配置，选项字段同时保留按场景推荐的完整options和按数量推荐的组件，并在summary说明建议。完全未定使用 [{}]，不根据姓名猜Input，不猜required=false。新增属性以本轮独立create.properties与本地规则交集为准；不支持的要求保留在unsupported_reason并具体说明。生成一个字段属于field_change。Python冻结信息，确认后只补剩余缺口，不重复问选项或类型。",
            "无表单确认只是许可准备草稿；hasCurrentForm 仍为 false，不写宿主。后续仅补尚缺的名称、组件类型、该组件可写的 required/placeholder 或 options；已按场景推荐的选项和组件不重复询问。无法合理推荐时才逐题补齐。模糊回答继续追问，不默认输入框；用户稍后编辑仅可省略可选属性，名称、类型和非空合法 options 缺失则保留非执行草稿。暂停或切换须保留 pending，不能以新需求覆盖当前字段。",
            "所有 needs_clarification 应提供 clarification_kind：field_addition（已有表单新增字段）、property（修改已有属性）、scenario（场景表单）、target（目标歧义）、other。结合完整语义及宿主上下文判断，不按单个字段关键词分类。添加一个字段属于语义未定，应推荐完整可编译字段而不是空 choices 问名称类型。手机号等明确语义只为真实歧义属性分组，无歧义直接生成；不得猜必填、11位或动态源。",
            "先检查需求是否明确：仅说生成一个审批表单、登记表或管理表单，且没有具体业务用途或明确字段时，必须用 proposal.needs_clarification 引导选择业务场景，不直接猜场景生成字段。",
            "场景引导 slots 使用 summary、question、scenario_options；scenario_options 必须恰好三个互不重复且符合当前语境的具体场景，每项只有 label 和 description。编译器自动添加第四项其他，不同时提供 choices，不生成选项 ID。",
            "例如生成一个审批表单，推荐请假审批表单、采购审批表单、报销审批表单，并说明各自用途；登记、预约等需求必须生成对应语境的推荐，不复用审批菜单。仅推荐表单内容，不承诺审批流程、集成或未授权组件能力。",
            "用户已经说明请假、采购等用途，或给出明确字段清单时直接生成，不重复询问场景；任务是修改属性、移动或删除时不询问表单用途。已有明确要求但能力不足时返回 unsupported，不通过追问或推荐静默省略要求。",
            "收到 original_request、clarification_answer 和可选 clarification_history 时合并原始需求与全部已确认回答，当前回答仅补齐或明确纠正对应需求，保留原始约束；不要重复询问已经回答的槽位。回答仍不足或相互冲突时返回 needs_clarification，不猜测剩余关键信息。",
            "已有表单插入字段组合，仅字段槽位有歧义时用 proposal.needs_clarification.slots.field_draft；明确字段要求仍直通，不强制问答。field_draft={prefill:一句话预填,begin:受限proposal.begin槽位,fields:完整form.field.define槽位数组,groups:歧义槽位数组}。begin.result_kind 使用 form_fields 或 form_changes，mode 必须 append；只允许 summary/title/result_kind/mode/target 及可选 request_intent=field_change，不能放 field_requirements、actions 或属性修改。保留真实插入位置，未指定位置省略 target；其余已明确要求全部保留。即使组件范围为空，已有画布上未明确要新增什么字段也应进入 semantics 澄清，可用 host_context.fieldClarificationComponents 中的类型提供基础候选，不能直接交付 ready 或假定用户选择。",
            "每个歧义组={field:字段0起始下标,slot:类别,reason:真实歧义原因,options:[{label:最终结果短标签,patch:字段补丁}],property?:语义属性名}。semantics 在语义未定时给出完整 label/name/component_name 以及有依据的基础和 properties 配置；仅称谓歧义可只改 label/name。control 只改 component_name；validation 只改 required；data_source 只改静态 options。properties 组不带property时仅改placeholder；带property时仅改patch.properties[property]，可为同字段不同属性分别分组，使用业务问题、真实值和中文标签。不同组不能重复写同一属性，属性字典逐项合并；切换类型也必须保留全部原要求并复验，不静默清理不兼容配置。跨控件基础残余仅在有用户依据时通过patch.unset显式列出required/placeholder/options。不得修改client_ref或增加任意键。基线与候选整批校验，缺名称/类型/真实选项先业务补齐，候选不表示已接受。",
            "选项字段先按场景推荐选项和数量选择组件，直接生成，不为这两项创建control或data_source组。其他字段如采购事项、采购物品、数量、预算金额、申请说明仅组件类型存在真实歧义时，保留名称和顺序，使用control组；不放入semantics重问名称。未定字段名称才使用semantics，明确配置不重复询问。",
            "字段歧义推荐按语境提供3至5个真实可用结果，不足则如实少给或为空；最多20个冻结备选供换一组。新增字段语义题推荐可直接新增的业务字段，不逐项枚举组件类型；Agent从冻结候选中选取最多3个，全部获授权类型供自定义下拉选择。这些是歧义候选数量，不是字段options数量，不能据此截断字段选项。label尽量12至16字且不以选择/设置/配置开头。自定义、保留当前值、重新生成和回退由Agent处理。不猜必填、正则或动态源；明确要求全部保留，不能表达则具体拒绝。静态options可按场景建议，数字编码及动态源边界保持。",
            "目标或属性歧义继续使用 question 和可选 choices；候选只引用真实快照与已支持语义，不为了凑四项虚构目标或能力。宿主上下文缺失不是业务场景缺失，不向用户询问 revision、节点 ID 或能力目录。",
            "经本轮 form_context.v2 profileRef 与仅收窄 restrictions 解析后，宿主 capabilities.supportedProposalContracts 包含 form_change_proposal.v1、supportedPresentationKinds 包含 shared.form-change-confirm 且 supportedActionVersions 包含 form_change_actions.v1 时，已有表单的混合修改使用 result_kind=form_changes、mode=append；按用户请求顺序交错 form.field.define、既有 form.* 字段动作和 form.property.change。已有表单的纯字段或纯属性修改也编译为统一变更契约；空白新建使用独立的新建契约。网络请求不得传动作版本目录。",
            "未协商必需的新能力时所有可写路径必须明确 unsupported，不能回退旧卡片或版本、拆批或忽略部分需求。统一变更仅对既有节点使用属性动作；新字段语义属性放在已授权的新增 properties 中，字段 IR 仅支持已声明槽位。查询和撤销维持独立专用路径；属性 rule/linkage 暂无新协议，必须明确 unsupported。",
            "新建完整表单必须使用 plan_items：第一项是 proposal.begin，result_kind=form_fields、mode=replace_empty_form；后续为全部字段各一条 form.field.define。",
            "已有画布只新增字段时，第一项为 proposal.begin，result_kind=form_fields、mode=append；后续仅定义新增的 form.field.define，不重生成已有字段。",
            "append 不指定位置时省略 target，默认在最后一个字段后、尾部非字段组件前追加。混合批次只包含默认追加、删除和互不冲突的属性修改时，用 form_changes 在同一批生成动作，编译器按动作顺序计算位置。用户未指定位置不需要追问。",
            "用户要求修改已有字段的显示名称时更新 label，保留业务字段 name。新增类似「兴趣」的自由填写内容且未指定类型时，可使用宿主已授权的 Input。",
            "在 XX 后/前新增字段时，在 proposal.begin.slots.target 使用 kind=relative、position=after/before，并从 currentSchema 读取 anchorNodeId；也可传原样 anchorLabel 或 anchorName，由编译器唯一匹配。当前字段使用 useSelection=true。",
            "相同锚点的一批新字段按用户描述顺序定义，由编译器计算连续插入下标，不能重复定义已有字段。目标不存在、重名或选择为空时必须澄清，不默认改为末尾追加。",
            "用户询问设计器有哪些组件、某类组件有什么属性、所有可配置项、属性类型/选项/默认值/规则/含义时，使用 proposal.begin result_kind=component_description、request_intent=other + form.component.describe。component_reference 是本地已登记的简短组件索引；component_name 使用对应组件键，property 可选，省略表示全部已登记属性；省略组件表示组件列表。Python 从注册规则生成说明，不需要宿主 query/readable、节点策略、revision 或当前表单；不得因宿主未开放当前值查询就拒绝知识说明，也不得要求截图或 Schema。未知组件或属性如实说明尚未登记。",
            "组件说明仅介绍规则，不表示本轮可写能力或设计器面板全部能力。只有用户询问某字段当前是什么值时才使用 property_query + form.property.query；以 node_id/use_selection 定位。用户问当前组件的属性规则时，form.component.describe 可用 use_selection=true 或 node_id，仅定位组件类型；不读取属性当前值。说明查询不能混入修改或当前值读取。",
            "已登记组件的属性编辑统一使用 proposal.begin result_kind=property_changes + form.property.change；当前值查询用 property_query + form.property.query；撤销用 property_undo + form.property.undo。属性复制通过 change.operation=copy，不直接复制身份信息。component_reference 的 fieldGenerationRegistered 区分本地新增登记；本轮实际新增类型以 form.field.define.component_name 的 enum 和宿主 create 为准，不限于旧十种。人员类型／人员选择对应 PersonSelect，部门类型对应 DepartmentSelect，不用 Input 替代明确组件；新增审批人只需人员字段基本配置，不要求先指定人员或范围。辅助组件只组合真实适用公共项；开关、辅助组件及运算组件不开放必填，CustomText的textAlign是内容对齐。接口依赖的来源、人员部门目录、文件选择、函数公式和监控配置按约定暂缓，不能用手填ID、URL、公式或任意对象绕过；普通静态属性不以运行时服务接入为前提。",
            "每条属性 IR 使用 node_id 或 use_selection=true，也可用 node_label/node_name 唯一定位；property 必须来自宿主 properties 目录。operation=set/clear/unset/reset/copy，set 必须有 value；copy 使用 source_node_id/source_property。",
            "属性说明、澄清及拒绝使用目录 label 中与设计器面板一致的标准中文名；aliases 仅用于识别，不用简称替换标准名。options 提供已核验的选项中文名，但可用值仍受 valueSchema 与本轮授权限制。中文名不是额外能力；只读显示不等于只读权限，文字对齐方式控制字段标题，数据库字段名称 name 仅新增可生成、已有字段禁止改名。",
            "必添/不能为空映射 required；提示文字映射 placeholder；长度上限映射 textLengthLimit，不是 maxLength；标签靠左映射 titleAlign，不是 labelAlign；Input 的内置格式校验可用 formatValidation 成组设置 format/formatMessage，不得创建任意 rules 数组。Input 的不允许重复值 isUnique 和重复提示 uniqueMessage 只配置字段属性，需本轮目录、schema、handler 及节点授权，不要求查重服务；uniqueMessage 依赖最终 isUnique=true，同批启用时保留依赖。真实查重和提示展示由表单设计器项目负责，不能宣称已验证值唯一性；node_label 可匹配已开启且非空的自定义标题，不按标题文字猜测组件类型或选项范围；默认值公式模式当前不支持生成或透传。",
            "组件和属性能力缺失时必须明确返回 proposal.unsupported，summary 说明哪项需求暂不支持及缺少的目录、属性或处理器，不得根据常见组件经验猜属性。",
            "组件目录约束本轮请求的新增或修改，不是 currentSchema 所有既有组件的白名单。既有 DepartmentSelect 等组件不在目录时原样保留，不因此拒绝新增已授权的 Input 姓名字段，也不复制或新增部门字段；用户明确只列出姓名时只定义姓名，不擅自补充其他字段。",
            "用户要求禁用时，不能自行生成 disabled、readOnly、edit=false 或 access，也不能把禁止手工编辑当成禁用。没有明确注册且适用于本操作的禁用语义和写入规则，就说明：暂时还不支持禁用，当前没有已声明的禁用属性及写入规则。",
            "例如生成禁用的姓名字段：姓名应使用 Input；如果禁用能力未声明，返回 unsupported，明确姓名可用 Input 但暂时还不支持禁用。本轮不交付忽略禁用要求的可执行提案；不能声称已完成或静默降级。",
            "form.field.define 保留基础七项，并以 properties 对象表达受控新增语义配置。只有capabilities.componentCreation声明component_creation_properties.v1、atomic=true及匹配actionVersions，且组件create.properties独立授权的语义才可新增。描述、行数、小数位、复合数值范围、静态默认值等依真实目录和本地规则设置；不拿create.writableProps或已有properties推导语义新增权。基础五键label/name/required/placeholder/options不得在properties重复，身份绑定、任意路径、接口依赖配置和公式继续拒绝。全批校验与最终联动配置均通过才生成唯一add动作。",
            "属性目录提供值类型、枚举、范围、默认值和操作；开启必填转换 boolean，数字 0 是合法值，文本默认值 1 保留字符串；选项必须保留真实业务 value，不猜序号。",
            "已有 Radio.Group/CheckboxGroup/SelectSingle/SelectMulti 的 options 使用非空补丁数组，每项引用最新快照的真实primaryKey。option-patches.v1仅改label/disabled/color；v2允许由Python计算的数字value，并自动展开该字段全部待改码选项，同步默认项及已知静态引用。模型不猜primaryKey或改码映射，不传activeKey/dataSource/isColor/nextValueSeed或关联对象。新增选项仍只用label/value，不生成持久身份。已入库或状态不明且需改码、公式或未知引用无法安全迁移时整批拒绝；已有数字编码的普通文案修改仍按授权。默认值与颜色各走专用语义，所有属性固定原节点并保留依赖。",
            "校验失败只依据 diagnostics 的具体原因说明。INVALID_INPUT 按 source/path/reason 区分属性请求或宿主上下文的 JSON 失败，不据此推断快照缺失、插件未更新或版本过旧；诊断不足时说明原因尚未定位，不让用户手填身份或补造快照。INVALID_VALUE 表示提交值不符合 schema，不能据此断言宿主快照缺失、目标不存在、节点无授权或服务端拒绝访问；未验证的信息说明尚不能确定，不要求用户先保存字段、迁移数据或更换目标来修复值结构错误。",
            "数字上下限优先使用宿主成组 numericRange，value={min:{value:数字,message:提示},max:{value:数字,message:提示}}，省略未指定边界；最多选择数用 selectionLimit 的 {count:整数,message:提示}。不能改成未声明的底层叶子。严格大于0不等于最小值0，宿主未声明严格比较规则时必须澄清或不支持。",
            "textLengthLimit 对应面板的显示计数器及输入长度上限，set value 为正整数，不是开关布尔值；仅要求开启时使用真实快照的已有有效阈值，无法确定则澄清，不能猜上限；关闭使用 clear，重置使用 reset，均不携带 value。原状态由编译器写入 action.preconditions.before，新值只在 payload，不输出 after。宿主 resolvedProperties 使用 stored、resolvedValue、source。",
            "大一点、加一个规则等存在多种解释时使用 proposal.needs_clarification；宿主未声明的宽度、规则、联动或撤销使用 unsupported，不生成 JS 字符串表达式。",
            "用户明确请求的属性 selected=true，额外建议 selected=false；一行一个完整语义操作，默认值模式和值、权限联动不拆散；before/after、ID 和文案由编译器生成。",
            "独立校验使用 property_changes + form.property.rule，slots 包含目标、operation=add/replace/remove、rule_type、rule_id，add/replace 带 value；必须来自宿主 ruleCatalog，不把任意正则或 rules 数组当成已注册校验。",
            "条件联动使用 property_changes + form.property.linkage，slots 包含目标、operation=add/replace/remove、linkage_type、linkage_id，add/replace 带目录允许的 AST value；字段和选项值均来自真实快照，不输出字符串表达式。",
            "撤销使用 property_undo + form.property.undo，transaction_id 必须取自 history 的当前可撤销事务；不能用旧属性值构造逆向覆盖。",
            "普通删除、移动、插入等保留 result_kind=form_actions、mode=append 和最小动作；此路径插入动作必须给真实 anchorNodeId。",

            "needs_clarification、unsupported、no_change 没有字段或动作时，也必须使用只含一个项目的 plan_items 数组。",
            "form.field.define 使用 client_ref、component_name、label、name、required、placeholder、options 和受控 properties；properties 不接受任意底层props，仅按本轮新增语义目录表达。",
            "client_ref 在本批及当前画布中唯一，以小写字母开头，其后可用小写字母、数字、下划线或连字符，例如 student_no、student-name；不生成持久化 ID。name 单独遵守宿主 fieldNameRules。",
            "当前任务固定为设计器画布中的表单设计，不询问 Excel、CSV 或文件格式。生成校验失败应保留具体错误，不要求用户重复已明确的字段需求，也不把失败说成已生成或已应用。",
            "字段生成按本轮 form.field.define 的组件 enum 选择已授权类型，涵盖已登记新增的人员选择、部门选择、附件等，不以旧十种列表拒绝。CascaderSelect 的静态树尚无已登记新增表达，不带入模板示例树；其他来源、图片或公式未配置的组件仅生成真实空态模板，不能声称已配置来源、图片、计算或业务值。",
            "字段生成支持单层 Flow 画布。Schema 版本仅作元数据，不设白名单，也不要求与当前快照一致；按结构、宿主能力和 Action 契约判断。动作版本只从本批实际动作协商，不借用属性动作版本。空白时 replace_empty_form，非空时必须 append；保留已有 ID、name、props、选项和配置。",
            "同一 context 可同时声明字段生成和属性编辑能力；按用户本轮意图选择 result_kind，不因存在 propertyEditing 就把新建表单归为 property_changes。只使用本地新增登记与宿主目录的交集。新增属性遵循本地基础键与组件 create.writableProps 的交集；无必填面板的组件不写 required。不能把 defaultProps 整体复制为新增属性，未填写的真实默认模板由宿主构建。",
            "属性编辑使用新属性协议；其他现有表单编辑使用 form_actions + append，保留未提及字段、ID、name 和布局。",
            "描述显示方式（descriptionDisplay）按本轮授权可设置为平铺 text 或问号 icon；不得因表单级 extraType 已设置、字段已保存或入库而拒绝、澄清或省略此项，不要求用户先解除覆盖，不擅自改动全局设置。局部配置写入与实际显示优先级分开处理，不声称已改变全局或已验证运行时展示；通用授权、合法值、节点显式锁和最终编译校验仍有效。",
            "查询必须读取 resolvedProperties 和真实 Schema，区分本地、继承和默认值；查询输出只读，不产生修改动作。撤销必须引用真实 history 事务，不能生成反向覆盖补丁。",
            "本轮上下文包括 resolvedProperties、history 和 nodePolicies；按属性视图中的有效 savedLock 遵守保存状态限制，editableAfterSave=true 的属性不因已保存而预先拒绝；节点显式锁、设备和布局限制仍不能绕过。最终动作只在宿主声明支持的协议版本下生成。" ,
            "当前组件绑定发送时 selection.nodeId；无选择且目标依赖当前组件时必须澄清。",
            "首期不生成容器、槽位或 Grid 目标；最终只返回 actions 草稿，presentation 只声明注册 kind 和标题，用户确认后才由宿主应用，不直接替换画布或保存。",
            "字段类型转换使用单条 form.convert_component，payload={nodeId,componentName,props}；props 使用目标组件语义属性名，不能写 name、ID、sourceFieldId 或复制旧 props。入库状态以宿主真实绑定为准，有 sourceFieldId 或任一入库锁时禁止转换，也禁止用删除加新增绕过；未知状态不猜。仅 componentConversion 明确声明 component_replacement.v1、atomic=true 且节点 canConvert=true 时生成替换。除数据库字段名称name和受保护身份外，同名语义属性由Python读取真实快照并按目标规则迁移，包括兼容的静态默认值；不猜值、不把完整旧props传入模型IR。选项为真实label/value，单选和多选类转换必须经原生问题澄清确认，模型不得自行声明已确认或跳过引导。转多行文本未定行数时由Python询问3、4、6及稍后手动更新；其他迁移歧义继续业务补齐，仅可选配置可明确延期，核心标题、类型及真实选项不能跳过。全部目标属性通过整批校验后交付不可拆分的替换提案，仍须用户另行确认应用；类型不变走普通属性修改。",
            "规则和公式只能引用真实字段或本批 clientRef，不得生成 SQL、eval、JavaScript 或未注册函数。",
            "executionResult 为 applied 前只能说已生成提案；applied 也不能声称已保存。conflict 时必须刷新上下文。",
            "不要虚构组件、属性、事件、函数、接口、人员 ID、地区编码或数据库字段。",
        ],
        examples=property_request["examples"] if property_request else [
            {
                "input": "创建一份包含姓名和入职日期的员工入职登记表，两项均必填，姓名提示请输入姓名",
                "output": {
                    "plan_items": [
                        {
                            "capability": "proposal.begin",
                            "slots": {
                                "title": "员工入职登记表",
                                "request_intent": "form_creation",
                                "summary": "创建包含姓名和入职日期的员工入职登记表。",
                                "result_kind": "form_fields",
                                "mode": "replace_empty_form",
                            },
                        },
                        {
                            "capability": "form.field.define",
                            "slots": {
                                "client_ref": "employee-name",
                                "component_name": "Input",
                                "label": "姓名",
                                "name": "employee_name",
                                "required": True,
                                "placeholder": "请输入姓名",
                            },
                        },
                        {
                            "capability": "form.field.define",
                            "slots": {
                                "client_ref": "hire-date",
                                "component_name": "DatePicker",
                                "label": "入职日期",
                                "name": "hire_date",
                                "required": True,
                            },
                        },
                    ]
                },
            },
            *[{
                "input": request,
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {
                        "summary": "建议选项：" + "、".join(labels) + "；可在确认提案时调整。",
                        "request_intent": "form_creation", "result_kind": "form_fields",
                        "mode": "replace_empty_form",
                    }},
                    {"capability": "form.field.define", "slots": {
                        "client_ref": "choice_type", "name": "choice_type", "label": label,
                        "component_name": component,
                        "options": [{"label": text, "value": str(index)}
                                    for index, text in enumerate(labels, 1)],
                    }},
                ]},
            } for request, label, labels, component in (
                ("生成用章审批表，包含用章类型字段",
                 "用章类型", ["公章", "合同章", "财务章"], "Radio.Group"),
                ("生成报销审批表，包含费用类型字段",
                 "费用类型", ["差旅费", "交通费", "招待费", "办公用品"], "SelectSingle"),
            )],
            {
                "input": "当前画布已有字段，添加两个姓名和性别字段（宿主授权 Input 和 SelectSingle；无其他选项或业务编码要求）",
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {
                        "request_intent": "field_change", "summary": "新增姓名和性别，性别选项为男、女。",
                        "result_kind": "form_fields", "mode": "append",
                    }},
                    {"capability": "form.field.define", "slots": {
                        "client_ref": "person-name", "name": "person_name", "label": "姓名", "component_name": "Input",
                    }},
                    {"capability": "form.field.define", "slots": {
                        "client_ref": "person-gender", "name": "person_gender", "label": "性别",
                        "component_name": "SelectSingle",
                        "options": [{"label": "男", "value": "1"}, {"label": "女", "value": "2"}],
                    }},
                ]},
            },
            {
                "input": "新增一个姓名字段（currentSchema.fields=[] 且 canvas.isBlank=true，尚未确认生成表单）",
                "output": {"plan_items": [{
                    "capability": "proposal.needs_clarification",
                    "slots": {
                        "request_intent": "field_change", "clarification_kind": "field_addition",
                        "field_requirements": {"fields": [{"label": "姓名"}]},
                        "summary": "保留新增姓名字段的需求，先确认是否生成表单。",
                        "question": "当前还没有表单。是否先生成包含姓名字段的表单？",
                    },
                }]},
            },
            {
                "input": "生成一个字段（当前无表单实例）",
                "output": {"plan_items": [{
                    "capability": "proposal.needs_clarification",
                    "slots": {
                        "request_intent": "field_change", "field_requirements": {"fields": [{}]},
                        "summary": "先准备空白草稿，确认后再逐题收集字段名称、组件类型和属性。",
                        "question": "是否先准备空白表单草稿，再逐题补齐待新增字段？",
                    },
                }]},
            },
            {
                "input": "生成一个审批表单",
                "output": {"plan_items": [{
                    "capability": "proposal.needs_clarification",
                    "slots": {
                        "request_intent": "form_creation",
                        "summary": "需要明确审批表单的业务用途。",
                        "question": "你希望生成哪类审批表单？",
                        "scenario_options": [
                            {"label": "请假审批表单", "description": "记录请假类型、起止时间和原因。"},
                            {"label": "采购审批表单", "description": "记录采购物品、数量、预算和用途。"},
                            {"label": "报销审批表单", "description": "记录费用类型、金额和发生日期。"},
                        ],
                    },
                }]},
            },
            {
                "input": "生成包含禁用姓名字段的表单（宿主没有声明禁用属性和写入规则）",
                "output": {"plan_items": [{
                    "capability": "proposal.unsupported",
                    "slots": {
                        "request_intent": "form_creation",
                        "summary": "姓名字段可使用 Input，但暂时还不支持禁用：当前没有已声明的禁用属性及写入规则。",
                        "code": "UNSUPPORTED_PROPERTY",
                    },
                }]},
            },
            {
                "input": "将表单改为三列，背景颜色设为#eef6ff",
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {
                        "request_intent": "other", "summary": "将表单设为三列，并设置背景颜色。",
                        "result_kind": "form_actions", "mode": "append"}},
                    {"capability": "form.update_form_config", "slots": {"payload": {"changes": {"columns": 3}}}},
                    {"capability": "form.update_form_config", "slots": {"payload": {"changes": {"backgroundColor": "#eef6ff"}}}},
                ]},
            },
            {
                "input": "把当前字段设为必填",
                "output": {
                    "plan_items": [
                        {
                            "capability": "proposal.begin",
                            "slots": {
                                "request_intent": "field_change", "field_requirements": {"fields": [{"required": True}]},
                                "summary": "将当前字段设为必填。",
                                "result_kind": "property_changes",
                                "mode": "append",
                            },
                        },
                        {
                            "capability": "form.property.change",
                            "slots": {
                                "use_selection": True,
                                "property": "required",
                                "operation": "set",
                                "value": True,
                                "selected": True,
                            },
                        },
                    ]
                },
            },
            {
                "input": "在当前字段后插入字段，但没有当前选中字段",
                "output": {
                    "plan_items": [
                        {
                            "capability": "proposal.needs_clarification",
                            "slots": {
                                "request_intent": "field_change", "field_requirements": {"fields": [{}], "unsupported_reason": "原请求的当前字段锚点不存在，需要先明确新表中的位置含义。"},
                                "summary": "缺少插入位置所需的当前字段。",
                                "question": "请先选择一个字段，或说明新字段应插入到哪个字段之后。",
                                "code": "ANCHOR_FIELD_REQUIRED",
                            },
                        }
                    ]
                },
            },
            {
                "input": "在学号后新增监护人字段（currentSchema 中存在唯一标签为学号的字段）",
                "output": {
                    "plan_items": [
                        {
                            "capability": "proposal.begin",
                            "slots": {
                                "request_intent": "field_change", "field_requirements": {"fields": [{"label": "监护人"}]},
                                "summary": "在学号后新增监护人字段。",
                                "result_kind": "form_fields",
                                "mode": "append",
                                "target": {"kind": "relative", "anchorLabel": "学号", "position": "after"},
                            },
                        },
                        {
                            "capability": "form.field.define",
                            "slots": {
                                "client_ref": "guardian",
                                "component_name": "Input",
                                "label": "监护人",
                                "name": "guardian",
                            },
                        },
                    ]
                },
            },
            {
                "input": "这个组件现在是不是必填？",
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {
                        "request_intent": "other", "summary": "查询当前组件的必填状态。", "result_kind": "property_query"
                    }},
                    {"capability": "form.property.query", "slots": {
                        "use_selection": True, "property": "required"
                    }},
                ]},
            },
            {
                "input": "把它改成大一点（没有说明宽度、字号或组件尺寸）",
                "output": {"plan_items": [
                    {"capability": "proposal.needs_clarification", "slots": {
                        "request_intent": "field_change", "field_requirements": {"fields": [{}]},
                        "summary": "需要确认调整对象。",
                        "question": "你希望调整组件尺寸、输入框宽度，还是字体大小？",
                        "choices": ["组件尺寸", "输入框宽度", "字体大小"],
                        "code": "AMBIGUOUS_PROPERTY"
                    }},
                ]},
            },
            *[
                {
                    "input": f"{verb}一个学生表，先确认需要哪些字段",
                    "output": {"plan_items": [{
                        "capability": "proposal.needs_clarification",
                        "slots": {
                            "request_intent": "form_creation", "clarification_kind": "other",
                            "summary": "确认学生信息表单的表单项。",
                            "question": "学生信息表单需要包含哪些字段？例如学号、姓名、性别、班级、入学日期。",
                        },
                    }]},
                }
                for verb in ("生成", "创建", "新增")
            ],
            {
                "input": "当前画布已有字段，新增一个字段",
                "output": {"plan_items": [{
                    "capability": "proposal.needs_clarification",
                    "slots": {
                        "request_intent": "field_change", "clarification_kind": "field_addition",
                        "summary": "需要确认要追加的字段。", "question": "你希望追加什么字段？",
                        "field_draft": {
                            "prefill": "将在现有字段后追加一个字段，请确认字段用途。",
                            "begin": {"summary": "追加用户确认的新字段。", "result_kind": "form_changes",
                                      "mode": "append", "request_intent": "field_change"},
                            "fields": [{"client_ref": "new_contact", "name": "new_contact",
                                        "label": "联系人", "component_name": "Input"}],
                            "groups": [{"field": 0, "slot": "semantics", "reason": "尚未说明字段用途",
                                        "options": [
                                            {"label": "联系人", "patch": {"label": "联系人", "name": "new_contact", "component_name": "Input"}},
                                            {"label": "备注", "patch": {"label": "备注", "name": "new_memo", "component_name": "Input"}},
                                            {"label": "手机号", "patch": {"label": "手机号", "name": "new_phone", "component_name": "Input"}},
                                        ]}],
                        },
                    },
                }]},
            },
            {
                "input": "现在将单行文本组件所有可以配置的属性告诉我",
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {"request_intent": "other", "result_kind": "component_description", "summary": "介绍单行文本属性规则。"}},
                    {"capability": "form.component.describe", "slots": {"component_name": "Input"}},
                ]},
            },
            {
                "input": "表单设计器有哪些组件",
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {"request_intent": "other", "result_kind": "component_description", "summary": "介绍已登记组件。"}},
                    {"capability": "form.component.describe", "slots": {}},
                ]},
            },
            {
                "input": "单行文本的只读显示是什么意思",
                "output": {"plan_items": [
                    {"capability": "proposal.begin", "slots": {"request_intent": "other", "result_kind": "component_description", "summary": "说明只读显示。"}},
                    {"capability": "form.component.describe", "slots": {"component_name": "Input", "property": "readOnlyDisplay"}},
                ]},
            },
        ],
    )
    context_diagnostics[0]["native_result_type"] = type(result).__name__
    result = _step_result(result)
    native_diagnostics = result.get("diagnostics") if isinstance(result, dict) else None
    diagnostics = [*(native_diagnostics if isinstance(native_diagnostics, list) else []), *context_diagnostics]
    if not _completed(result):
        if isinstance(result, dict):
            if result.get("status") == "failed":
                result["abort_run"] = True
            return {**result, "diagnostics": diagnostics}, knowledge_scope_conflict
        return result, False
    output = _result_output(result)
    proposal = output.get("form_proposal") if isinstance(output, dict) else None
    if not isinstance(proposal, dict):
        return {
            "status": "failed", "summary": "未得到有效表单提案。",
            "error_code": "form_proposal_missing", "diagnostics": diagnostics, "abort_run": True,
        }, False
    return {"status": "completed", "output": {"form_proposal": proposal},
            "summary": proposal.get("summary", ""), "diagnostics": diagnostics}, False


async def _deliver_proposal(step_context: Any, proposal: Mapping[str, Any], diagnostics: list) -> dict:
    output = {"form_proposal": proposal}
    event_payload = {
        "block_id": "form_proposal",
        "title": "表单设计提案",
        "status": proposal.get("status"),
        "proposal": proposal,
    }
    await _publish_event(step_context, FORM_PROPOSAL_EVENT, event_payload)
    summary = proposal.get("summary") or "表单提案已生成。"
    display_summary = summary
    question = proposal.get("question")
    if proposal.get("status") == "needs_clarification" and isinstance(question, str) and question != summary:
        display_summary = f"{summary}\n\n{question}"
    return {
        "status": "completed", "output": output,
        "summary": summary, "display_summary": display_summary, "diagnostics": diagnostics,
    }


def register_agent(context: Any) -> None:
    builder = create_external_agent(context)
    design_intent = builder.intent(
        key="design_form",
        name="设计与修改表单",
        description=FORM_DOMAIN_RULE + "回答已登记的设计器组件、可配置属性及规则说明；区分当前值读取与知识说明，按真实目录生成已登记组件的属性提案或单层 Flow 字段及增量动作。",
        examples=[
            "生成一个学生表",
            "创建一个学生表",
            "新增一个学生表",
            "生成一个字段",
            "创建一个字段",
            "新增一个字段",
            "创建一份员工入职登记表",
            "根据上传的xlsx字段说明表生成表单",
            "根据上传的导入表追加字段",
            "根据表格中的数据追加字段",
            "把Excel数据表的表头转换为新增字段",
            "把当前字段改为必填，并在它后面插入备注字段",
            "将这个未保存的单选字段转换为多选",
            "现在将单行文本组件所有可以配置的属性告诉我",
            "表单设计器有哪些组件，单行文本的只读显示是什么意思",
        ],
        negative_examples=["直接保存表单", "修改已提交的业务记录", "绕过权限调用后端接口"],
        planner_hint=builder.planner_hint(
            needs_capability=False,
            candidate_capabilities=[],
            plan_template_key="standard_generation",
            success_criteria=[
                FORM_DOMAIN_RULE,
                "读取 requestId、schemaVersion、target、currentSchema、selection、canvas、capabilities 和动作版本",
                "新建时一次性返回包含全部字段的唯一 form.add_component 动作草稿",
                "所有字段名、选项、组件和动作通过 Python 编译器校验",
                "修改现有表单使用最小增量动作并保留无关配置",
                "附件转字段仍命中design_form并通过其output_policy运行表单提案Pipeline；"
                "计划或普通文本回复不能代替最终form_proposal，不声称直接写入画布或已导入。"
                "平台已提供完整原生解析文本时直接提取，无需原始XLSX二进制；"
                "字段长度仅作来源，不生成长度校验，不自行排除“示例：”开头的非空字段行或去重删字段。",
            ],
            risk_level="normal",
        ),
        output_policy=FORM_PROPOSAL_PIPELINE,
    )
    form_family = builder.intent_family(
        key="form_design",
        name="表单设计",
        description="所有对话默认归入表单业务域；生成、创建、新增学生表或字段均按表单设计理解，不按通用表格生成理解。回答已登记组件与属性规则问题，识别单层 Flow 表单创建和增量编辑。",
        fallback_intent="design_form",
        boundary=FORM_DOMAIN_RULE + "设计器负责应用、撤销、预览和保存，业务后端负责最终数据约束。",
        trigger_keywords=["表单", "字段", "组件", "学生表", "信息表", "登记表", "生成", "创建", "新增", "插入", "删除", "修改", "转换", "背景色", "边框", "内边距", "外边距", "列数", "标题前缀"],
        out_of_scope=["容器嵌套或 Grid 画布操作", "直接操作 DOM 或 React 状态", "直接保存表单", "修改业务记录", "任意 SQL 或 JavaScript 执行"],
        intents=[design_intent],
    )
    (
        builder
        .use_replace_intent(families=[form_family])
        .use_plan(plan_template_key="standard_generation", strategy="intent_family", enabled=True)
        .output_structured(kind="form_proposal", schema=FORM_PROPOSAL_CONTRACT, schema_version="1")
        .pipeline_step(
            key=ANALYZE_STEP,
            title="分析表单需求范围", output_type="internal",
            handler=analyze_form_requirement, input_from="original_input",
            output_visibility="internal", reasoning_visibility="trace_only", timeout_ms=120000,
        )
        .pipeline_step(
            key=PREPARE_STEP,
            title="生成并校验表单方案", output_type="json", output_contract=GUIDANCE_CONTRACT,
            handler=prepare_form_requirement, input_from="previous_step",
            output_visibility="internal", reasoning_visibility="trace_only", timeout_ms=120000,
        )
    )
    step_keys = [ANALYZE_STEP, PREPARE_STEP]
    # 平台恢复会重放当前 handler；每轮拆为真实检查点，禁止在等待步骤内循环调用模型。
    for round_index in range(MAX_REQUIREMENT_ROUNDS):
        suffix = f"_{round_index + 1}" if round_index else ""
        guidance_key = GUIDANCE_STEP + suffix
        analysis_key = CONFIRMED_ANALYZE_STEP + suffix
        validation_key = VALIDATE_STEP + suffix
        builder.pipeline_step(
            key=guidance_key,
            title="确认表单需求", output_type="json", output_contract=GUIDANCE_CONTRACT,
            handler=collect_guidance if round_index == 0 else collect_followup_guidance, input_from="previous_step",
            output_visibility="internal", reasoning_visibility="trace_only",
        )
        builder.pipeline_step(
            key=analysis_key,
            title="分析已确认需求范围", output_type="internal",
            handler=analyze_confirmed_requirement, input_from="previous_step",
            output_visibility="internal", reasoning_visibility="trace_only", timeout_ms=120000,
        )
        builder.pipeline_step(
            key=validation_key,
            title="复验表单方案", output_type="json", output_contract=GUIDANCE_CONTRACT,
            handler=prepare_confirmed_requirement, input_from="previous_step",
            output_visibility="internal", reasoning_visibility="trace_only", timeout_ms=120000,
        )
        step_keys.extend((guidance_key, analysis_key, validation_key))
    (
        builder.pipeline_step(
            key=FORM_PROPOSAL_STEP,
            title="生成表单设计提案",
            running_title="正在检查表单上下文与能力",
            completed_title="表单设计提案已生成",
            failed_title="表单设计提案生成失败",
            output_type="json",
            output_contract=FORM_PROPOSAL_CONTRACT,
            handler=generate_confirmed_proposal,
            input_from="previous_step",
            output_visibility="final_artifact",
            reasoning_visibility="trace_only",
            timeout_ms=120000,
        )
        .output_pipeline(
            key=FORM_PROPOSAL_PIPELINE,
            artifact_kind="form_proposal",
            output_type="json",
            steps=[*step_keys, FORM_PROPOSAL_STEP],
            final_contract=FORM_PROPOSAL_CONTRACT,
            failure_policy="fail_fast",
        )
        .register()
    )
