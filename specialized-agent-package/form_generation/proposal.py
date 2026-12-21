"""Capability-aware compiler for the form-agent.v1 proposal protocol."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from itertools import groupby
from typing import Any, Mapping

from .action_rules import ACTION_KINDS, CLIENT_REF_PATTERN, action_capabilities, validate_action
from .components import COMPONENT_ALIASES, FIELD_COMPONENTS, FLOW_COMPONENTS, CREATION_COMPONENTS, OPTION_COMPONENTS, PROPERTY_COMPONENTS, get_component_rules
from .creation import RESTRICTED_COMPONENTS, props_schema, requires_name, validate_creation
from .host import (
    CapabilityUnavailable, component_catalog, component_names, node_index, reject_properties,
    require_component, target_node_id, validate_writable_props, writable_props,
)
from .modes import canonical_canvas, require_flow
from .reference import DESCRIPTION_KIND, DESCRIPTION_CAPABILITY, reference_capabilities, compile_component_description
from .properties import compile_property_request, property_capabilities
from .drafts import component_action_display, set_action_draft
from .completion import FormInformationRequired, freeze_completion, normalize_field_options
from .contracts import CHANGE_CONTRACT, CHANGE_VERSION, CREATE_KIND, CHANGE_KIND, change_enabled, declared
from .creation import (FieldConfigurationError, creation_version, field_properties_schema,
                       field_value_error, semantic_creation_in, validate_creation_properties,
                       validate_creation_action_versions)
from .context_contract import validate_context_contract
from .form_config import (
    ACTION as FORM_CONFIG_ACTION, VERSION as FORM_CONFIG_VERSION,
    display_metadata as form_config_display, snapshot as form_config_snapshot,
    require_version as require_form_config_version, validate_candidate as validate_form_config_candidate,
)

FORM_AGENT_PROTOCOL = "form-agent.v1"
FORM_PROPOSAL_CONTRACT = "form_agent_proposal.v1"
FORM_PROPOSAL_EVENT = "form.proposal.completed"
FORM_PROPOSAL_PIPELINE = "form_proposal_generation"
FORM_PROPOSAL_STEP = "form.proposal.generate"
FORM_SCHEMA_VERSION = "1.0.0"


class _AnchorRequired(ValueError):
    """A missing or ambiguous host anchor needs a user decision."""

_STATE_CAPABILITIES = frozenset({
    "proposal.begin", "proposal.needs_clarification", "proposal.unsupported", "proposal.no_change",
})
_FIELD_CAPABILITY = "form.field.define"
_FIELD_NAME_PATTERN = r"^[a-z][a-z0-9_]*$"


def proposal_capabilities(context: Mapping[str, Any] | None = None, *, components: list[str] | None = None,
                          properties: list[dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """Return controlled IR, narrowing generation to the current host catalog."""
    context = normalize_host_context(context) if context is not None else None
    available = component_names(context.get("capabilities")) if context is not None else set(CREATION_COMPONENTS)
    if components is not None:
        available &= set(components)
    if context is not None:
        from .creation import creation_availability
        available = {component for component in available if creation_availability(component, context)["supported"]}
    components = [component for component in CREATION_COMPONENTS if component in available]
    capabilities = [
        {
            "capability": "proposal.begin",
            "semantics": (
                "开始一个 ready 提案。空白表单使用 form_fields + replace_empty_form；"
                "已有表单新增字段使用 form_fields + append，可用 target 指定插入位置；"
                "其他修改使用 form_actions + append。"
            ),
            "slots_schema": {
                "type": "object",
                "required": ["summary", "result_kind"],
                "properties": {
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                    "result_kind": {"type": "string", "enum": ["form_fields", "form_actions", "form_changes", "property_changes", "property_query", "property_undo", DESCRIPTION_KIND]},
                    "mode": {"type": "string", "enum": ["replace_empty_form", "append"]},
                    "target": {
                        "type": "object",
                        "required": ["kind"],
                        "properties": {
                            "kind": {"type": "string", "enum": ["root", "relative"]},
                            "index": {"type": "integer", "minimum": 0},
                            "anchorNodeId": {"type": "string"},
                            "anchorName": {"type": "string"},
                            "anchorLabel": {"type": "string"},
                            "useSelection": {"type": "boolean"},
                            "position": {"type": "string", "enum": ["before", "after"]},
                        },
                    },
                },
            },
        },
        {
            "capability": _FIELD_CAPABILITY,
            "semantics": (
                "定义一个新表单字段的业务语义。不得输出 id、完整 Schema、Action 或组件内部属性；"
                "Python 编译器负责生成唯一 form.add_component 动作草稿。"
            ),
            "slots_schema": {
                "type": "object",
                "required": ["client_ref", "component_name", "label"],
                "additionalProperties": False,
                "properties": {
                    "client_ref": {
                        "type": "string",
                        "description": "本批唯一引用，以小写字母开头，其后可用小写字母、数字、下划线或连字符，例如 student_no 或 student-name；原样用于展示与动作关联。",
                    },
                    "component_name": {"type": "string", "enum": components},
                    "label": {"type": "string"},
                    "name": {"type": "string"},
                    "required": {"type": "boolean"},
                    "placeholder": {"type": "string"},
                    "properties": field_properties_schema(context, components=components, properties=properties),
                    "options": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["label", "value"],
                            "properties": {
                                "label": {"type": "string"},
                                "value": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
        {
            "capability": "proposal.needs_clarification",
            "semantics": "缺失信息会改变结果或存在有损决策时发起澄清，本轮不交付动作。",
            "slots_schema": {
                "type": "object",
                "required": ["summary", "question"],
                "properties": {
                    "summary": {"type": "string"},
                    "question": {"type": "string"},
                    "clarification_kind": {"type": "string", "enum": ["field_addition", "property", "scenario", "target", "other"]},
                    "field_draft": {
                        "type": "object", "additionalProperties": False,
                        "required": ["prefill", "begin", "fields", "groups"],
                        "properties": {
                            "prefill": {"type": "string"},
                            "begin": {"type": "object", "description": "已有表单纯新增字段的 proposal.begin 槽位，form_fields 或 form_changes + append，保留插入位置"},
                            "fields": {"type": "array", "items": {"type": "object"}, "description": "完整 form.field.define 槽位列表；明确值保留，无依据不猜必填等规则"},
                            "groups": {"type": "array", "minItems": 1, "maxItems": 20, "items": {
                                "type": "object", "additionalProperties": False,
                                "required": ["field", "slot", "reason", "options"],
                                "properties": {
                                    "field": {"type": "integer", "minimum": 0},
                                    "slot": {"type": "string", "enum": ["semantics", "control", "validation", "data_source", "properties"],
                                             "description": "字段名称已明确且仅类型待定时用 control；名称或用途未定才用 semantics，不重复询问已明确的字段名称。"},
                                    "property": {"type": "string", "description": "properties 组可指定已授权的组件语义属性名；未指定时沿用占位提示。"},
                                    "reason": {"type": "string"},
                                    "options": {"type": "array", "maxItems": 20, "items": {
                                        "type": "object", "additionalProperties": False,
                                        "required": ["label", "patch"],
                                        "properties": {"label": {"type": "string", "maxLength": 16}, "patch": {"type": "object"}},
                                    }},
                                },
                            }},
                        },
                    },
                    "scenario_options": {
                        "type": "array", "minItems": 3, "maxItems": 3,
                        "items": {"type": "object", "required": ["label", "description"],
                                  "additionalProperties": False,
                                  "properties": {"label": {"type": "string"}, "description": {"type": "string"}}},
                    },
                    "choices": {"type": "array", "items": {"type": "string"}},
                    "code": {"type": "string"},
                },
            },
        },
        {
            "capability": "proposal.unsupported",
            "semantics": "宿主能力不足时明确拒绝，不把缺失功能伪装为已配置。",
            "slots_schema": {
                "type": "object",
                "required": ["summary", "code"],
                "properties": {"summary": {"type": "string"}, "code": {"type": "string"}},
            },
        },
        {
            "capability": "proposal.no_change",
            "semantics": "当前状态已满足需求，或仅解释待确认提案内容、执行回执且无需新动作；不清除待确认草稿。",
            "slots_schema": {
                "type": "object",
                "required": ["summary"],
                "properties": {"summary": {"type": "string"}},
            },
        },
    ]
    field_schema = capabilities[1]["slots_schema"]
    branches = []
    for component in components:
        writable = writable_props(component, context.get("capabilities"), creation=True, context=context) if context is not None else None
        branch = deepcopy(field_schema)
        branch["properties"]["component_name"] = {"const": component}
        if requires_name(component):
            branch["required"].append("name")
        if component not in RESTRICTED_COMPONENTS:
            branch["properties"]["props"] = props_schema(component, writable)
        branches.append(branch)
    merged_props = {}
    for branch in branches:
        for key, schema in branch["properties"].get("props", {}).get("properties", {}).items():
            if key not in merged_props:
                merged_props[key] = schema
            elif merged_props[key] != schema:
                merged_props[key] = {"anyOf": [merged_props[key], schema]}
    field_schema["properties"]["props"] = {"type": "object", "additionalProperties": False, "properties": merged_props}
    field_schema["oneOf"] = branches
    state_schemas = {entry["capability"]: entry["slots_schema"] for entry in capabilities}
    field_schema = state_schemas[_FIELD_CAPABILITY]
    state_schemas["proposal.needs_clarification"]["properties"]["field_draft"]["properties"]["fields"]["items"] = deepcopy(field_schema)
    draft_begin = state_schemas["proposal.needs_clarification"]["properties"]["field_draft"]["properties"]["begin"]
    draft_begin.update(deepcopy(state_schemas["proposal.begin"]))
    draft_begin["additionalProperties"] = False
    draft_begin["required"] = ["summary", "result_kind", "mode"]
    draft_begin["properties"]["result_kind"]["enum"] = ["form_fields", "form_changes"]
    draft_begin["properties"]["mode"]["enum"] = ["append"]
    draft_begin["properties"]["request_intent"] = {"type": "string", "enum": ["field_change"]}

    from .guidance import has_no_form
    from .field_clarification import requirements_schema

    for entry in capabilities:
        if entry["capability"] in _STATE_CAPABILITIES:
            schema = entry["slots_schema"]
            if context is None or has_no_form(context):
                schema["properties"]["field_requirements"] = requirements_schema(
                    context, components=components, properties=properties)
            schema["properties"]["request_intent"] = {
                "type": "string", "enum": ["form_creation", "field_change", "other"],
                "description": "根据原始需求分类：生成表单、增删改字段或其他；不能因画布为空将字段操作改判为生成表单。",
            }
            if context is not None and has_no_form(context):
                schema["required"].append("request_intent")
    if not components:
        capabilities = [entry for entry in capabilities if entry["capability"] != _FIELD_CAPABILITY]
    if context is not None and context.get("proposalDraft"):
        from .proposal_revision import REVISION_SCHEMA
        state_schemas["proposal.begin"]["properties"]["draft_revision"] = deepcopy(REVISION_SCHEMA)
    return capabilities + action_capabilities() + property_capabilities() + reference_capabilities()


def _host_context_source(step_context: Any) -> Any:
    source = step_context if isinstance(step_context, Mapping) else getattr(step_context, "context", None)
    if isinstance(source, Mapping) and isinstance(source.get("context"), Mapping):
        source = source["context"]
    return source


def host_context_diagnostic(context: Any, stage: str) -> dict[str, Any]:
    """Describe the boundary shape without serializing arbitrary keys or values."""
    source = _host_context_source(context)
    normalized = normalize_host_context(context)
    known_keys = set(normalized) | {
        "context", "host_context", "input_data", "user_input", "supportedProposalVersions", "snapshotScope",
        "request_id", "schema_version", "current_form_schema", "current_page_schema", "form_schema",
    }
    keys = sorted(key for key in source if isinstance(key, str) and key in known_keys) if isinstance(source, Mapping) else []
    capabilities = source.get("capabilities") if isinstance(source, Mapping) else None
    resolved_capabilities = normalized.get("capabilities")
    profile_diagnostic = getattr(resolved_capabilities, "diagnostic", None)
    if not isinstance(source, Mapping) or "capabilities" not in source:
        capability_resolution = "missing"
    elif profile_diagnostic:
        capability_resolution = profile_diagnostic[0]
    elif isinstance(capabilities, Mapping) and capabilities.get("contextVersion") == "form_context.v2":
        capability_resolution = "resolved"
    else:
        capability_resolution = "empty_or_legacy"
    return {
        "code": "FORM_HOST_CONTEXT_TRACE",
        "stage": stage,
        "input_type": type(context).__name__,
        "context_type": type(source).__name__,
        "keys": keys,
        "present": {
            key: key in source if isinstance(source, Mapping) else False
            for key in ("requestId", "proposalId", "target", "currentSchema", "capabilities", "supportedActionVersions")
        },
        "capability_resolution": capability_resolution,
    }


def normalize_host_context(step_context: Any) -> dict[str, Any]:
    """Normalize the host snapshot without guessing missing canvas state."""
    source = _host_context_source(step_context)
    source = source if isinstance(source, Mapping) else {}
    capabilities = deepcopy(source.get("capabilities")) if isinstance(source.get("capabilities"), (Mapping, list)) else {}
    nested_capabilities = capabilities if isinstance(capabilities, Mapping) else {}
    schema = _first_mapping(source, "currentSchema")
    from .capability_profile import ResolvedCapabilities, resolve_profile
    try:
        profile = resolve_profile(capabilities, source)
    except CapabilityUnavailable as error:
        profile = {"capabilities": ResolvedCapabilities(diagnostic=(error.code, str(error)))}
    capabilities = profile["capabilities"]
    nested_capabilities = capabilities if isinstance(capabilities, Mapping) else {}
    return {
        "snapshotScope": source.get("snapshotScope"),
        "requestId": _text(source.get("requestId")),
        "proposalId": _text(source.get("proposalId") or source.get("proposal_id")),
        "proposalMarkerConflict": bool(source.get("proposalMarkerConflict")) or bool(
            source.get("proposalId") and source.get("proposal_id") and source["proposalId"] != source["proposal_id"]),
        "proposalDraft": deepcopy(source.get("proposalDraft")),
        "schemaVersion": _text(source.get("schemaVersion") or schema.get("schemaVersion"), FORM_SCHEMA_VERSION),
        "target": _first_mapping(source, "target"),
        "currentSchema": schema,
        "selection": _first_mapping(source, "selection"),
        "canvas": canonical_canvas(source.get("canvas")),
        "capabilities": capabilities,
        "fieldNameRules": _first_mapping(source, "fieldNameRules") or deepcopy(nested_capabilities.get("fieldNameRules", {})),
        "optionRules": _first_mapping(source, "optionRules") or deepcopy(nested_capabilities.get("optionRules", {})),
        "supportedActionVersions": deepcopy(profile.get("supportedActionVersions", source.get("supportedActionVersions", {}))),
        "supportedProposalVersions": deepcopy(profile.get("supportedProposalVersions", source.get("supportedProposalVersions", []))),
        "executionResult": deepcopy(source.get("executionResult")) if isinstance(source.get("executionResult"), Mapping) else {},
        "resolvedProperties": _first_mapping(source, "resolvedProperties"),
        "history": _first_mapping(source, "history"),
        "rules": _first_mapping(source, "rules"),
        "linkages": _first_mapping(source, "linkages"),
        "nodePolicies": _first_mapping(source, "nodePolicies") or _first_mapping(nested_capabilities, "nodePolicies"),
    }


def _move_destination(fields: list, start: int, stop: int, target: Mapping[str, Any]) -> str:
    if target["kind"] == "relative":
        before = target["position"] == "before"
        anchor = stop if before else start - 1
        if 0 <= anchor < len(fields) and fields[anchor].get("id") == target["anchorNodeId"]:
            label = _move_label(fields[anchor])
            if label:
                return f"“{label}”{'之前' if before else '之后'}"
    elif "index" not in target and stop == len(fields):
        return "表单最后"
    if stop == start + 1:
        return f"表单第{stop}个位置"
    return f"表单第{start + 1}至第{stop}位"


def _move_label(node: Mapping[str, Any]) -> str:
    props = node.get("props") if isinstance(node.get("props"), Mapping) else {}
    return _text(props.get("label") or node.get("fieldTitle"))


def _move_proposal_summary(actions: list[Mapping[str, Any]], context: Mapping[str, Any], fields: list) -> str:
    targets = {target_node_id(action["payload"], context): action["payload"]["target"] for action in actions}
    summaries = []
    # Only adjacent fields in the final candidate can share one destination.
    for target, group in groupby(enumerate(fields), key=lambda entry: targets.get(entry[1].get("id"))):
        if target is None:
            continue
        batch = list(group)
        start, stop = batch[0][0], batch[-1][0] + 1
        names = "、".join(f'“{_move_label(node) or "字段"}”' for _, node in batch)
        destination = _move_destination(fields, start, stop, target)
        summaries.append(f"{names}{'依次' if len(batch) > 1 else ''}移动到{destination}")
    return "将" + "，".join(summaries) + "。"


def compile_form_proposal(ir_payload: Any, step_context: Any, *, form_creation_confirmed: bool = False,
                          preserve_unspecified_properties: bool = False, _conversion_decisions=None) -> dict[str, Any]:
    """Compile IR, explaining unavailable capabilities without executable actions."""
    try:
        result = _compile_form_proposal(ir_payload, step_context, form_creation_confirmed=form_creation_confirmed,
                                        preserve_unspecified_properties=preserve_unspecified_properties,
                                        conversion_decisions=_conversion_decisions)
        from .conversion_guidance import require_conversion_guidance
        proposal = result.get("output", {}).get("form_proposal", {})
        if proposal.get("status") == "ready" and proposal.get("actions") and all(
                action["action"] == "form.move_component" for action in proposal["actions"]):
            context = normalize_host_context(step_context)
            candidate = _validate_action_sequence(proposal["actions"], context)
            if candidate == context["currentSchema"].get("fields"):
                proposal.update(status="no_change", summary="字段已在指定位置，无需移动；画布未改变。")
                for key in ("actions", "presentation", "mode", "actionVersion"):
                    proposal.pop(key, None)
            else:
                proposal["summary"] = _move_proposal_summary(proposal["actions"], context, candidate)
            result["summary"] = proposal["summary"]
        if result.get("output", {}).get("form_proposal", {}).get("status") == "ready":
            from .proposal_revision import snapshot_fingerprint
            result["output"]["form_proposal"]["snapshotFingerprint"] = snapshot_fingerprint(
                normalize_host_context(step_context))
        return require_conversion_guidance(ir_payload, step_context, result, _conversion_decisions)
    except _AnchorRequired as error:
        return _compile_form_proposal({"plan_items": [{"capability": "proposal.needs_clarification", "slots": {
            "summary": str(error), "question": str(error), "clarification_kind": "target",
            "code": "ANCHOR_FIELD_REQUIRED"}}]}, step_context)
    except FormInformationRequired as error:
        return freeze_completion(ir_payload, normalize_host_context(step_context), error,
                                 form_creation_confirmed=form_creation_confirmed,
                                 preserve_unspecified_properties=preserve_unspecified_properties)
    except CapabilityUnavailable as error:
        from .conversion import ConversionInformationRequired
        clarification = isinstance(error, ConversionInformationRequired)
        if clarification and error.property_name and error.node_id:
            from .conversion_guidance import freeze_conversion
            return freeze_conversion(ir_payload, normalize_host_context(step_context), error=error,
                                     decisions=_conversion_decisions)
        result = _compile_form_proposal({"plan_items": [{
            "capability": "proposal.needs_clarification" if clarification else "proposal.unsupported",
            "slots": {"summary": str(error), "code": error.code, **({"question": str(error)} if clarification else {})},
        }]}, step_context)
        items = ir_payload.get("plan_items", [ir_payload]) if isinstance(ir_payload, Mapping) else [ir_payload]
        result["output"]["form_proposal"]["proposalId"] = _proposal_id(normalize_host_context(step_context), items)
        if isinstance(error, FieldConfigurationError):
            result["output"]["form_proposal"]["diagnostics"] = [deepcopy(error.diagnostic)]
        return result


def _compile_form_proposal(ir_payload: Any, step_context: Any, *, form_creation_confirmed: bool = False,
                           preserve_unspecified_properties: bool = False, conversion_decisions=None) -> dict[str, Any]:
    context = normalize_host_context(step_context)
    if conversion_decisions is not None:
        context["_conversion_decisions"] = conversion_decisions
    items = ir_payload.get("plan_items") if isinstance(ir_payload, Mapping) else None
    if not isinstance(items, list):
        items = [ir_payload]
    if not items or any(not isinstance(item, Mapping) for item in items):
        raise ValueError("提案没有有效项目或包含非法项目")
    known = _STATE_CAPABILITIES | {_FIELD_CAPABILITY, DESCRIPTION_CAPABILITY, "form.property.rule", "form.property.linkage"} | set(ACTION_KINDS) | {
        entry["capability"] for entry in property_capabilities()
    }
    unknown = [item.get("capability") for item in items
               if not isinstance(item.get("capability"), str) or item["capability"] not in known]
    if unknown:
        raise ValueError(f"提案包含未注册能力: {unknown}")

    state_items = [item for item in items if _text(item.get("capability")) in _STATE_CAPABILITIES]
    if len(state_items) != 1:
        raise ValueError("每个提案必须且只能包含一个 proposal.* 状态项目")
    state_item = state_items[0]
    state = _text(state_item.get("capability")).removeprefix("proposal.")
    slots = state_item.get("slots") if isinstance(state_item.get("slots"), Mapping) else {}
    summary = _text(slots.get("summary"), "表单提案已整理。")
    base: dict[str, Any] = {
        "protocol": FORM_AGENT_PROTOCOL,
        "contractVersion": FORM_PROPOSAL_CONTRACT,
        "schemaVersion": context["schemaVersion"],
        "status": state,
        "proposalId": _proposal_id(context, items),
        "target": _proposal_target(context),
        "summary": summary,
        "diagnostics": [],
    }
    if context.get("requestId"):
        base["requestId"] = context["requestId"]

    if state == "begin" and context.get("proposalMarkerConflict"):
        raise CapabilityUnavailable("PROPOSAL_MARKER_CONFLICT", "proposalId与proposal_id不一致，请同步真实应用标记。")
    if state == "begin" and "draft_revision" in slots:
        from .proposal_revision import compile_revision
        return compile_revision(base, slots, items, context)

    if any(item.get("capability") == DESCRIPTION_CAPABILITY for item in items) and (state != "begin" or slots.get("result_kind") != DESCRIPTION_KIND):
        raise ValueError("form.component.describe 必须使用 component_description，不得混入修改或当前值查询")
    if state == "begin" and slots.get("result_kind") == DESCRIPTION_KIND:
        if slots.get("request_intent", "other") != "other" or "mode" in slots or "target" in slots:
            raise ValueError("组件说明只能介绍规则，不能同时请求字段操作或修改位置")
        return _completed(compile_component_description(items, context, base))

    from .guidance import has_no_form, require_form_creation

    intent = slots.get("request_intent")
    if intent is not None and intent not in ("form_creation", "field_change", "other"):
        raise ValueError("request_intent 不合法")
    only_form_config = state == "begin" and all(
        item is state_item or item.get("capability") == FORM_CONFIG_ACTION for item in items
    ) and any(item.get("capability") == FORM_CONFIG_ACTION for item in items)
    needs_form = has_no_form(context) and not only_form_config and (
        intent == "field_change"
        or (state == "begin" and (slots.get("mode") == "append" or slots.get("result_kind") in ("form_actions", "form_changes", "property_changes")))
        or (state == "needs_clarification" and (slots.get("clarification_kind") in ("field_addition", "property") or "field_draft" in slots))
    )
    if needs_form and not form_creation_confirmed:
        requirements = deepcopy(slots.get("field_requirements"))
        if any(item.get("capability") in {"form.remove_component", "form.move_component", "form.convert_component"} for item in items):
            if requirements is None:
                requirements = {"fields": [{}]}
            if isinstance(requirements, dict):
                requirements["unsupported_reason"] = "当前没有可删除、移动或转换的旧字段，不能把原操作改成新增；请先明确新的表单需求。"
        return _completed(require_form_creation(base, context, requirements))
    if any(item.get("capability") in {"form.property.rule", "form.property.linkage"} for item in items):
        raise CapabilityUnavailable("PROPERTY_PROTOCOL_UNSUPPORTED", "规则和联动尚无已约定的统一变更协议，暂不支持。")
    if has_no_form(context) and form_creation_confirmed and state == "no_change":
        raise ValueError("确认生成表单后不能静默丢弃原始字段需求")
    if has_no_form(context) and form_creation_confirmed and state == "begin" and (
            slots.get("result_kind") != "form_fields" or slots.get("mode") != "replace_empty_form"):
        raise ValueError("确认生成表单后必须生成包含原字段需求的初始表单，不能继续修改不存在的字段")

    non_state_items = [item for item in items if item is not state_item]
    if state != "begin" and non_state_items:
        raise ValueError(f"{state} 状态不能同时交付字段或动作")
    if state == "needs_clarification":
        question = _text(slots.get("question"))
        if not question:
            raise ValueError("needs_clarification 必须包含 question")
        choices = [_text(choice) for choice in slots.get("choices", []) if _text(choice)] if isinstance(slots.get("choices"), list) else []
        base["question"] = question
        kind = slots.get("clarification_kind")
        if kind is not None:
            if not isinstance(kind, str) or kind not in {"field_addition", "property", "scenario", "target", "other"}:
                raise ValueError("clarification_kind 不合法")
            base["clarificationKind"] = kind
        if "field_draft" in slots:
            if kind not in {None, "field_addition"}:
                raise ValueError("字段草稿与澄清意图不一致")
            base["clarificationKind"] = "field_addition"
            from .field_guidance import freeze_draft
            from .field_questions import group_title

            if "scenario_options" in slots or "choices" in slots:
                raise ValueError("字段槽位引导不能混入场景菜单或普通 choices")
            draft = freeze_draft(slots["field_draft"], context)
            base["fieldGuidance"] = draft
            base["question"] = group_title(draft["groups"])
            base["summary"] = "选择新增字段类型。" if base["question"] == "选择字段类型" else "选择新增字段。"
        if "scenario_options" in slots:
            from .guidance import scenario_options

            if choices:
                raise ValueError("场景推荐不能同时提供 choices")
            base["clarificationOptions"] = scenario_options(slots["scenario_options"])
        if choices:
            base["choices"] = choices
        base["diagnostics"] = [_diagnostic(_text(slots.get("code"), "CLARIFICATION_REQUIRED"), summary)]
        return _completed(base)
    if state == "unsupported":
        base["diagnostics"] = [_diagnostic(_text(slots.get("code"), "CAPABILITY_UNAVAILABLE"), summary)]
        return _completed(base)
    if state == "begin":
        validate_context_contract(context.get("capabilities"))
    if state == "no_change":
        return _completed(base)
    if state != "begin":
        raise ValueError(f"不支持的提案状态: {state}")

    require_flow(context)
    base["status"] = "ready"
    result_kind = _text(slots.get("result_kind"))
    work_capabilities = {item.get("capability") for item in non_state_items}
    if "form.property.change" in work_capabilities and work_capabilities.intersection(set(ACTION_KINDS) | {_FIELD_CAPABILITY}):
        if not change_enabled(context):
            raise CapabilityUnavailable("CHANGE_CONTRACT_UNSUPPORTED", "宿主未协商统一变更能力，不支持混合修改。")
        result_kind = "form_changes"
    if result_kind == "property_changes" and work_capabilities == {"form.property.change"}:
        result_kind = "form_changes"
    if result_kind == "form_changes":
        return _completed(_compile_changes(base, slots, items, context))
    if result_kind in {"property_changes", "property_query", "property_undo"}:
        return _completed(compile_property_request(items, context, base))
    execution_result = context.get("executionResult") if isinstance(context.get("executionResult"), Mapping) else {}
    if _text(execution_result.get("status")).lower() == "conflict":
        raise ValueError("前次执行发生 revision conflict，必须刷新宿主上下文后生成新提案")
    result_kind = _text(slots.get("result_kind"))
    if any(str(item.get("capability", "")).startswith("form.property.") for item in items):
        raise ValueError("属性 IR 必须使用 property_changes/property_query/property_undo")
    if result_kind == "form_fields":
        try:
            _compile_form_fields(base, slots, items, context,
                                 preserve_unspecified_properties=preserve_unspecified_properties)
        except _AnchorRequired as error:
            base["status"] = "needs_clarification"
            base["question"] = str(error)
            base["summary"] = "需要确认新增字段的插入位置。"
            base["diagnostics"] = [_diagnostic("ANCHOR_FIELD_REQUIRED", str(error))]
        return _completed(base)
    if result_kind != "form_actions":
        raise ValueError("result_kind 必须是 form_fields 或 form_actions")
    _compile_form_actions(base, slots, items, context)
    return _completed(base)


def _compile_form_fields(
    base: dict[str, Any],
    slots: Mapping[str, Any],
    items: list[Mapping[str, Any]],
    context: Mapping[str, Any],
    *,
    removals_before: Mapping[int, list[dict[str, Any]]] | None = None,
    preserve_unspecified_properties: bool = False,
) -> None:
    mode = _text(slots.get("mode"), "replace_empty_form")
    if mode not in {"replace_empty_form", "append"}:
        raise ValueError("字段生成只支持 replace_empty_form 或 append")
    schema = context.get("currentSchema", {})
    require_flow(context)
    if mode == "replace_empty_form" and not _is_blank_canvas(context):
        raise ValueError("replace_empty_form 只允许用于空白表单")
    existing = schema.get("fields")
    if not isinstance(existing, list):
        raise ValueError("currentSchema 必须包含 fields 数组")
    if any(not isinstance(field, Mapping) or field.get("children") or field.get("fields") for field in existing):
        raise ValueError("字段生成只支持单层 Flow 组件")
    if existing:
        _validate_existing_schema(schema)
    insertion_index = _field_insertion_index(slots.get("target"), existing, context) if mode == "append" else 0

    if mode == "append":
        if not change_enabled(context):
            raise CapabilityUnavailable("CHANGE_CONTRACT_UNSUPPORTED", "宿主未声明统一变更协议、展示组件及动作版本。")
        _require_change_target(base)
        version = CHANGE_VERSION
    else:
        caps = context.get("capabilities", {})
        if not declared(caps.get("supportedPresentationKinds"), CREATE_KIND):
            raise CapabilityUnavailable("CREATE_CONTRACT_UNSUPPORTED", "宿主未声明新建表单确认组件。")
        versions = caps.get("supportedActionVersions", context.get("supportedActionVersions"))
        declaration = versions.get("form.add_component") if isinstance(versions, Mapping) and "form.add_component" in versions else versions
        if not declared(declaration, "1.0"):
            raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", "新建确认要求 form.add_component 的 1.0 动作版本。")
        version = "1.0"
    _require_profile_action_version(context, "form.add_component", version)
    if mode == "replace_empty_form" and "propertyEditing" in context.get("capabilities", {}) and not declared(context.get("supportedProposalVersions"), FORM_PROPOSAL_CONTRACT):
        raise CapabilityUnavailable("CREATE_CONTRACT_UNSUPPORTED", "本轮宿主未开放新建提案协议。")
    supported_actions = _supported_actions(context)
    if "form.add_component" not in supported_actions:
        raise CapabilityUnavailable("ACTION_UNSUPPORTED", "宿主未声明 form.add_component，暂时无法生成完整表单。")
    if not component_catalog(context.get("capabilities")):
        raise CapabilityUnavailable("MISSING_COMPONENT_CATALOG", "宿主 capabilities 未提供组件目录，暂时无法生成字段。")

    field_items = [item for item in items if _text(item.get("capability")) == _FIELD_CAPABILITY]
    other_items = [
        item for item in items
        if item not in field_items and _text(item.get("capability")) not in _STATE_CAPABILITIES
    ]
    if other_items:
        raise ValueError("form_fields 提案不能混入增量 Action")
    if not field_items:
        raise FormInformationRequired(slots, "fields", "完整表单至少包含一个字段")
    max_fields = _positive_int(_field_name_rules(context).get("maxFields"), 32)
    actions: list[dict[str, Any]] = []
    candidate_fields = list(existing)
    seen_refs: set[str] = {
        _text(field.get("clientRef") or field.get("id")) for field in existing
    }
    seen_refs.update(_text(field.get("id")) for field in existing)
    seen_names = _existing_field_names(context)
    for index, item in enumerate(field_items):
        position = insertion_index + index
        if removals_before is not None:
            removed = {target_node_id(action["payload"], context) for action in removals_before[id(item)]}
            candidate_fields = [node for node in candidate_fields if node.get("id") not in removed]
            position = _field_insertion_index(None, candidate_fields, context)
        field_slots = item.get("slots") if isinstance(item.get("slots"), Mapping) else {}
        try:
            field = _compile_field(field_slots, context, seen_refs, seen_names,
                                   preserve_unspecified_properties=preserve_unspecified_properties)
        except FieldConfigurationError as error:
            error.diagnostic["fieldIndex"] = index
            error.diagnostic["actionId"] = f"add-field-{index + 1:03d}"
            error.diagnostic["path"] = f"actions.add-field-{index + 1:03d}.payload.props.{error.diagnostic['property']}"
            raise
        if _is_field_node(field) and sum(_is_field_node(node) for node in candidate_fields) >= max_fields:
            raise ValueError(f"字段数量超过宿主限制: {max_fields}")
        candidate_fields.insert(position, field)
        actions.append({
            "actionId": f"add-field-{index + 1:03d}",
            "action": "form.add_component",
            "payload": {
                "clientRef": field["clientRef"],
                "componentName": field["componentName"],
                "props": deepcopy(field["props"]),
                "target": {"kind": "root", "index": position},
            },
            "display": component_action_display("form.add_component", {
                "componentName": field["componentName"], "props": field["props"],
            }, field),
        })

    if any(item.get("slots", {}).get("properties") for item in field_items):
        field_slots = next(item["slots"] for item in field_items if item.get("slots", {}).get("properties"))
        try:
            version = creation_version(context, mode)
            validate_creation_action_versions(actions, context, mode)
        except CapabilityUnavailable as error:
            raise FieldConfigurationError(error.code, field_slots, next(iter(field_slots["properties"])), str(error)) from error
        base["catalogVersion"] = context["capabilities"]["catalogVersion"]
    set_action_draft(
        base, actions, mode=mode, action_version=version,
        kind=CHANGE_KIND if mode == "append" else CREATE_KIND, title=_proposal_title(slots, context),
    )
    if mode == "append":
        base["contractVersion"] = CHANGE_CONTRACT


def _is_field_node(node: Mapping[str, Any]) -> bool:
    component = node.get("componentName")
    category = get_component_rules(component).creation_category if component in PROPERTY_COMPONENTS else "field"
    return node.get("componentCategory", category) == "field"


def _field_insertion_index(value: Any, fields: list, context: Mapping[str, Any]) -> int:
    if value is None:
        return next((index + 1 for index in range(len(fields) - 1, -1, -1) if _is_field_node(fields[index])), len(fields))
    if not isinstance(value, Mapping):
        raise ValueError("target 必须是对象")
    kind = _text(value.get("kind"))
    if kind == "root":
        index = value.get("index", len(fields))
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index <= len(fields):
            raise ValueError("root target.index 超出当前组件列表范围")
        return index
    if kind != "relative":
        raise ValueError(f"首期单层 Flow 不支持 target.kind: {kind}")
    if value.get("position") not in {"before", "after"}:
        raise ValueError("relative target 必须声明 before/after")
    selectors = {key: _text(value.get(key)) for key in ("anchorNodeId", "anchorName", "anchorLabel") if _text(value.get(key))}
    if value.get("useSelection") is True:
        selected = _text(context.get("selection", {}).get("nodeId"))
        if not selected:
            raise _AnchorRequired("请先选择一个字段，或提供插入位置的字段名称或 ID。")
        if "anchorNodeId" in selectors and selectors["anchorNodeId"] != selected:
            raise _AnchorRequired("当前选中字段与指定 ID 不一致，请确认插入位置。")
        selectors["anchorNodeId"] = selected
    if not selectors:
        raise _AnchorRequired("请提供插入位置的字段名称、name 或 ID。")
    matches = []
    for index, node in enumerate(fields):
        props = node.get("props") if isinstance(node.get("props"), Mapping) else {}
        values = {
            "anchorNodeId": {_text(node.get("id"))},
            "anchorName": {_text(props.get("name"))},
            "anchorLabel": {_text(props.get("label")), _text(node.get("fieldTitle"))},
        }
        if all(selector in values[key] for key, selector in selectors.items()):
            matches.append(index)
    if len(matches) != 1:
        raise _AnchorRequired("目标字段不存在或名称重复，请提供唯一的字段 name 或 ID。")
    anchor = fields[matches[0]]
    if not _text(anchor.get("id")):
        raise _AnchorRequired("目标字段缺少真实 ID，请刷新画布上下文后重试。")
    return matches[0] + (value["position"] == "after")


def _proposal_title(slots: Mapping[str, Any], context: Mapping[str, Any]) -> str:
    schema = context.get("currentSchema", {})
    return _text(slots.get("title") or schema.get("title"), "新表单" if _is_blank_canvas(context) else "表单字段")


def _compile_field(
    slots: Mapping[str, Any],
    context: Mapping[str, Any],
    seen_refs: set[str],
    seen_names: set[str],
    *, preserve_unspecified_properties: bool = False,
) -> dict[str, Any]:
    client_ref = _text(slots.get("client_ref"))
    requested_component = _text(slots.get("component_name"))
    component = COMPONENT_ALIASES.get(requested_component, requested_component)
    if not component:
        from .components.definitions._shared.choice import default_choice_component
        component = default_choice_component(slots)
    unknown = set(slots) - {"client_ref", "component_name", "label", "name", "required", "placeholder", "options", "properties", "props"}
    if unknown:
        prop = sorted(unknown)[0]
        prefix = "暂时还不支持禁用" if prop == "disabled" else "暂时还不支持所请求的属性"
        raise FieldConfigurationError("UNSUPPORTED_PROPERTY", slots, prop, prefix + "；组件配置须使用已授权的属性规则。")
    label = _text(slots.get("label"))
    name = _text(slots.get("name"))
    if not client_ref or not CLIENT_REF_PATTERN.fullmatch(client_ref):
        raise field_value_error(slots, "client_ref", f"clientRef 非法: {client_ref or '<empty>'}")
    if client_ref in seen_refs:
        raise field_value_error(slots, "client_ref", f"重复 clientRef: {client_ref}")
    if not component:
        from .field_clarification import available_components
        if not available_components(context):
            raise CapabilityUnavailable("MISSING_COMPONENT_CATALOG", "没有具备新增属性授权的可用组件，无法继续字段澄清。")
        raise FormInformationRequired(slots, "component_name", "需要确认字段的组件类型")
    if component not in CREATION_COMPONENTS:
        raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"尚未登记组件新增规则: {component}。")
    require_component(component, context.get("capabilities"))
    if not label:
        raise FormInformationRequired(slots, "label", "字段 label 不能为空")
    if requires_name(component) or name:
        try:
            _validate_field_name(name, context, seen_names)
        except ValueError as error:
            raise field_value_error(slots, "name", str(error)) from error

    if "required" in slots and type(slots["required"]) is not bool:
        raise field_value_error(slots, "required", "必须为布尔值。")
    extra = slots.get("props", {})
    if "props" in slots and component in RESTRICTED_COMPONENTS:
        reject_properties(component, {"props"}, "此组件仍使用既有基础字段槽位")
    if not isinstance(extra, Mapping):
        raise ValueError("字段 props 必须为有界对象")
    duplicate = set(extra) & {key for key in ("label", "name", "required", "placeholder", "options") if key in slots}
    if duplicate:
        reject_properties(component, duplicate, "不得在槽位和props重复声明")
    props: dict[str, Any] = {"label": label, **({"name": name} if name else {}), **deepcopy(dict(extra))}
    writable = writable_props(component, context.get("capabilities"), creation=True, context=context)
    if ("required" in slots if preserve_unspecified_properties or slots.get("properties") else
            "required" in writable or slots.get("required") is True or ("required" in slots and component != "Switch")) and "required" not in props:
        props["required"] = slots.get("required") is True
    placeholder = _text(slots.get("placeholder"))
    if placeholder:
        if component == "Switch":
            reject_properties(component, {"placeholder"}, "字段定义未支持此属性")
        props["placeholder"] = placeholder
    raw_options = extra.get("options", slots.get("options"))
    option_mapping = {}
    if component in OPTION_COMPONENTS:
        validate_writable_props(component, {"options": raw_options}, context.get("capabilities"), creation=True, context=context)
        props["options"] = normalize_field_options(extra if "options" in extra else slots, context)
        option_mapping = {old["value"].strip(): new["value"] for old, new in zip(raw_options, props["options"])}
    elif isinstance(raw_options, list) and raw_options:
        raise ValueError(f"{component} 不支持 options")
    for prop, value in props.items():
        try:
            validate_writable_props(component, {prop: value}, context.get("capabilities"), creation=True, context=context)
        except CapabilityUnavailable as error:
            raise FieldConfigurationError(error.code, slots, prop, str(error)) from error
    validate_creation(component, props, context)
    if "properties" in slots:
        if isinstance(slots["properties"], Mapping) and set(props) & set(slots["properties"]):
            prop = sorted(set(props) & set(slots["properties"]))[0]
            raise FieldConfigurationError("PROPERTY_CONFLICT", slots, prop, "基础配置与扩展属性重复声明。")
        values = deepcopy(slots["properties"])
        if option_mapping and isinstance(values, Mapping):
            from .components.definitions._shared.choice import remap_option_default
            rules = get_component_rules(component)
            values = {key: remap_option_default(value, option_mapping)
                      if rules.canonical_property(key) == "defaultValue" else value
                      for key, value in values.items()}
        props.update(validate_creation_properties(component, props, values, context, field=slots))
    seen_refs.add(client_ref)
    if name:
        seen_names.add(name)
    return {
        "clientRef": client_ref,
        "componentName": component,
        "props": props,
    }


def _compile_form_actions(
    base: dict[str, Any],
    slots: Mapping[str, Any],
    items: list[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> None:
    supported_actions = _supported_actions(context)
    if not supported_actions:
        raise CapabilityUnavailable("ACTION_UNSUPPORTED", "宿主 capabilities 未声明可执行表单动作。")
    action_items = [item for item in items if _text(item.get("capability")) in ACTION_KINDS]
    if any(_text(item.get("capability")) == _FIELD_CAPABILITY for item in items):
        raise ValueError("form_actions 提案不能混入字段定义")
    if not action_items:
        raise ValueError("ready 的 form_actions 提案至少包含一个动作")
    if not change_enabled(context):
        raise CapabilityUnavailable("CHANGE_CONTRACT_UNSUPPORTED", "宿主未声明统一变更协议、展示组件及动作版本。")
    version = CHANGE_VERSION
    has_form_config = any(item["capability"] == FORM_CONFIG_ACTION for item in action_items)
    semantic_creation = semantic_creation_in(action_items, context)
    if semantic_creation:
        version = creation_version(context, "append")
        base["catalogVersion"] = context["capabilities"]["catalogVersion"]
    if has_form_config:
        version = FORM_CONFIG_VERSION
    _require_change_target(base)
    actions = []
    batch_refs: set[str] = set()
    existing_nodes = node_index(context.get("currentSchema", {}))
    existing_refs = set(existing_nodes) | {_text(node.get("clientRef")) for node in existing_nodes.values()}
    seen_names = _existing_field_names(context)
    for index, item in enumerate(action_items, start=1):
        action = _text(item.get("capability"))
        if action not in supported_actions:
            raise CapabilityUnavailable("ACTION_UNSUPPORTED", f"宿主未声明支持动作: {action}。")
        _require_profile_action_version(context, action, version)
        action_slots = item.get("slots") if isinstance(item.get("slots"), Mapping) else {}
        payload = deepcopy(action_slots.get("payload")) if isinstance(action_slots.get("payload"), Mapping) else {}
        action_id = _text(action_slots.get("action_id"), f"action-{index:03d}")
        try:
            validate_action(action, payload, context, batch_refs, semantic_creation=semantic_creation)
            if semantic_creation and action == "form.add_component":
                name = payload["props"]["name"]
                try:
                    _validate_field_name(name, context, seen_names)
                except ValueError as error:
                    raise FieldConfigurationError("INVALID_FIELD_NAME", {
                        "component_name": payload["componentName"], **payload["props"]}, "name", str(error)) from error
                seen_names.add(name)
        except FieldConfigurationError as error:
            error.diagnostic["actionId"] = action_id
            error.diagnostic["path"] = f"actions.{action_id}.payload.props.{error.diagnostic['property']}"
            raise
        if payload.get("useSelection") is True:
            if not any(payload.get(key) for key in ("nodeId", "fieldId", "containerId")):
                payload["nodeId"] = target_node_id(payload, context)
            payload.pop("useSelection")
        references = _action_references(payload)
        dependencies = [previous["actionId"] for previous in actions
                        if previous["action"] == "form.add_component" and previous["payload"]["clientRef"] in references]
        node = existing_nodes.get(payload.get("nodeId") or payload.get("fieldId"), {})
        actions.append({"actionId": action_id, "action": action, "payload": payload, "dependsOn": dependencies,
                        "display": component_action_display(action, payload, node)})
        if action == FORM_CONFIG_ACTION:
            prop = next(iter(payload["changes"]))
            actions[-1]["preconditions"] = {"before": form_config_snapshot(prop, context)}
            actions[-1]["display"]["properties"] = {prop: form_config_display(prop, context)}
            base["catalogVersion"] = context.get("capabilities", {}).get("catalogVersion")
        if action == "form.convert_component":
            from .conversion import CONVERSION_EFFECT
            actions[-1]["display"]["effects"] = [CONVERSION_EFFECT]
            base["catalogVersion"] = context.get("capabilities", {}).get("catalogVersion")
        client_ref = _text(payload.get("clientRef"))
        if action == "form.add_component" and client_ref:
            if client_ref in batch_refs or client_ref in existing_refs:
                raise ValueError(f"重复 clientRef: {client_ref}")
            batch_refs.add(client_ref)
    if _text(slots.get("mode"), "append") != "append":
        raise ValueError("增量动作必须使用 append，不能替换已有表单")
    _validate_action_sequence(actions, context)
    if semantic_creation:
        validate_creation_action_versions(
            [action for action in actions if action["action"] != FORM_CONFIG_ACTION], context, "append")
    if has_form_config:
        require_form_config_version(context, actions)
        validate_form_config_candidate(actions, context)
    set_action_draft(
        base, actions, mode="append", action_version=version,
        kind=CHANGE_KIND, title=(
            _text(slots.get("title"), "表单容器设置" if all(action["action"] == FORM_CONFIG_ACTION for action in actions) else "表单变更")
            if has_form_config else _proposal_title(slots, context)
        ),
    )
    _reject_overlaps(actions)
    base["contractVersion"] = CHANGE_CONTRACT


def _require_change_target(base):
    target = base.get("target", {})
    if not target.get("schemaId") or target.get("baseRevision") is None:
        raise CapabilityUnavailable("MISSING_REVISION", "统一变更需要固定 schemaId 和 baseRevision。")


def _reject_overlaps(actions):
    removed = {action["payload"].get("nodeId") or action["payload"].get("fieldId")
               for action in actions if action["action"] == "form.remove_component"}
    for action in actions:
        payload = action["payload"]
        references = _action_references(payload)
        if payload.get("sourceNodeId"):
            references.add(payload["sourceNodeId"])
        if action["action"] != "form.remove_component" and references.intersection(removed):
            raise CapabilityUnavailable("CHANGE_OVERLAP", "本批其他动作引用了将被删除的节点，无法安全合并。")
        if action["action"] == "form.apply_property_change" and payload.get("sourceNodeId"):
            others = [other for other in actions if other is not action and
                      (other["payload"].get("nodeId") or other["payload"].get("fieldId")) == payload["sourceNodeId"]]
            if others:
                raise CapabilityUnavailable("CHANGE_OVERLAP", "属性复制来源同时被修改，无法证明快照仍有效。")
    by_node = {}
    global_actions = []
    for action in actions:
        payload = action["payload"]
        node = payload.get("nodeId") or payload.get("fieldId")
        if node:
            by_node.setdefault(node, []).append(action)
        elif action["action"] not in {"form.add_component", FORM_CONFIG_ACTION}:
            global_actions.append(action)
    if global_actions and len(actions) > 1:
        raise CapabilityUnavailable("CHANGE_OVERLAP", "无法证明表单级或跨字段动作与本批其他动作互不影响，请拆分需求。")
    for group in by_node.values():
        if len(group) < 2:
            continue
        moves = [action for action in group if action["action"] == "form.move_component"]
        properties = [action for action in group if action["action"] != "form.move_component"]
        if len(moves) > 1 or not all(action["action"] == "form.apply_property_change" for action in properties):
            raise CapabilityUnavailable("CHANGE_OVERLAP", "同一节点的生命周期或字段修改与其他动作重叠，无法安全合并。")
        props = [action["payload"]["property"] for action in properties]
        if len(props) != len(set(props)):
            raise CapabilityUnavailable("PROPERTY_CONFLICT", "同一节点同一语义属性不能重复写入。")


def _compile_changes(base, slots, items, context):
    if not change_enabled(context):
        raise CapabilityUnavailable("CHANGE_CONTRACT_UNSUPPORTED", "宿主尚未声明统一变更协议、展示组件及动作版本，不能生成可执行变更提案。")
    _require_change_target(base)
    if slots.get("mode", "append") != "append":
        raise ValueError("统一变更必须使用 append")
    work = [item for item in items if item["capability"] not in _STATE_CAPABILITIES]
    if not work:
        raise ValueError("统一变更至少包含一个动作")
    allowed = set(ACTION_KINDS) | {_FIELD_CAPABILITY, "form.property.change"}
    if any(item["capability"] not in allowed for item in work):
        raise CapabilityUnavailable("CHANGE_ACTION_UNSUPPORTED", "统一变更仅支持字段动作及既有节点的属性修改。")
    fields = [item for item in work if item["capability"] == _FIELD_CAPABILITY]
    raw = [item for item in work if item["capability"] in ACTION_KINDS]
    properties = [item for item in work if item["capability"] == "form.property.change"]
    structural = {item["capability"] for item in raw} & {
        "form.add_component", "form.remove_component", "form.move_component", "form.convert_component",
    }
    default_append_with_removals = structural == {"form.remove_component"} and slots.get("target") is None
    if fields and structural and not default_append_with_removals:
        raise CapabilityUnavailable("CHANGE_POSITION_OVERLAP", "本批结构变更无法确定字段定义的插入位置，请使用明确位置的原始新增动作。")
    compiled = {}
    if raw:
        temp = deepcopy(base)
        _compile_form_actions(temp, {**slots, "mode": "append"}, raw, context)
        if "catalogVersion" in temp:
            base["catalogVersion"] = temp["catalogVersion"]
        for item, action in zip(raw, temp["actions"]):
            compiled[id(item)] = action
    if fields:
        removals_before = None
        if default_append_with_removals:
            removals_before = {}
            preceding_removals = []
            for item in work:
                if item["capability"] == "form.remove_component":
                    preceding_removals.append(compiled[id(item)])
                elif item["capability"] == _FIELD_CAPABILITY:
                    removals_before[id(item)] = preceding_removals.copy()
        temp = deepcopy(base)
        _compile_form_fields(temp, {**slots, "mode": "append"}, fields, context, removals_before=removals_before)
        for item, action in zip(fields, temp["actions"]):
            compiled[id(item)] = action
        if removals_before is not None:
            # These indexes assume all earlier structural actions are selected.
            preceding_structure = []
            for item in work:
                if item["capability"] in {"form.remove_component", _FIELD_CAPABILITY}:
                    action = compiled[id(item)]
                    if item["capability"] == _FIELD_CAPABILITY:
                        action["dependsOn"] = preceding_structure.copy()
                    preceding_structure.append(action["actionId"])
    if properties:
        begin = {"capability": "proposal.begin", "slots": {**slots, "result_kind": "property_changes"}}
        temp = compile_property_request([begin, *properties], context, base)
        if temp["status"] != "ready":
            if temp["status"] != "no_change" or not (fields or raw):
                return temp
            raise CapabilityUnavailable("CHANGE_NOOP_PROPERTIES", "混合批次包含无变化属性，请刷新并移除这些建议。")
        for item, action in zip(properties, temp["actions"]):
            compiled[id(item)] = action
        base["catalogVersion"] = temp["catalogVersion"]
    actions = [compiled[id(item)] for item in work]
    _reject_overlaps(actions)
    _validate_action_sequence(actions, context)
    version = CHANGE_VERSION
    if any(item.get("slots", {}).get("properties") for item in fields) or semantic_creation_in(raw, context):
        version = creation_version(context, "append")
        base["catalogVersion"] = context["capabilities"]["catalogVersion"]
        for action in actions:
            if action["action"] == "form.add_component":
                validate_action(action["action"], action["payload"], context, set(), semantic_creation=True)
        validate_creation_action_versions(
            [action for action in actions if action["action"] != FORM_CONFIG_ACTION], context, "append")
    if any(action["action"] == FORM_CONFIG_ACTION for action in actions):
        require_form_config_version(context, actions)
        validate_form_config_candidate(actions, context)
        version = FORM_CONFIG_VERSION
        base["catalogVersion"] = context["capabilities"]["catalogVersion"]
    set_action_draft(base, actions, mode="append", action_version=version,
                     kind=CHANGE_KIND, title=(
                         _text(slots.get("title"), "表单容器设置" if all(action["action"] == FORM_CONFIG_ACTION for action in actions) else "表单变更")
                         if version == FORM_CONFIG_VERSION else _proposal_title(slots, context)))
    base["contractVersion"] = CHANGE_CONTRACT
    return base


def _action_references(value: Any) -> set[str]:
    references: set[str] = set()
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key in {"fieldId", "nodeId", "fieldRef", "clientRef", "sourceFieldId", "targetFieldId", "anchorNodeId"} and isinstance(child, str):
                references.add(child)
            else:
                references.update(_action_references(child))
    elif isinstance(value, list):
        for child in value:
            references.update(_action_references(child))
    return references


def _validate_action_sequence(actions: list[dict[str, Any]], context: Mapping[str, Any]) -> list | None:
    from .conversion import validate_replacement_batch
    validate_replacement_batch(actions, context)
    schema = context.get("currentSchema", {})
    fields = deepcopy(schema.get("fields"))
    if not isinstance(fields, list) or any(not isinstance(field, Mapping) or field.get("children") or field.get("fields") for field in fields):
        return
    require_flow(context)
    for action in actions:
        payload = action["payload"]
        kind = action["action"]
        if kind == "form.add_component":
            target = payload.get("target", {})
            index = len(fields) if target.get("kind") == "root" and "index" not in target else _field_insertion_index(target, fields, context)
            field = {key: deepcopy(payload[key]) for key in ("clientRef", "componentName", "props") if key in payload}
            if payload.get("componentName") not in RESTRICTED_COMPONENTS and requires_name(payload.get("componentName")):
                _validate_field_name(payload.get("props", {}).get("name", ""), context,
                    {node.get("props", {}).get("name") for node in fields if node.get("props", {}).get("name")})
            fields.insert(index, field)
            continue
        if kind not in {"form.update_component", "form.update_component_options", "form.convert_component", "form.remove_component", "form.move_component"}:
            continue
        node_id = target_node_id(payload, context)
        index = next((index for index, field in enumerate(fields) if node_id in {field.get("id"), field.get("clientRef")}), None)
        if index is None:
            raise ValueError(f"动作引用了已删除或不存在的节点: {node_id}")
        field = fields[index]
        if kind == "form.remove_component":
            fields.pop(index)
        elif kind == "form.move_component":
            fields.pop(index)
            target = payload.get("target", {})
            if target.get("kind") == "relative" and target.get("anchorNodeId") == node_id:
                destination = index
            elif target.get("kind") == "root" and "index" not in target:
                destination = len(fields)
            else:
                destination = _field_insertion_index(target, fields, context)
            fields.insert(destination, field)
    return fields


def _validate_field_name(name: str, context: Mapping[str, Any], seen_names: set[str]) -> None:
    rules = _field_name_rules(context)
    pattern = _text(rules.get("pattern"), _FIELD_NAME_PATTERN)
    max_length = _positive_int(rules.get("maxLength"), 50)
    reserved = {str(value) for value in rules.get("reserved", [])} if isinstance(rules.get("reserved"), list) else set()
    if not name or len(name) > max_length or not re.fullmatch(pattern, name):
        raise ValueError(f"字段 name 不符合规则: {name or '<empty>'}")
    if name in reserved:
        raise ValueError(f"字段 name 为保留名: {name}")
    if name in seen_names:
        raise ValueError(f"字段 name 重复: {name}")


def _normalize_options(value: Any, context: Mapping[str, Any], *, next_value_seed: int = 1) -> list[dict[str, str]]:
    if not isinstance(value, list) or not value:
        raise ValueError("选项组件必须包含至少一个 option")
    rules = context.get("optionRules") if isinstance(context.get("optionRules"), Mapping) else {}
    max_options = _positive_int(rules.get("maxOptions"), 100)
    if len(value) > max_options:
        raise ValueError(f"选项数量超过宿主限制: {max_options}")
    result: list[dict[str, str]] = []
    seen_values: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            raise ValueError("option 必须是对象")
        if set(item) - {"label", "value"}:
            reject_properties("options", set(item) - {"label", "value"}, "新增选项不能夹带身份或内部配置")
        if not isinstance(item.get("label"), str) or not isinstance(item.get("value"), str):
            raise ValueError("option.label 和 option.value 必须为非空文本")
        label = _text(item.get("label"))
        option_value = _text(item.get("value"))
        if not label or not option_value:
            raise ValueError("option.label 和 option.value 不能为空")
        if option_value in seen_values:
            raise ValueError(f"option.value 重复: {option_value}")
        seen_values.add(option_value)
        result.append({"label": label, "value": option_value})
    from .components.definitions._shared.choice import numeric_option_values
    return numeric_option_values(result, next_value_seed)[0]


def _validate_existing_schema(schema: Mapping[str, Any]) -> None:
    """Preserved host nodes need valid identities, not creation authorization."""
    fields = schema.get("fields")
    if not isinstance(fields, list):
        raise ValueError("完整 FormSchema 必须包含 fields 数组")
    seen: set[str] = set()
    for field in fields:
        if not isinstance(field, Mapping):
            raise ValueError("fields 中存在非法节点")
        node_id = _text(field.get("id"))
        component = _text(field.get("componentName"))
        if not node_id or node_id in seen:
            raise ValueError("完整 FormSchema 的节点 ID 必须存在且唯一")
        seen.add(node_id)
        if not component:
            raise ValueError("完整 FormSchema 的节点必须包含 componentName")


def _require_profile_action_version(context: Mapping[str, Any], action: str, version: str) -> None:
    if "propertyEditing" in context.get("capabilities", {}) and not declared(context.get("supportedActionVersions", {}).get(action), version):
        raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", f"本轮宿主未开放 {action} 的 {version}。")


def _supported_actions(context: Mapping[str, Any]) -> set[str]:
    caps = context.get("capabilities", {})
    if "propertyEditing" in caps:
        versions = context.get("supportedActionVersions", {})
        return {action for action in caps.get("actions", [])
                if isinstance(versions, Mapping) and isinstance(versions.get(action), list) and versions[action]}
    result: set[str] = set()
    _collect_action_names(context.get("capabilities"), result)
    _collect_action_names(context.get("supportedActionVersions"), result)
    return result


def _collect_action_names(value: Any, output: set[str]) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if isinstance(key, str) and key.startswith("form."):
                output.add(key)
            if key in {"action", "actionName"} and isinstance(child, str) and child.startswith("form."):
                output.add(child)
            elif key in {"actions", "supportedActions"}:
                _collect_action_names(child, output)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, str) and child.startswith("form."):
                output.add(child)
            else:
                _collect_action_names(child, output)


def _field_name_rules(context: Mapping[str, Any]) -> dict[str, Any]:
    value = context.get("fieldNameRules")
    return dict(value) if isinstance(value, Mapping) else {}


def _existing_field_names(context: Mapping[str, Any]) -> set[str]:
    schema = context.get("currentSchema") if isinstance(context.get("currentSchema"), Mapping) else {}
    names: set[str] = set()
    for node in node_index(schema).values():
        props = node.get("props") if isinstance(node.get("props"), Mapping) else {}
        name = _text(props.get("name"))
        if name:
            names.add(name)
    return names


def _is_blank_canvas(context: Mapping[str, Any]) -> bool:
    canvas = context.get("canvas") if isinstance(context.get("canvas"), Mapping) else {}
    schema = context.get("currentSchema") if isinstance(context.get("currentSchema"), Mapping) else {}
    fields = schema.get("fields")
    return isinstance(fields, list) and not fields and canvas.get("isBlank") is not False


def _proposal_target(context: Mapping[str, Any]) -> dict[str, Any]:
    target = context.get("target") if isinstance(context.get("target"), Mapping) else {}
    result = {
        key: deepcopy(target[key])
        for key in ("schemaId", "appId", "formId", "layoutId", "baseRevision")
        if key in target
    }
    if "baseRevision" not in result and "revision" in target:
        result["baseRevision"] = deepcopy(target["revision"])
    return result


def _proposal_id(context: Mapping[str, Any], items: list[Mapping[str, Any]]) -> str:
    raw = json.dumps(
        {"requestId": context.get("requestId"), "target": context.get("target", {}), "items": items},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return "proposal-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _diagnostic(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _completed(proposal: dict[str, Any]) -> dict[str, Any]:
    return {"status": "completed", "output": {"form_proposal": proposal}, "summary": proposal["summary"]}


def _first_mapping(source: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        value = source.get(key)
        if isinstance(value, Mapping):
            return deepcopy(dict(value))
    return {}


def _positive_int(value: Any, fallback: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else fallback


def _text(value: Any, fallback: str = "") -> str:
    text = str(value or "").strip()
    return text or fallback
