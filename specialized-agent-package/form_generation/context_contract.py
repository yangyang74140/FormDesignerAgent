"""Resolve explicit host grants against packaged execution contracts."""
from copy import deepcopy
from typing import Any, Mapping

from .components.definitions._shared.execution_contracts import COMPONENT_DEFINITIONS, DEFINITIONS, RULESET_REF
from .modes import CapabilityUnavailable
from .capability_profile import CONTEXT_VERSION, ResolvedCapabilities
_GRANT_KEYS = frozenset({"operations", "devices", "layouts", "supported", "writable", "readable"})


def execution_definition(component: str, prop: str, grant: Mapping[str, Any], property_rules: Mapping[str, Any]) -> dict[str, Any]:
    if property_rules.get("definitionRef") != RULESET_REF:
        raise CapabilityUnavailable("PROPERTY_DEFINITION_MISMATCH", "宿主属性规则指纹未登记或不一致，请同步 Agent 与设计器规则。")
    ref = COMPONENT_DEFINITIONS.get(component, {}).get(prop)
    if ref not in DEFINITIONS:
        raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"{component}.{prop} 尚无已登记的执行规则。")
    if set(grant) - _GRANT_KEYS:
        raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", f"{component}.{prop} 必须使用轻量属性授权，不能传完整规则或未知字段。")
    definition = deepcopy(DEFINITIONS[ref])
    operations = grant.get("operations")
    handlers = property_rules.get("handlers")
    if (not isinstance(operations, list) or not operations or any(not isinstance(op, str) for op in operations)
            or len(set(operations)) != len(operations) or set(operations) - set(definition["operations"])):
        raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", f"{component}.{prop} 的操作超出已登记规则。")
    if not isinstance(handlers, list) or definition["handlerId"] not in handlers:
        raise CapabilityUnavailable("MISSING_COMPOUND_HANDLER", f"{component}.{prop} 缺少真实宿主处理器授权。")
    for key in ("supported", "writable", "readable"):
        if key in grant and type(grant[key]) is not bool:
            raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", "属性授权开关必须是布尔值。")
    definition.update(deepcopy(dict(grant)))
    for key in ("devices", "layouts"):
        scopes = [source[key] for source in (property_rules, grant) if key in source]
        if scopes:
            if any(not isinstance(values, list) or any(not isinstance(value, str) for value in values) for values in scopes):
                raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", "属性设备和布局授权必须是字符串列表。")
            definition[key] = sorted(set(scopes[0]).intersection(*scopes[1:]))
    if "defaultValue" in definition:
        definition["default"] = deepcopy(definition["defaultValue"])
    definition["savedLock"] = definition.get("lockAfterSave", False)
    if definition.get("inheritKey"):
        definition["reset"] = {"source": "inherited"}
    return definition


def validate_context_contract(caps: Any) -> None:
    if isinstance(caps, ResolvedCapabilities) and caps.diagnostic:
        raise CapabilityUnavailable(*caps.diagnostic)
    if not caps:
        return
    if not isinstance(caps, ResolvedCapabilities):
        raise CapabilityUnavailable("CONTEXT_CONTRACT_UNSUPPORTED", f"宿主必须声明 {CONTEXT_VERSION} 能力引用契约，不接受旧完整规则目录。")
    if any(key in caps for key in ("propertyCatalog", "componentCatalog", "componentCapabilities")):
        raise CapabilityUnavailable("CONTEXT_CONTRACT_UNSUPPORTED", "宿主只能提供唯一 capabilities.components 轻量目录。")
    components = caps.get("components", {})
    if not isinstance(components, Mapping):
        raise CapabilityUnavailable("INVALID_COMPONENT_CATALOG", "组件授权必须为对象。")
    for metadata in components.values():
        if not isinstance(metadata, Mapping):
            raise CapabilityUnavailable("INVALID_COMPONENT_CATALOG", "组件授权条目必须为对象。")
        properties = metadata.get("properties", {})
        if not isinstance(properties, Mapping) or any(not isinstance(grant, Mapping) or set(grant) - _GRANT_KEYS for grant in properties.values()):
            raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", "属性必须使用轻量授权条目，不接受完整规则。")
    if any(metadata.get("properties") for metadata in components.values()):
        rules = caps.get("propertyRules")
        if not isinstance(rules, Mapping) or rules.get("definitionRef") != RULESET_REF:
            raise CapabilityUnavailable("PROPERTY_DEFINITION_MISMATCH", "宿主属性规则指纹未登记或不一致，请同步 Agent 与设计器规则。")
        if set(rules) - {"definitionRef", "handlers", "devices", "layouts"}:
            raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", "属性规则集合含未知授权字段。")
        for key in ("handlers", "devices", "layouts"):
            if not isinstance(rules.get(key), list) or any(not isinstance(value, str) or not value for value in rules[key]):
                raise CapabilityUnavailable("INVALID_PROPERTY_GRANT", "属性规则集合必须声明真实处理器、设备和布局列表。")
