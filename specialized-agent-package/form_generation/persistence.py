"""Authoritative field-state checks shared by every writable entry point."""
from typing import Any, Mapping

from .modes import CapabilityUnavailable


def binding_state(node: Mapping[str, Any], context: Mapping[str, Any]) -> str:
    caps = context.get("capabilities")
    caps = caps if isinstance(caps, Mapping) else {}
    policies = context.get("nodePolicies", caps.get("nodePolicies", {}))
    policy = policies.get(node.get("id"), {}) if isinstance(policies, Mapping) else {}
    sources = [node, node.get("props", {}), node.get("meta", {}), policy]
    flags, invalid = [], False
    declared = policy.get("bindingState") if isinstance(policy, Mapping) else None
    if declared == "persisted":
        return "persisted"
    for source in sources:
        if not isinstance(source, Mapping):
            continue
        value = source.get("sourceFieldId")
        if (isinstance(value, str) and value.strip()) or (type(value) is int and value != 0):
            return "persisted"
        if value is not None and value != "":
            invalid = True
        for key in ("isSaved", "saved", "persisted", "disabledName"):
            if key in source:
                if source[key] is True:
                    return "persisted"
                if type(source[key]) is not bool:
                    invalid = True
                elif key != "disabledName":
                    flags.append(source[key])
    if invalid or declared not in (None, "unbound", "temporary", "unknown") or declared == "unknown":
        return "unknown"
    if declared in ("unbound", "temporary"):
        return declared
    return "temporary" if flags else "unknown"


def require_replaceable(node: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    state = binding_state(node, context)
    if state == "persisted":
        raise CapabilityUnavailable(
            "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN",
            "目标字段已入库，禁止变更组件类型或删除重建替换。可选择："
            "①在设计器中按平台规则手动调整；②新增独立临时组件；③取消本次修改。",
        )
    if state == "unknown":
        raise CapabilityUnavailable("FIELD_BINDING_UNKNOWN", "宿主未明确证明字段未入库，请刷新字段绑定状态后重试。")


def validate_storage_write(node: Mapping[str, Any], changes: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    from .components import PROPERTY_COMPONENTS, get_component_rules

    forbidden = {"id", "name", "identifiers", "componentName", "sourceFieldId", "disabledName",
                 "isSaved", "saved", "persisted", "__proto__", "prototype", "constructor"}
    if any(key in forbidden or "." in key or "[" in key for key in changes):
        raise CapabilityUnavailable("FORBIDDEN_PROPERTY", "禁止通过属性修改节点身份、数据库字段名称、组件类型或入库标记。")
    component = node.get("componentName")
    protected = {"options"}
    if component in PROPERTY_COMPONENTS:
        rules = get_component_rules(component)
        for prop, rule in rules.properties.items():
            if rule.saved_lock:
                protected.update((prop, rules.property_storage(prop).split(".")[0]))
    if protected.intersection(changes) and binding_state(node, context) not in ("unbound", "temporary"):
        raise CapabilityUnavailable("SAVED_PROPERTY_LOCKED", "已入库或入库状态不明确的字段不允许修改存储相关属性。")
