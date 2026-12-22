"""Read host catalogs and node identities without inferring missing capabilities."""

from __future__ import annotations

from typing import Any, Mapping

from .components import PROPERTY_COMPONENTS, get_component_rules
from .modes import CapabilityUnavailable, validate_scope


def component_names(value: Any) -> set[str]:
    return {name for name, metadata in component_catalog(value).items() if metadata.get("supported") is not False}


def require_component(component: str, capabilities: Any, *, context: Mapping[str, Any] | None = None, creation: bool = False) -> dict[str, Any]:
    catalog = component_catalog(capabilities)
    if not catalog:
        raise CapabilityUnavailable("MISSING_COMPONENT_CATALOG", "宿主未提供非空组件目录，暂时无法确认可用组件。")
    if component not in catalog:
        raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"组件不在宿主能力目录中: {component}。")
    if catalog[component].get("supported") is False:
        raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"宿主明确不支持组件: {component}。")
    metadata = catalog[component]
    if context is not None:
        validate_scope(metadata, context, component)
    if creation:
        create = metadata.get("create")
        if not isinstance(create, Mapping) or create.get("supported") is False:
            raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"宿主未开放组件新增: {component}。")
        if context is not None:
            validate_scope(create, context, f"{component}.create")
    return metadata


def reject_properties(component: str, names: Any, reason: str) -> None:
    names = sorted(str(name) for name in names)
    prefix = "暂时还不支持禁用" if "disabled" in names else "暂时还不支持所请求的属性"
    raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"{prefix}：{component} {reason}: {', '.join(names)}。")


def component_catalog(value: Any) -> dict[str, dict[str, Any]]:
    catalog = value.get("components", {}) if isinstance(value, Mapping) else {}
    if not isinstance(catalog, Mapping):
        return {}
    return {name: dict(metadata) for name, metadata in catalog.items()
            if isinstance(name, str) and isinstance(metadata, Mapping)}


def writable_props(component: str, capabilities: Any, *, creation: bool = False, context: Mapping[str, Any] | None = None) -> set[str]:
    metadata = require_component(component, capabilities, context=context, creation=creation)
    if creation and isinstance(metadata.get("create"), Mapping):
        metadata = metadata["create"]
    raw = metadata.get("writableProps")
    if not isinstance(raw, list) or not raw or any(not isinstance(item, str) or not item for item in raw):
        raise CapabilityUnavailable(
            "MISSING_WRITABLE_PROPS",
            f"{component} 缺少有效的宿主可写属性目录，暂时无法生成属性配置。",
        )
    if creation:
        from .creation import creation_schemas
        local = set(creation_schemas(component))
    else:
        local = get_component_rules(component).raw_property_names() if component in PROPERTY_COMPONENTS else None
    return set(raw) if local is None else set(raw) & local


def validate_writable_props(component: str, props: Mapping[str, Any], capabilities: Any, *, creation: bool = False, context: Mapping[str, Any] | None = None) -> None:
    try:
        writable = writable_props(component, capabilities, creation=creation, context=context)
    except CapabilityUnavailable as error:
        if "disabled" in props:
            raise CapabilityUnavailable(error.code, "暂时还不支持禁用：" + str(error)) from error
        raise
    unsupported = set(props) - writable
    if unsupported:
        reject_properties(component, unsupported, "存在宿主不可写属性")
    if context is not None:
        metadata = require_component(component, capabilities, context=context, creation=creation)
        sources = [metadata["create"]] if creation and isinstance(metadata.get("create"), Mapping) else [metadata]
        for source in sources:
            definitions = source.get("properties", {})
            if isinstance(definitions, Mapping):
                for prop in props:
                    definition = definitions.get(prop)
                    if isinstance(definition, Mapping):
                        if definition.get("supported") is False:
                            reject_properties(component, {prop}, "宿主明确关闭属性")
                        validate_scope(definition, context, f"{component}.{prop}")


def node_index(schema: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}

    def visit(value: Any) -> None:
        if isinstance(value, Mapping):
            node_id = _text(value.get("id"))
            if node_id and ("componentName" in value or "props" in value):
                result[node_id] = dict(value)
            for key in ("fields", "children"):
                visit(value.get(key))
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(schema)
    return result


def target_node_id(payload: Mapping[str, Any], context: Mapping[str, Any]) -> str:
    direct = _text(payload.get("fieldId") or payload.get("nodeId") or payload.get("containerId"))
    if direct:
        return direct
    if payload.get("useSelection") is True:
        selection = context.get("selection") if isinstance(context.get("selection"), Mapping) else {}
        return _text(selection.get("nodeId"))
    return ""


def require_action_version(context: Mapping[str, Any], action: str, version: str) -> None:
    actions = context.get("capabilities", {}).get("actions")
    versions = context.get("supportedActionVersions", {})
    versions = versions.get(action) if isinstance(versions, Mapping) else None
    if (not isinstance(actions, list) or action not in actions
            or not isinstance(versions, list) or version not in versions):
        raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", f"宿主未授权 {action} 的 {version}。")


def _text(value: Any, fallback: str = "") -> str:
    text = str(value or "").strip()
    return text or fallback


