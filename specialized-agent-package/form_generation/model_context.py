"""Build small model views; compiler authorization always uses the host snapshot."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .components import COMPONENT_LABELS, PROPERTY_COMPONENTS, get_component_rules
from .components.validation import Rejected, validate_schema
from .context_contract import execution_definition
from .host import component_catalog, node_index, writable_props
from .modes import CapabilityUnavailable, canonical_canvas, require_flow, validate_scope

CONVERSATION_CONTEXT_RULE = (
    "contextState是Python依据本轮宿主事实生成的上下文状态：pending时proposalDraft是当前选定完整草稿，"
    "可用于解释方案内容及续改，但不能称为已应用。applied/absent时不从历史产物恢复pending，"
    "修改或查询已应用表单使用本轮currentSchema及真实节点；unavailable时说明code/message所示缺口，"
    "不能靠历史正文补造完整草稿。用户明确问当前画布时始终读取本轮快照，不用待确认配置回答当前值。"
    "用户仅追问刚才为什么未生成、哪一项无法表达时，属于上一轮表单结果解释，不是新字段需求或附件解析。"
    "依据本轮实际可见会话历史中刚才提案的summary/diagnostics，逐项说明具体字段、配置和阻断原因，"
    "不反问哪份文档、接口或模块，不重新生成组件或读取附件。只读解释返回no_change且无动作、baseProposalId或清除指令。"
    "历史中只有数量而无明细时，明确说上一条结果未保留具体项、当前无法确定，不猜测未支持项，"
    "不把缺少历史诊断误报成用户未提供文档；历史解释不授权画布操作。"
    "若同时明确要求重试或修改，另按本轮完整需求、真实材料及快照处理，不以只读解释省略操作要求。"
)


def _conversation_context(context: Mapping[str, Any], *, include_draft=True) -> dict[str, Any]:
    from .proposal_revision import pending_proposal
    state = {"canvasSource": "currentSchema", "draftStatus": "absent"}
    result = {"proposalId": context.get("proposalId", ""),
              "executionResult": deepcopy(context.get("executionResult", {})),
              "proposalDraft": None, "contextState": state}
    draft = context.get("proposalDraft")
    if context.get("proposalMarkerConflict"):
        state.update(draftStatus="unavailable", code="PROPOSAL_MARKER_CONFLICT",
                     message="最近成功应用的提案标记不一致，不能选择草稿上下文。")
        return result
    if draft is None:
        return result
    proposal_id = draft.get("proposalId") if isinstance(draft, Mapping) else None
    if isinstance(proposal_id, str) and proposal_id and proposal_id == result["proposalId"]:
        state["draftStatus"] = "applied"
        return result
    if not include_draft:
        state.update(draftStatus="unavailable", code="PROPOSAL_DRAFT_NOT_SELECTED",
                     message="当前任务未选择待确认草稿，仅使用真实画布；不从历史恢复草稿。")
        return result
    try:
        if not isinstance(proposal_id, str) or not proposal_id.strip():
            raise CapabilityUnavailable("INVALID_PROPOSAL_DRAFT", "未取得完整待确认提案标识，不能依赖聊天历史补造草稿。")
        result["proposalDraft"] = pending_proposal(context, proposal_id)
        state["draftStatus"] = "pending"
    except CapabilityUnavailable as error:
        state.update(draftStatus="unavailable", code=error.code, message=str(error))
    return result


def requirement_context(context: Mapping[str, Any]) -> dict[str, Any]:
    from .action_rules import ACTION_KINDS
    from .creation import creation_availability
    from .persistence import binding_state
    from .proposal import _host_snapshot
    from .form_config import property_index
    context = _host_snapshot(context)
    caps = context.get("capabilities", {})
    catalog = component_catalog(caps)
    policies = context.get("nodePolicies", {})
    nodes = []
    canvas_components = set()
    for node_id, node in node_index(context.get("currentSchema", {})).items():
        props = node.get("props", {})
        component = node.get("componentName")
        if isinstance(component, str):
            canvas_components.add(component)
        policy = policies.get(node_id, {})
        nodes.append({"nodeId": node_id, "componentName": component,
                      "bindingState": binding_state(node, context),
                      "policy": {key: deepcopy(policy[key]) for key in (
                          "canRead", "canModify", "canRemove", "canMove", "canConvert",
                          "lockedProperties", "readOnlyProperties") if key in policy},
                      **{key: deepcopy(props[key]) for key in ("label", "name", "enableCustomTitle", "customTitle") if key in props}})
    return {"canvas": canonical_canvas(context.get("canvas")), "selection": deepcopy(context.get("selection", {})),
            "supportedActions": deepcopy(context.get("capabilities", {}).get("actions", [])),
            **_conversation_context(context),
            "capabilityIndex": {
                "actions": [name for name in caps.get("actions", [])
                            if name in ACTION_KINDS or name == "form.apply_property_change"],
                "componentConversion": {key: deepcopy(caps["componentConversion"][key])
                    for key in ("contractVersion", "atomic")
                    if key in caps.get("componentConversion", {})},
            },
            "formPropertyIndex": property_index(),
            "nodes": nodes, "components": [{"componentName": name, "label": label,
                "hostDeclared": name in catalog and catalog[name].get("supported") is not False,
                "create": creation_availability(name, context),
                **({"propertyIndex": get_component_rules(name).property_name_index(executable=True),
                    **_requirement_default_rule(name, catalog.get(name, {}), context)}
                   if name in canvas_components and name in PROPERTY_COMPONENTS else {})}
                for name, label in COMPONENT_LABELS.items()]}


def _property_view(component: str, prop: str, metadata: Mapping[str, Any], context: Mapping[str, Any]) -> dict[str, Any]:
    rules = get_component_rules(component)
    prop = rules.canonical_property(prop)
    if prop not in rules.properties:
        raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"{component}.{prop} 未登记。")
    grant = metadata.get("properties", {}).get(prop)
    if not isinstance(grant, Mapping) or grant.get("supported") is False:
        raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"{component}.{prop} 未获宿主授权。")
    require_flow(context, properties=True)
    definition = execution_definition(component, prop, grant, context.get("capabilities", {}).get("propertyRules", {}))
    validate_scope(definition, context, f"{component}.{prop}")
    rule = rules.properties[prop]
    display = rules.property_metadata(prop)
    if "options" in display:
        options = []
        for option in display["options"]:
            try:
                validate_schema(option["value"], definition["valueSchema"])
                options.append(option)
            except Rejected:
                pass
        display["options"] = options
    # The host execution contract may retain lockAfterSave for compatibility, while
    # the local component rule can explicitly make a property editable after save.
    saved_lock = bool(definition.get("savedLock", definition.get("lockedWhenSaved", False)) or rule.saved_lock)
    if rule.editable_after_save:
        saved_lock = False
    raw_content = rules.default_content_schema() if prop == "defaultValue" else None
    return {**{key: deepcopy(definition[key]) for key in ("operations", "valueSchema", "default", "clearValue", "reset", "writable", "readable") if key in definition},
            **({"rawContentSchema": raw_content} if raw_content else {}),
            **display, "description": rule.description,
            "savedLock": saved_lock,
            "editableAfterSave": rule.editable_after_save,
            "dependencies": list(rules.dependencies(prop))}


def _requirement_default_rule(component: str, metadata: Mapping[str, Any], context: Mapping[str, Any]) -> dict[str, Any]:
    rules = get_component_rules(component)
    if "defaultValue" not in rules.properties:
        return {}
    try:
        if metadata.get("supported") is False:
            raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"{component} 未获宿主授权。")
        view = _property_view(component, "defaultValue", metadata, context)
    except (CapabilityUnavailable, Rejected) as error:
        return {"defaultValueRule": {"supported": False, "code": error.code, "reason": str(error)}}
    contract = {key: deepcopy(view[key]) for key in (
        "operations", "valueSchema", "rawContentSchema", "default", "clearValue", "reset", "writable", "readable", "description")
        if key in view}
    return {"defaultValueRule": {"supported": True, **contract}}


def model_host_context(context: Mapping[str, Any], scope: Mapping[str, Any] | None = None) -> dict[str, Any]:
    from .creation import (BASIC_PROPERTIES, RESTRICTED_COMPONENTS, creation_availability, creation_definitions,
                           creation_enabled, locally_creatable, props_schema, validate_creation_definition)
    from .proposal import _host_snapshot
    from .form_config import model_view, property_index
    context = _host_snapshot(context)
    if scope is None:
        catalog = component_catalog(context.get("capabilities"))
        scope = {"components": list(catalog), "properties": [
            {"component_name": name, "property": prop}
            for name, metadata in catalog.items() if name in PROPERTY_COMPONENTS
            for prop in metadata.get("properties", {})],
            "node_ids": list(node_index(context.get("currentSchema", {}))),
            "form_properties": list(property_index()) if context.get("capabilities", {}).get("formConfig") else [],
        }
    result = {key: deepcopy(context[key]) for key in (
        "requestId", "target", "schemaVersion", "selection", "canvas", "fieldNameRules", "optionRules",
        "supportedActionVersions", "history", "rules", "linkages") if key in context}
    result.update(_conversation_context(context, include_draft=not scope.get("omit_conversation")))
    result["canvas"] = canonical_canvas(context.get("canvas"))
    nodes = set(scope.get("node_ids", []))
    requested = {}
    for item in scope.get("properties", []) if not scope.get("knowledge_only") else []:
        requested.setdefault(item["component_name"], set()).add(item["property"])
    names = set(scope.get("components", [])) | set(requested)
    schema = context.get("currentSchema", {})
    result["currentSchema"] = {key: deepcopy(value) for key, value in schema.items() if key != "fields"}
    result["currentSchema"]["fields"] = [deepcopy(node) if node.get("id") in nodes else {
        key: deepcopy(value) for key, value in node.items() if key in ("id", "componentName", "componentCategory")
    } | {"props": {key: deepcopy(value) for key, value in node.get("props", {}).items() if key in ("label", "name", "enableCustomTitle", "customTitle")}}
        for node in schema.get("fields", [])
        if node.get("id") in nodes or scope.get("include_root_summaries", True)]
    caps = context.get("capabilities", {})
    result["capabilities"] = {key: deepcopy(caps[key]) for key in (
        "contextVersion", "catalogVersion", "supportedProposalContracts", "supportedActionVersions", "supportedPresentationKinds", "actions", "propertyEditing", "componentCreation", "componentConversion", "unsupportedIntents",
        "validators", "validationCatalog", "remoteValidators", "functions", "formulaFunctions", "functionCatalog", "dataSources", "dataSourceCatalog", "queries") if key in caps}
    result["resolvedProperties"] = {key: deepcopy(value) for key, value in context.get("resolvedProperties", {}).items() if key in nodes}
    result["nodePolicies"] = {key: deepcopy(value) for key, value in context.get("nodePolicies", {}).items() if key in nodes}
    catalog = component_catalog(caps)
    filtered = {}
    unavailable = [{"componentName": name, "reason": "本轮宿主未声明该组件。"} for name in sorted(names - catalog.keys())]
    for name, metadata in catalog.items():
        if name not in names:
            continue
        try:
            require_flow(context)
            validate_scope(metadata, context, name)
            if metadata.get("supported") is False:
                raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", "本轮宿主明确关闭该组件。")
        except CapabilityUnavailable as error:
            unavailable.append({"componentName": name, "reason": str(error)})
            continue
        visible = {key: deepcopy(metadata[key]) for key in ("componentLabel", "devices", "layouts", "supported") if key in metadata}
        if "writableProps" in metadata and not scope.get("creation_only"):
            try:
                allowed = writable_props(name, caps, context=context)
                visible["writableProps"] = [prop for prop in metadata["writableProps"] if prop in allowed]
            except CapabilityUnavailable:
                visible["writableProps"] = []
        try:
            allowed = writable_props(name, caps, creation=True, context=context)
            visible["create"] = {"writableProps": [prop for prop in metadata["create"]["writableProps"] if prop in allowed]}
        except CapabilityUnavailable as error:
            visible["create"] = {"supported": False, "writableProps": [],
                                 "code": error.code, "reason": str(error)}
        if scope.get("creation_only"):
            visible["create"].update(creation_availability(name, context))
        if name in PROPERTY_COMPONENTS and isinstance(metadata.get("create"), Mapping):
            definitions = metadata["create"].get("properties")
            if creation_enabled(context) and isinstance(definitions, Mapping):
                creation_props = {}
                for prop, definition in definitions.items():
                    if prop not in requested.get(name, set()) or not locally_creatable(name, prop):
                        continue
                    try:
                        schema = validate_creation_definition(name, prop, definition, context)
                    except (CapabilityUnavailable, Rejected):
                        continue
                    rules = get_component_rules(name)
                    display = rules.property_metadata(prop)
                    raw_content = rules.default_content_schema() if prop == "defaultValue" else None
                    creation_props[prop] = {"valueSchema": deepcopy(schema), **display,
                        **({"rawContentSchema": raw_content} if raw_content else {})}
                if creation_props and visible["create"].get("supported") is not False:
                    visible["create"]["properties"] = creation_props
        if name in PROPERTY_COMPONENTS and not scope.get("creation_only"):
            visible["properties"] = {}
            for prop in sorted(requested.get(name, [])):
                try:
                    canonical = get_component_rules(name).canonical_property(prop)
                    visible["properties"][canonical] = _property_view(name, prop, metadata, context)
                except (CapabilityUnavailable, Rejected) as error:
                    unavailable.append({"componentName": name, "property": prop, "reason": str(error)})
        if scope.get("creation_only") and name in PROPERTY_COMPONENTS:
            rules = get_component_rules(name)
            basic = set(visible["create"].get("writableProps", []))
            raw = set() if name in RESTRICTED_COMPONENTS else {
                rules.canonical_property(prop) for prop in props_schema(name, basic)["properties"]}
            for prop in sorted(requested.get(name, set())):
                if prop in visible["create"].get("properties", {}) or prop in raw - BASIC_PROPERTIES:
                    continue
                try:
                    if prop in BASIC_PROPERTIES:
                        from .host import validate_writable_props
                        validate_writable_props(name, {prop: ""}, caps, creation=True, context=context)
                    else:
                        definitions = creation_definitions(name, context)
                        if not locally_creatable(name, prop):
                            raise CapabilityUnavailable("UNSUPPORTED_CREATION_PROPERTY", "此配置未登记受控新增规则或仍在暂缓范围。")
                        validate_creation_definition(name, prop, definitions.get(prop), context)
                except (CapabilityUnavailable, Rejected) as error:
                    unavailable.append({"componentName": name, "property": prop, "operation": "create",
                                        "code": error.code, "reason": str(error)})
        filtered[name] = visible
    result["capabilities"]["components"] = filtered
    form_properties, form_unavailable = model_view(context, list(scope.get("form_properties", [])))
    if form_properties:
        config = caps["formConfig"]
        result["capabilities"]["formConfig"] = {
            "version": config["version"], "atomic": config["atomic"], "properties": form_properties,
        }
        if "rules" in config:
            result["capabilities"]["formConfig"]["rules"] = deepcopy(config["rules"])
    unavailable.extend(form_unavailable)
    result["unavailableRequirements"] = unavailable
    return result
