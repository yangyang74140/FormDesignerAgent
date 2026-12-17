"""Deterministic property IR compiler; host execution is deliberately external.

form_context.v2 resolves a verified packaged capability baseline with explicit
runtime narrowing and real handler/scope authorization. Execution schemas/defaults come
from packaged contracts; node policies and resolved state remain host facts.
Saved locks, bounded values, references and final candidate checks are independent
of model-visible rules. Queries are read-only; property rule/linkage writes remain
unsupported under the current action contract.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import re
from typing import Any, Mapping

from .host import CapabilityUnavailable, require_component
from .capability_profile import ResolvedCapabilities
from .persistence import binding_state
from .modes import canonical_canvas, require_flow, validate_scope
from .drafts import set_action_draft
from .contracts import CHANGE_CONTRACT, CHANGE_KIND, CHANGE_VERSION, change_enabled
from .components import PROPERTY_COMPONENTS, get_component_rules, property_names
from .components.common import ACCESS as _ACCESS, ACCESS_DEFAULTS as _ACCESS_DEFAULTS, ALIASES as _ALIASES, STORAGE as _STORAGE
from .components.validation import Rejected as _Rejected, reject as _reject, validate_schema as _schema

PROPERTY_RESULT_KINDS = frozenset({"property_changes", "property_query", "property_undo"})
PROPERTY_ACTION_VERSION = "form_property_actions.v1"
COMPONENTS = PROPERTY_COMPONENTS
_FORBIDDEN = frozenset({"name", "identifiers", "id", "__proto__", "prototype", "constructor"})
_BULK_REQUIRED_SKIP_CODES = frozenset({
    "UNSUPPORTED_COMPONENT", "UNSUPPORTED_PROPERTY", "PROPERTY_READ_ONLY",
    "NODE_READ_ONLY", "SAVED_PROPERTY_LOCKED", "MISSING_NODE_POLICY",
    "FIELD_BINDING_UNKNOWN", "OPERATION_UNSUPPORTED",
})


def property_capabilities() -> list[dict[str, Any]]:
    """Native Capability IR; definitions do not imply host execution support."""
    target = {"node_id": {"type": "string"}, "use_selection": {"type": "boolean"}, "node_label": {"type": "string"}, "node_name": {"type": "string"}}
    definitions = [
        ("form.property.change", ["property", "operation"], {**target, "property": {"type": "string"}, "operation": {"enum": ["set", "clear", "unset", "reset", "copy"]}, "value": {}, "selected": {"type": "boolean", "default": True}, "source_node_id": {"type": "string"}, "source_property": {"type": "string"}}, "单项语义属性操作。仅宿主注册能力可执行；复制读取真实来源；不写 JS、身份或任意路径。"),
        ("form.property.query", ["property"], {**target, "property": {"type": "string"}}, "只读查询存储状态、有效值及来源，不生成修改动作。"),
        ("form.property.undo", ["transaction_id"], {"transaction_id": {"type": "string"}}, "仅撤销宿主历史明确声明可撤销的当前事务，禁止自行构造逆补丁。"),
    ]
    return [{"capability": name, "semantics": text, "slots_schema": {"type": "object", "required": required, "additionalProperties": False, "properties": props}} for name, required, props, text in definitions]


_JSON_DIAGNOSTIC_VERSION = "property-json.v1"
_JSON_FORBIDDEN_KEYS = frozenset({"__proto__", "prototype", "constructor"})
_JSON_PATH_KEYS = frozenset({
    "capability", "slots", "property", "operation", "value", "selected", "node_id", "node_label", "node_name",
    "requestId", "schemaVersion", "target", "schemaId", "formId", "revision", "currentSchema", "fields", "props",
    "selection", "canvas", "capabilities", "components", "contextVersion", "propertyRules", "definitionRef", "handlers",
    "create", "properties", "valueSchema", "schema", "type", "items", "oneOf", "anyOf",
    "enum", "const", "default", "reset", "clearValue", "minimum", "maximum", "required", "additionalProperties",
    "resolvedProperties", "stored", "exists", "resolvedValue", "source", "nodePolicies", "allowedProperties",
    "operations", "handlerId", "supportedActionVersions", "fieldNameRules", "optionRules", "history", "rules",
    "linkages", "executionResult", "dataSource", "children", "access",
}) | frozenset(COMPONENTS) | frozenset(name for component in COMPONENTS for name in property_names(component))


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    return {str: "string", bool: "boolean", int: "number", float: "number"}.get(type(value), "non_json")


def _json_issue(value: Any, depth: int = 0, *, max_depth: int = 30,
                display_path: str = "$", profile_path: tuple[Any, ...] | None = None) -> dict[str, Any] | None:
    def issue(reason: str, actual: Any = value, location: str = display_path, **details: Any) -> dict[str, Any]:
        bounded_path = location if len(location) <= 400 else location[:200] + "..." + location[-197:]
        return {"path": bounded_path, "reason": reason, "actualType": _json_type(actual), **details}

    if depth > max_depth:
        return issue("max_depth_exceeded", depth=depth, limit=max_depth)
    if value is None or type(value) in (str, bool, int):
        return None
    if type(value) is float:
        return None if math.isfinite(value) else issue("non_finite_number")
    if not isinstance(value, (dict, list)):
        return issue("unsupported_type")
    if len(value) > 1000:
        return issue("max_items_exceeded", count=len(value), limit=1000)
    entries = value.items() if isinstance(value, dict) else enumerate(value)
    for ordinal, (key, child) in enumerate(entries, 1):
        if isinstance(value, dict):
            key_path = f"{display_path}.<key#{ordinal}>"
            if not isinstance(key, str):
                return issue("non_string_key", key, key_path)
            if key in _JSON_FORBIDDEN_KEYS:
                return issue("forbidden_key", key, key_path)
            child_path = f"{display_path}.{key}" if key in _JSON_PATH_KEYS else key_path
        else:
            child_path = f"{display_path}[{key}]"
        child_profile_path = (*profile_path, key) if profile_path is not None else None
        child_max_depth = max_depth
        # 只有已解析包内基线的 create.properties.*.valueSchema 使用元数据预算；
        # 网络目录、默认值、表单快照和请求值仍保持 30 层业务数据限制。
        if (profile_path is not None and len(profile_path) == 6
                and profile_path[:2] == ("capabilities", "components")
                and profile_path[3:5] == ("create", "properties") and key == "valueSchema"):
            child_max_depth, child_profile_path = 96, None
        failure = _json_issue(child, depth + 1, max_depth=child_max_depth,
                              display_path=child_path, profile_path=child_profile_path)
        if failure is not None:
            return failure
    return None


def _json_safe(value: Any, depth: int = 0, *, max_depth: int = 30) -> bool:
    return _json_issue(value, depth, max_depth=max_depth) is None


def _input_json_diagnostic(items: Any, context: Any) -> dict[str, Any] | None:
    if not isinstance(context, dict):
        source, failure = "host_context", {"path": "$", "reason": "invalid_root_type", "actualType": _json_type(context), "expectedType": "object"}
    elif not isinstance(items, list):
        source, failure = "property_request", {"path": "$", "reason": "invalid_root_type", "actualType": _json_type(items), "expectedType": "array"}
    else:
        source, failure = "property_request", _json_issue(items)
        if failure is None:
            profile_path = () if isinstance(context.get("capabilities"), ResolvedCapabilities) else None
            source, failure = "host_context", _json_issue(context, profile_path=profile_path)
        if failure is None:
            return None
    reasons = {
        "invalid_root_type": "根容器类型不正确", "max_depth_exceeded": "嵌套深度超限",
        "max_items_exceeded": "单个容器的成员数量超限", "non_finite_number": "存在非有限数值",
        "unsupported_type": "存在非 JSON 类型", "non_string_key": "对象键不是字符串",
        "forbidden_key": "对象含禁止的原型键",
    }
    label = "属性请求" if source == "property_request" else "宿主上下文"
    message = f"{label} JSON 校验失败：{failure['path']}，{reasons[failure['reason']]}（类型 {failure['actualType']}"
    if "limit" in failure:
        message += f"，上限 {failure['limit']}，实际 {failure.get('depth', failure.get('count'))}"
    message += f"；诊断 {_JSON_DIAGNOSTIC_VERSION}）。本次未生成可执行草稿；此错误不表示宿主快照缺失。"
    return {"code": "INVALID_INPUT", "message": message, "diagnosticVersion": _JSON_DIAGNOSTIC_VERSION,
            "source": source, **failure}


def _context_json_safe(context: dict[str, Any]) -> bool:
    # A bounded 16-level tree schema nests metadata deeper than its actual values.
    catalog_keys = {"components", "componentCatalog", "componentCapabilities", "propertyCatalog"}
    caps = context.get("capabilities")
    if not isinstance(caps, dict):
        return _json_safe(context)
    if len(caps) > 1000:
        return False
    metadata = {key: caps[key] for key in catalog_keys if key in caps}
    shallow = {**context, "capabilities": {key: value for key, value in caps.items() if key not in catalog_keys}}
    return _json_safe(shallow) and _json_safe(metadata, depth=2, max_depth=96)


def _id(prefix: str, value: Any) -> str:
    return prefix + hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()[:20]


def _nodes(schema: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    def walk(items: Any) -> None:
        if not isinstance(items, list):
            _reject("INVALID_SNAPSHOT", "节点列表无效。")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("props", {}), dict):
                _reject("INVALID_SNAPSHOT", "节点快照无效。")
            out.append(item)
            if "children" in item:
                walk(item["children"])
    walk(schema.get("fields", []))
    if len({n["id"] for n in out}) != len(out):
        _reject("INVALID_SNAPSHOT", "节点 ID 不唯一。")
    return out


def _target(slots: Mapping[str, Any], nodes: list[dict[str, Any]], context: Mapping[str, Any]) -> dict[str, Any]:
    if "use_selection" in slots and type(slots["use_selection"]) is not bool:
        _reject("INVALID_TARGET", "use_selection 必须为 boolean。")
    selectors = []
    for slot, key in (("node_id", "id"), ("node_label", "label"), ("node_name", "name")):
        if slot in slots:
            if not isinstance(slots[slot], str) or not slots[slot]:
                _reject("TARGET_REQUIRED", "目标不明确，请选择组件。", True)
            matches = {n["id"] for n in nodes if (n.get(key) if key == "id" else n.get("props", {}).get(key)) == slots[slot]}
            if slot == "node_label":
                matches.update(n["id"] for n in nodes if n.get("props", {}).get("enableCustomTitle") is True
                               and isinstance(n["props"].get("customTitle"), str)
                               and n["props"]["customTitle"].strip() and n["props"]["customTitle"] == slots[slot])
            selectors.append(matches)
    if slots.get("use_selection"):
        selected = context.get("selection", {}).get("nodeId")
        selectors.append({n["id"] for n in nodes if n["id"] == selected})
    if not selectors or any(len(s) != 1 for s in selectors) or len(set.union(*selectors)) != 1:
        _reject("TARGET_REQUIRED", "目标不存在、重复或选择为空，请明确一个组件。", True)
    node_id = next(iter(selectors[0]))
    return next(n for n in nodes if n["id"] == node_id)


def _canonical(prop: Any, component: str | None = None) -> str:
    if not isinstance(prop, str) or not prop or prop in _FORBIDDEN or "." in prop or "[" in prop:
        _reject("FORBIDDEN_PROPERTY", "禁止修改身份、路径或未知属性。")
    canonical = get_component_rules(component).canonical_property(prop) if component in COMPONENTS else _ALIASES.get(prop, prop)
    if canonical in _FORBIDDEN:
        _reject("FORBIDDEN_PROPERTY", "数据库字段名称属于字段身份；仅新增时可生成，暂不支持修改已有字段。")
    return canonical


def _definition(node: dict[str, Any], prop: str, caps: Mapping[str, Any], context: Mapping[str, Any]) -> dict[str, Any]:
    component = node.get("componentName")
    if component not in COMPONENTS:
        _reject("UNSUPPORTED_COMPONENT", "不支持系统组件或容器属性。")
    if prop not in property_names(component):
        prefix = "暂时还不支持禁用" if prop == "disabled" else "暂时还不支持所请求的属性"
        _reject("UNSUPPORTED_PROPERTY", f"{prefix}：组件 {component} 没有注册的内置语义 {prop}。")
    try:
        require_component(component, caps, context=context)
    except CapabilityUnavailable as error:
        _reject(error.code, str(error))
    definitions = caps.get("components", {}).get(component, {}).get("properties")
    if not isinstance(definitions, dict):
        _reject("MISSING_PROPERTY_CATALOG", "宿主未提供组件属性目录。")
    rules = get_component_rules(component)
    label = rules.property_metadata(prop).get("label")
    display_name = f"{label}（{prop}）" if label else prop
    grant = definitions.get(prop)
    if not isinstance(grant, dict):
        _reject("UNSUPPORTED_PROPERTY", f"宿主未注册规范语义属性 {display_name}。")
    if grant.get("supported") is False:
        _reject("UNSUPPORTED_PROPERTY", f"宿主不支持属性 {display_name}。")
    from .context_contract import execution_definition
    definition = execution_definition(component, prop, grant, caps.get("propertyRules", {}))
    validate_scope(definition, context, f"{component}.{prop}")
    return definition


def _version(context: Mapping[str, Any], action: str) -> None:
    caps = context.get("capabilities", {})
    if "propertyEditing" in caps:
        versions = context.get("supportedActionVersions", {}).get(action, [])
        expected = "form_change_actions.v1" if action == "form.apply_property_change" else PROPERTY_ACTION_VERSION
        if action not in caps.get("actions", []) or not isinstance(versions, list) or expected not in versions:
            _reject("ACTION_VERSION_UNSUPPORTED", f"本轮宿主未开放 {action}。")
    if action == "form.apply_property_change" and change_enabled(context):
        return
    versions = context.get("supportedActionVersions", {}).get(action)
    if versions is None:
        declarations = context.get("capabilities", {}).get("actions", {})
        versions = declarations.get(action) if isinstance(declarations, dict) else None
    if isinstance(versions, dict):
        versions = versions.get("versions", versions.get("schemaVersions"))
    if isinstance(versions, str):
        versions = [versions]
    if not isinstance(versions, list) or PROPERTY_ACTION_VERSION not in versions:
        _reject("ACTION_VERSION_UNSUPPORTED", f"宿主未声明 {action} 的 {PROPERTY_ACTION_VERSION}。")


def _node_policy(node: Mapping[str, Any], context: Mapping[str, Any]) -> dict[str, Any]:
    policies = context.get("nodePolicies", context.get("capabilities", {}).get("nodePolicies", {}))
    policy = policies.get(node["id"]) if isinstance(policies, dict) else None
    if not isinstance(policy, dict):
        _reject("MISSING_NODE_POLICY", "缺少节点访问策略。")
    return policy


def _read_policy(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> None:
    policy = _node_policy(node, context)
    if policy.get("canRead") is False or policy.get("readable") is False:
        _reject("QUERY_UNSUPPORTED", "节点读取策略不允许访问此属性。")
    if "allowedProperties" in policy and prop not in policy["allowedProperties"] and _STORAGE.get(prop, prop) not in policy["allowedProperties"]:
        _reject("QUERY_UNSUPPORTED", "属性不在节点读取授权范围内。")


def _policy(node: dict[str, Any], prop: str, definition: dict[str, Any], context: Mapping[str, Any]) -> None:
    policy = _node_policy(node, context)
    modern = "canModify" in policy
    system = policy.get("system", policy.get("isSystem", policy.get("isSystemField", False if modern else None)))
    writable = policy.get("canModify", policy.get("writable"))
    if type(system) is not bool or type(writable) is not bool:
        _reject("MISSING_NODE_POLICY", "节点策略必须明确写入授权。")
    if "allowedProperties" in policy and prop not in policy["allowedProperties"] and _STORAGE.get(prop, prop) not in policy["allowedProperties"]:
        _reject("PROPERTY_READ_ONLY", "属性不在节点授权列表中。")
    if modern and not isinstance(policy.get("allowedProperties"), list):
        _reject("MISSING_NODE_POLICY", "节点写入策略缺少 allowedProperties。")
    if system or not writable or node.get("isSystem") or node.get("componentCategory") in ("system", "layout", "container"):
        _reject("NODE_READ_ONLY", "系统字段、容器或只读节点禁止修改。")
    if definition.get("writable") is False or prop in policy.get("lockedProperties", []) or prop in policy.get("readOnlyProperties", []):
        _reject("PROPERTY_READ_ONLY", "属性已被宿主锁定。")
    rule = get_component_rules(node["componentName"]).properties.get(prop) if node["componentName"] in COMPONENTS else None
    locked = definition.get("savedLock", definition.get("lockedWhenSaved", False)) or rule is not None and rule.saved_lock
    # Component policy corrections do not rewrite verified host-contract fingerprints.
    if rule is not None and rule.editable_after_save:
        locked = False
    if locked:
        state = binding_state(node, context)
        if state == "persisted":
            _reject("SAVED_PROPERTY_LOCKED", "已保存字段的此属性不可修改。")
        if state == "unknown":
            _reject("FIELD_BINDING_UNKNOWN", "字段 sourceFieldId 无效，不能修改存储相关属性。")


def _snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any]:
    return get_component_rules(node["componentName"]).snapshot(node, prop)


def _stored(node: dict[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any]:
    host = context.get("resolvedProperties", {}).get(node["id"], {}).get(prop)
    if isinstance(host, dict) and "stored" in host:
        state = host["stored"]
        if not isinstance(state, dict) or type(state.get("exists")) is not bool or set(state) - {"exists", "value"} or state["exists"] != ("value" in state) or not _json_safe(state):
            _reject("INVALID_RESOLVED_PROPERTY", "宿主 stored 属性快照无效。")
        return deepcopy(state)
    return _snapshot(node, prop)


def _resolved(node: dict[str, Any], prop: str, definition: dict[str, Any], context: Mapping[str, Any]) -> dict[str, Any]:
    stored = _stored(node, prop, context)
    host = context.get("resolvedProperties", {}).get(node["id"], {}).get(prop)
    if host is not None:
        if not isinstance(host, dict) or host.get("source") not in ("local", "inherited", "default") or "resolvedValue" not in host:
            _reject("INVALID_RESOLVED_PROPERTY", "宿主有效属性快照无效。")
        if host["source"] == "local" and not stored["exists"]:
            _reject("INVALID_RESOLVED_PROPERTY", "宿主来源与局部存储状态不一致。")
        return {"stored": stored, "source": host["source"], "resolvedValue": deepcopy(host["resolvedValue"])}
    specialized = get_component_rules(node["componentName"]).resolve(node, prop, context)
    if specialized is not None:
        if not isinstance(specialized, Mapping) or specialized.get("source") not in ("local", "inherited", "default") or "resolvedValue" not in specialized or not _json_safe(specialized["resolvedValue"]):
            _reject("INVALID_RESOLVED_PROPERTY", "组件有效属性规则返回无效来源。")
        if specialized["source"] == "local" and not stored["exists"]:
            _reject("INVALID_RESOLVED_PROPERTY", "组件有效来源与局部存储状态不一致。")
        return {"stored": stored, "source": specialized["source"], "resolvedValue": deepcopy(specialized["resolvedValue"])}
    form_props = context.get("currentSchema", {}).get("props", {})
    if prop == "descriptionDisplay" and isinstance(form_props, Mapping) and form_props.get("extraType") in ("text", "icon"):
        return {"stored": stored, "source": "inherited", "resolvedValue": form_props["extraType"]}
    if stored["exists"]:
        return {"stored": stored, "source": "local", "resolvedValue": deepcopy(stored["value"])}
    if prop in _ACCESS and get_component_rules(node["componentName"]).property_storage(prop).startswith("access."):
        value = _ACCESS_DEFAULTS[_ACCESS[prop]]
    elif "default" in definition:
        value = definition["default"]
    elif prop in ("titleAlign", "titlePosition"):
        key = _STORAGE[prop]
        form_props = context.get("currentSchema", {}).get("props", {})
        if key in form_props:
            return {"stored": stored, "source": "inherited", "resolvedValue": deepcopy(form_props[key])}
        value = "left"
    else:
        exists, value = get_component_rules(node["componentName"]).default(prop)
        if not exists:
            _reject("MISSING_RESOLVED_PROPERTY", "缺少实际有效值及其来源，不能推测。")
    return {"stored": stored, "source": "default", "resolvedValue": deepcopy(value)}


def _operation_allowed(definition: dict[str, Any], operation: str) -> None:
    operations = definition.get("operations")
    if not isinstance(operations, list) or operation not in operations:
        _reject("OPERATION_UNSUPPORTED", f"宿主没有注册操作 {operation}。")


def required_property_write_blocker(node: dict[str, Any], context: Mapping[str, Any]) -> dict[str, str] | None:
    """Return a field-local required-property blocker for bulk best-effort updates."""
    try:
        definition = _definition(node, "required", context.get("capabilities", {}), context)
        _operation_allowed(definition, "set")
        _policy(node, "required", definition, context)
        get_component_rules(node["componentName"]).validate_handler("required", definition)
    except CapabilityUnavailable as error:
        if error.code not in _BULK_REQUIRED_SKIP_CODES:
            raise
        return {"code": error.code, "message": str(error)}
    except _Rejected as error:
        if error.code not in _BULK_REQUIRED_SKIP_CODES:
            raise
        return {"code": error.code, "message": error.message}
    return None


def _is_bulk_required_change(work: list[Any], nodes: list[dict[str, Any]], context: Mapping[str, Any]) -> bool:
    targets = set()
    for item in work:
        if not isinstance(item, dict) or item.get("capability") != "form.property.change":
            continue
        slots = item.get("slots")
        if not isinstance(slots, dict) or slots.get("operation") != "set":
            continue
        node = _target(slots, nodes, context)
        if _canonical(slots.get("property"), node.get("componentName")) == "required":
            targets.add(node["id"])
    return len(targets) > 1


def _append_skipped_required(proposal: dict[str, Any], skipped: list[dict[str, str]]) -> None:
    if not skipped:
        return
    for item in skipped:
        label = item.get("fieldLabel") or "未命名字段"
        component = item.get("componentName") or "未知组件"
        message = f'字段“{label}”（{component}）的必填未修改：{item["message"]}'
        proposal["diagnostics"].append({
            "code": item["code"], "message": message, "nodeId": item["nodeId"],
            "componentName": component, "property": "required",
        })
    if proposal.get("status") == "no_change":
        prefix = "未生成可修改动作。"
    elif proposal.get("status") == "ready":
        prefix = "已为符合条件的字段生成提案。"
    else:
        prefix = "其余要求尚未形成可应用动作。"
    proposal["summary"] = (
        f'{proposal.get("summary", "").rstrip("。")}。{prefix}'
        f'{len(skipped)}个字段未修改，详见逐项诊断。'
    )


def _references(value: Any, nodes: list[dict[str, Any]], definition: dict[str, Any]) -> None:
    ids = {n["id"] for n in nodes}
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ("nodeId", "fieldId", "targetNodeId"):
                if not isinstance(child, str) or child not in ids:
                    _reject("INVALID_REFERENCE", "规则/联动引用必须指向真实节点。")
                actual = next(n for n in nodes if n["id"] == child)
                if "referenceComponents" in definition and actual["componentName"] not in definition["referenceComponents"]:
                    _reject("INVALID_REFERENCE", "规则/联动字段引用组件不兼容。")
            if key in ("expression", "javascript", "script", "eval", "formulaContent"):
                _reject("EXPRESSION_FORBIDDEN", "禁止执行表达式或 JavaScript。")
            _references(child, nodes, definition)
    elif isinstance(value, list):
        for child in value:
            _references(child, nodes, definition)


def compile_property_request(items: Any, context: Any, base: Any) -> dict[str, Any]:
    """Compile property_changes/property_query/property_undo IR into a proposal.

    Non-ready mutations and queries have no actions. Successful queries use
    status 'ready', contract form_property_query.v1, and a read-only presentation.
    All data returned is detached from the caller's snapshots.
    """
    proposal = deepcopy(dict(base)) if isinstance(base, Mapping) else {}
    for key in ("result", "presentation", "actions", "mode", "actionVersion", "validation"):
        proposal.pop(key, None)
    proposal.update(contractVersion=CHANGE_CONTRACT, diagnostics=[])
    property_context = ""
    try:
        input_diagnostic = _input_json_diagnostic(items, context)
        if input_diagnostic is not None:
            proposal.update(status="unsupported", summary=input_diagnostic["message"], diagnostics=[input_diagnostic])
            return proposal
        from .context_contract import validate_context_contract
        from .proposal import normalize_host_context
        context = normalize_host_context(context)
        validate_context_contract(context.get("capabilities"))
        context = deepcopy(context)
        context["canvas"] = canonical_canvas(context.get("canvas"))
        require_flow(context, properties=True)
        begins = [i for i in items if isinstance(i, dict) and i.get("capability") == "proposal.begin"]
        if len(begins) != 1 or not isinstance(begins[0].get("slots"), dict):
            _reject("INVALID_IR", "必须有一个 proposal.begin。")
        begin = begins[0]["slots"]
        kind = begin.get("result_kind")
        if kind not in PROPERTY_RESULT_KINDS:
            _reject("UNSUPPORTED_RESULT_KIND", "不支持该属性结果类型。")
        if kind == "property_changes":
            if not change_enabled(context):
                _reject("CHANGE_CONTRACT_UNSUPPORTED", "宿主未声明统一变更协议、展示组件及动作版本。")
            if any(isinstance(item, dict) and item.get("capability") in {"form.property.rule", "form.property.linkage"} for item in items):
                _reject("PROPERTY_PROTOCOL_UNSUPPORTED", "规则和联动尚无已约定的统一变更协议，暂不支持。")
        elif kind == "property_undo":
            proposal["contractVersion"] = "form_property_proposal.v1"
        work = [i for i in items if i is not begins[0]]
        if not work:
            _reject("EMPTY_PROPERTY_REQUEST", "请指定需要查询或修改的属性。", True)
        proposal["summary"] = begin.get("summary", proposal.get("summary", "属性提案"))
        proposal.setdefault("proposalId", _id("proposal-property-", [context.get("target"), items]))
        target = context.get("target", {})
        if not isinstance(target, dict) or not target.get("schemaId") or target.get("revision", target.get("baseRevision")) is None:
            _reject("MISSING_REVISION", "缺少表单及读取时 revision。")
        revision = target.get("revision", target.get("baseRevision"))
        if proposal.get("target") and (proposal["target"].get("schemaId") != target["schemaId"] or proposal["target"].get("baseRevision") != revision):
            _reject("REVISION_CONFLICT", "提案目标与当前快照版本不一致。")
        proposal["target"] = {key: deepcopy(target[key]) for key in ("schemaId", "formId", "appId", "layoutId") if key in target}
        proposal["target"]["baseRevision"] = revision
        caps = context.get("capabilities", {})
        editing = caps.get("propertyEditing")
        if isinstance(editing, Mapping):
            if editing.get("enabled") is not True:
                _reject("PROPERTY_EDITING_DISABLED", "本轮宿主未启用属性操作。")
            if kind == "property_query" and editing.get("query") is not True:
                _reject("QUERY_UNSUPPORTED", "本轮宿主未启用属性读取。")
            if kind == "property_undo" and editing.get("transactionUndo") is not True:
                _reject("UNDO_UNAVAILABLE", "本轮宿主未启用属性撤销。")
        if not isinstance(caps, dict) or not isinstance(caps.get("catalogVersion"), str) or not caps["catalogVersion"]:
            _reject("MISSING_CATALOG_VERSION", "缺少属性目录版本。")
        ir_definitions = {d["capability"]: d["slots_schema"] for d in property_capabilities()}
        for item in work:
            if not isinstance(item, dict) or item.get("capability") not in ir_definitions or not isinstance(item.get("slots"), dict):
                _reject("INVALID_IR", "请求包含未知能力或无效 slots。")
            ir_schema = ir_definitions[item["capability"]]
            slots = item["slots"]
            if set(slots) - set(ir_schema["properties"]):
                _reject("INVALID_IR", "请求包含未定义的 IR 参数。")
            if set(ir_schema["required"]) - set(slots):
                _reject("MISSING_IR_SLOT", "请求缺少必需参数。", True)
            for slot, value in slots.items():
                if ir_schema["properties"][slot]:
                    _schema(value, ir_schema["properties"][slot])
        proposal["catalogVersion"] = caps["catalogVersion"]
        if kind == "property_undo":
            if len(work) != 1 or work[0].get("capability") != "form.property.undo":
                _reject("INVALID_UNDO", "撤销必须独立提交。")
            slots = work[0].get("slots", {})
            history = context.get("history", {})
            current = history.get("current", history)
            if not isinstance(current, dict) or current.get("canUndo") is not True or not slots.get("transaction_id") or slots["transaction_id"] != current.get("transactionId") or current.get("revision") != revision:
                _reject("UNDO_UNAVAILABLE", "当前宿主历史不允许撤销此事务。")
            _version(context, "form.undo_property_transaction")
            action = {"actionId": _id("action-", [proposal["proposalId"], "undo", slots]), "action": "form.undo_property_transaction", "payload": {"transactionId": slots["transaction_id"], "revision": revision}}
            set_action_draft(proposal, [action], mode="append", action_version=PROPERTY_ACTION_VERSION,
                             kind="component_property_undo", title="撤销属性修改")
            proposal["presentation"].update(transactionId=slots["transaction_id"], canUndo=True)
            proposal["status"] = "ready"
            return proposal
        schema = context.get("currentSchema")
        if not isinstance(schema, dict):
            _reject("MISSING_SNAPSHOT", "缺少当前表单快照。")
        nodes = _nodes(schema)
        if context.get("executionResult", {}).get("status") == "conflict":
            _reject("REVISION_CONFLICT", "请刷新发生冲突的宿主快照。")
        if kind == "property_query":
            rows = []
            for item in work:
                if item.get("capability") != "form.property.query" or not isinstance(item.get("slots"), dict):
                    _reject("INVALID_QUERY", "查询不能混入修改。")
                slots = item["slots"]
                node = _target(slots, nodes, context)
                prop = _canonical(slots.get("property"), node.get("componentName"))
                definition = _definition(node, prop, caps, context)
                _read_policy(node, prop, context)
                if definition.get("readable") is False or definition.get("readable") is not True and "query" not in definition.get("operations", []):
                    _reject("QUERY_UNSUPPORTED", "宿主不允许读取此属性。")
                rows.append({"nodeId": node["id"], "componentName": node["componentName"], "property": prop, **_resolved(node, prop, definition, context), "revision": revision})
            proposal.update(contractVersion="form_property_query.v1", status="ready", presentation={"kind": "component_property_query", "readOnly": True, "items": rows})
            return proposal
        candidate = deepcopy(nodes)
        rows, actions, touched, conditions, validations = [], [], set(), [], []
        selected_values = {}
        bulk_required = _is_bulk_required_change(work, nodes, context)
        skipped_required = []
        for item in work:
            if not isinstance(item, dict) or not isinstance(item.get("slots"), dict):
                _reject("INVALID_IR", "属性项目缺少 slots。")
            slots = item["slots"]
            if "selected" in slots and type(slots["selected"]) is not bool:
                _reject("INVALID_SELECTION", "selected 必须为 boolean。")
            node = _target(slots, nodes, context)
            next_node = next(n for n in candidate if n["id"] == node["id"])
            capability = item.get("capability")
            if capability == "form.property.change":
                prop = _canonical(slots.get("property"), node.get("componentName"))
                component = node.get("componentName")
                label = get_component_rules(component).property_metadata(prop).get("label", prop) if component in COMPONENTS else prop
                property_context = f"{component} 的{label}（{prop}）"
                if bulk_required and prop == "required" and slots.get("operation") == "set":
                    blocker = required_property_write_blocker(node, context)
                    if blocker is not None:
                        skipped_required.append({
                            **blocker, "nodeId": node["id"], "componentName": component or "",
                            "fieldLabel": node.get("props", {}).get("label") or "",
                        })
                        property_context = ""
                        continue
                definition = _definition(node, prop, caps, context)
                op = slots.get("operation")
                if isinstance(editing, Mapping) and op not in editing.get("operations", []):
                    _reject("OPERATION_UNSUPPORTED", "本轮属性操作范围不包含此操作。")
                _operation_allowed(definition, op)
                _policy(node, prop, definition, context)
                get_component_rules(node["componentName"]).validate_handler(prop, definition)
                _version(context, "form.apply_property_change")
                action_name = "form.apply_property_change"
                before = _stored(node, prop, context)
                payload = {"nodeId": node["id"], "componentName": node["componentName"], "property": prop, "operation": op}
                if op == "copy":
                    if "value" in slots or not isinstance(slots.get("source_node_id"), str):
                        _reject("INVALID_COPY", "复制必须指定真实来源，不携带 value。", True)
                    source_node = _target({"node_id": slots["source_node_id"]}, nodes, context)
                    source_prop = _canonical(slots.get("source_property", prop), source_node.get("componentName"))
                    source_def = _definition(source_node, source_prop, caps, context)
                    _read_policy(source_node, source_prop, context)
                    if source_def.get("readable") is False:
                        _reject("COPY_SOURCE_UNREADABLE", "复制来源不可读。")
                    resolved = _resolved(source_node, source_prop, source_def, context)
                    if source_prop != prop and definition.get("copyGroup") != source_def.get("copyGroup") or source_prop != prop and not definition.get("copyGroup"):
                        _reject("COPY_INCOMPATIBLE", "复制属性语义不兼容。")
                    copied = deepcopy(resolved["resolvedValue"])
                    copied = get_component_rules(node["componentName"]).normalize_copy(prop, copied)
                    after = {"exists": True, "value": copied}
                    payload.update(sourceNodeId=source_node["id"], sourceProperty=source_prop, value=deepcopy(after["value"]), sourceSnapshot=deepcopy(resolved))
                else:
                    after = get_component_rules(node["componentName"]).after(node, prop, op, slots, definition)
                    if op == "set":
                        payload["value"] = deepcopy(after["value"])
                if after["exists"] and op not in get_component_rules(node["componentName"]).properties[prop].unvalidated_operations:
                    validations.append((node["id"], prop, deepcopy(after["value"]), definition))
                effects = get_component_rules(node["componentName"]).simulate(next_node, prop, after)
                get_component_rules(node["componentName"]).simulate_transaction(
                    next_node, prop, after, definition, nodes, candidate, context)
                if prop == "textLengthLimit":
                    after = _snapshot(next_node, prop)
                conditions.append((node["id"], prop, definition, len(rows)))
            else:
                _reject("UNSUPPORTED_CAPABILITY", "属性提案包含不受支持的 IR 能力。")
            identity = (node["id"], prop)
            if identity in touched:
                _reject("PROPERTY_CONFLICT", "同一节点同一语义属性不能重复或互斥设置。")
            touched.add(identity)
            seed = [proposal["proposalId"], payload]
            action_id = _id("action-", seed)
            rows.append({"nodeId": node["id"], "componentName": node["componentName"], "property": prop,
                         "selectedByDefault": slots.get("selected", True), "before": before, "after": after,
                         "dependsOn": [], "effects": effects})
            actions.append({
                "actionId": action_id, "action": action_name, "payload": payload,
                "preconditions": {"before": deepcopy(before)},
                "dependsOn": rows[-1]["dependsOn"],
                "display": {
                    "selectedByDefault": slots.get("selected", True), "effects": effects,
                    "property": get_component_rules(node["componentName"]).display_metadata(prop),
                },
            })
            selected_values[identity] = (after, slots.get("selected", True), action_id)
            property_context = ""
        for node_id, prop, value, definition in validations:
            node = next(n for n in candidate if n["id"] == node_id)
            rules = get_component_rules(node["componentName"])
            label = rules.property_metadata(prop).get("label", prop)
            property_context = f"{node['componentName']} 的{label}（{prop}）"
            rules.validate(node, prop, value, definition)
            rules.validate_compound(node, prop, value, definition, nodes, candidate)
            if rules.uses_canvas_references(prop):
                _references(value, candidate, definition)
            property_context = ""
        for node_id, prop, definition, index in conditions:
            node = next(n for n in candidate if n["id"] == node_id)
            prerequisite = get_component_rules(node["componentName"]).properties[prop].prerequisite
            requirements = dict(definition.get("conditions", {}))
            if prerequisite and not (prop == "requiredMessage" and not node.get("props", {}).get("requiredMessage")):
                requirements.setdefault(prerequisite, True)
            for required_prop, expected in requirements.items():
                normalized = _canonical(required_prop, node.get("componentName"))
                actual = _snapshot(node, normalized)
                if not actual["exists"] or actual.get("value") != expected:
                    _reject("PROPERTY_CONDITION_UNMET", f"{prop} 需要 {normalized}={expected}。", True)
                dependency = selected_values.get((node_id, normalized))
                if dependency:
                    rows[index]["dependsOn"].append(dependency[2])
                    if rows[index]["selectedByDefault"] and not dependency[1]:
                        _reject("SELECTION_DEPENDENCY", "所选属性依赖未勾选的启用项。", True)
            get_component_rules(node["componentName"]).validate_candidate(node, prop)
        for row in rows:
            node = next(n for n in candidate if n["id"] == row["nodeId"])
            dependent = get_component_rules(node["componentName"]).dependencies(row["property"]) if node["componentName"] in COMPONENTS else ()
            for prerequisite in dependent:
                dependency = selected_values.get((row["nodeId"], prerequisite))
                if dependency:
                    if dependency[2] not in row["dependsOn"]:
                        row["dependsOn"].append(dependency[2])
                    if row["selectedByDefault"] and not dependency[1]:
                        _reject("SELECTION_DEPENDENCY", "所选属性依赖未勾选的格式或选项修改。", True)
        # Helper interactions must not silently invalidate another displayed intent.
        for row in rows:
            if ":" in row["property"]:
                continue
            node = next(n for n in candidate if n["id"] == row["nodeId"])
            actual = _snapshot(node, row["property"])
            valid = get_component_rules(node["componentName"]).matches(row["property"], actual, row["after"])
            if not valid:
                _reject("SEMANTIC_CONFLICT", "权限或复合处理器的派生影响与另一项请求冲突。")
        # A missing local override differs from an explicitly stored default.
        if candidate == nodes and all(get_component_rules(row["componentName"]).matches(
                row["property"], row["before"], row["after"]) for row in rows):
            proposal["status"] = "no_change"
            _append_skipped_required(proposal, skipped_required)
            return proposal
        set_action_draft(proposal, actions, mode="append", action_version=CHANGE_VERSION,
                         kind=CHANGE_KIND, title=begin.get("title", "组件属性修改建议"))
        proposal["status"] = "ready"
        _append_skipped_required(proposal, skipped_required)
        return proposal
    except CapabilityUnavailable as error:
        proposal.update(status="unsupported", summary=str(error), diagnostics=[{"code": error.code, "message": str(error)}])
        proposal.pop("presentation", None)
        return proposal
    except _Rejected as error:
        message = f"{property_context}校验失败：{error.message}" if property_context and error.code == "INVALID_VALUE" else error.message
        proposal.update(status="needs_clarification" if error.clarify else "unsupported", summary=message, diagnostics=[{"code": error.code, "message": message}])
        if error.clarify:
            proposal.update(question=message, choices=[],
                            clarificationKind="target" if error.code == "TARGET_REQUIRED" else "property")
        proposal.pop("result", None)
        proposal.pop("presentation", None)
        return proposal
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError, RecursionError, re.error):
        message = "宿主目录、策略或属性数据格式无效；请刷新上下文。"
        proposal.update(status="unsupported", summary=message, diagnostics=[{"code": "INVALID_METADATA", "message": message}])
        proposal.pop("result", None)
        proposal.pop("presentation", None)
        return proposal
