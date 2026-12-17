"""Authoritative field-state checks shared by every writable entry point."""
from math import isfinite
from typing import Any, Mapping

from .modes import CapabilityUnavailable


def binding_state(node: Mapping[str, Any], context: Mapping[str, Any]) -> str:
    props = node.get("props", {})
    if not isinstance(props, Mapping):
        return "unknown"
    value = props.get("sourceFieldId")
    if value is None or isinstance(value, str) and not value.strip():
        return "unbound"
    if isinstance(value, str):
        return "persisted"
    if type(value) is int or type(value) is float and isfinite(value):
        return "persisted" if value != 0 else "unbound"
    return "unknown"


def require_replaceable(node: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    state = binding_state(node, context)
    if state == "persisted":
        raise CapabilityUnavailable(
            "PERSISTED_FIELD_REPLACEMENT_FORBIDDEN",
            "目标字段已入库，禁止变更组件类型或删除重建替换。可选择："
            "①在设计器中按平台规则手动调整；②新增独立临时组件；③取消本次修改。",
        )
    if state == "unknown":
        raise CapabilityUnavailable("FIELD_BINDING_UNKNOWN", "字段 sourceFieldId 无效，请刷新真实字段绑定后重试。")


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
    if protected.intersection(changes) and binding_state(node, context) != "unbound":
        raise CapabilityUnavailable("SAVED_PROPERTY_LOCKED", "已入库或入库状态不明确的字段不允许修改存储相关属性。")
