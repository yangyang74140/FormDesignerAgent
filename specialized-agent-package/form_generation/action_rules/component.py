"""Validation shared by component lifecycle actions."""

from typing import Any, Mapping
from copy import deepcopy
import re

from ..components import CREATION_COMPONENTS, LIFECYCLE_COMPONENTS, OPTION_COMPONENTS, PROPERTY_COMPONENTS, get_component_rules
from ..creation import validate_creation
from ..creation import RESTRICTED_COMPONENTS, creation_schemas, requires_name, validate_creation_properties
from ..completion import normalize_field_options
from ..host import CapabilityUnavailable, reject_properties, require_component, target_node_id, validate_writable_props
from ..persistence import validate_storage_write


CLIENT_REF_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
_IDENTITY_KEYS = {"nodeId", "fieldId", "containerId", "useSelection"}
_PAYLOAD_KEYS = {
    "form.add_component": {"clientRef", "componentName", "props", "target"},
    "form.update_component": _IDENTITY_KEYS | {"changes"},
    "form.update_component_options": _IDENTITY_KEYS | {"options"},
    "form.move_component": _IDENTITY_KEYS | {"target"},
    "form.remove_component": _IDENTITY_KEYS,
    "form.convert_component": _IDENTITY_KEYS | {"componentName", "targetComponentName", "props"},
}


def validate_component_payload(action: str, payload: Mapping[str, Any]) -> None:
    allowed = _PAYLOAD_KEYS.get(action)
    if allowed is not None and set(payload) - allowed:
        reject_properties(action, set(payload) - allowed, "包含未支持的动作参数")
    identities = [payload[key] for key in ("nodeId", "fieldId", "containerId") if key in payload]
    if any(not isinstance(value, str) or not value.strip() for value in identities) or len(set(identities)) > 1:
        raise CapabilityUnavailable("INVALID_TARGET", "组件动作必须固定到唯一的真实节点身份。")


def validate_position(value: Any, nodes: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    if not isinstance(value, Mapping):
        raise ValueError("组件动作必须包含明确 target")
    kind = _text(value.get("kind"))
    if kind == "relative":
        anchor = _text(value.get("anchorNodeId"))
        if anchor not in nodes or value.get("position") not in {"before", "after"}:
            raise ValueError("relative target 必须引用真实锚点并声明 before/after")
    elif kind == "root":
        index = value.get("index")
        if index is not None and (not isinstance(index, int) or isinstance(index, bool) or index < 0):
            raise ValueError("root target.index 必须是非负整数")
    else:
        raise ValueError(f"首期单层 Flow 不支持 target.kind: {kind}")


def validate_add(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str], *,
                 semantic_creation: bool = False) -> None:
    component = _text(payload.get("componentName"))
    client_ref = _text(payload.get("clientRef"))
    if not client_ref or not CLIENT_REF_PATTERN.fullmatch(client_ref):
        raise ValueError("新增组件必须包含合法 clientRef")
    if component not in CREATION_COMPONENTS:
        raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"尚未登记组件新增规则: {component}。")
    require_component(component, context.get("capabilities"), context=context, creation=True)
    if "props" in payload and not isinstance(payload["props"], Mapping):
        raise ValueError("新增组件 props 必须是对象")
    props = payload.get("props", {})
    if component in OPTION_COMPONENTS:
        from ..components import get_component_rules
        from ..components.definitions._shared.choice import remap_option_default
        validate_writable_props(component, {"options": props.get("options")},
                                context.get("capabilities"), creation=True, context=context)
        options = normalize_field_options(props, context)
        mapping = {old["value"].strip(): new["value"] for old, new in zip(props["options"], options)}
        rules = get_component_rules(component)
        props = {key: remap_option_default(deepcopy(value), mapping)
                 if rules.canonical_property(key) == "defaultValue" else deepcopy(value)
                 for key, value in props.items()}
        props["options"] = options
        payload["props"] = props
    if semantic_creation:
        allowed_basic = creation_schemas(component)
        basic = {key: value for key, value in props.items() if key in allowed_basic}
        validate_writable_props(component, basic, context.get("capabilities"), creation=True, context=context)
        values = {key: value for key, value in props.items() if key not in allowed_basic}
        semantic = validate_creation_properties(component, basic, values, context,
                                                field={"component_name": component, **basic})
        payload["props"] = {**basic, **semantic}
        if component in OPTION_COMPONENTS:
            validate_writable_props(component, {"options": basic.get("options")},
                                    context.get("capabilities"), creation=True, context=context)
            normalize_field_options(props, context)
        validate_creation(component, basic, context)
    else:
        validate_writable_props(component, props, context.get("capabilities"), creation=True, context=context)
        if component in OPTION_COMPONENTS:
            validate_writable_props(component, {"options": props.get("options")},
                                    context.get("capabilities"), creation=True, context=context)
            normalize_field_options(props, context)
        validate_creation(component, props, context)
    if semantic_creation or component not in RESTRICTED_COMPONENTS:
        required = ("label", "name") if requires_name(component) else ("label",)
        validate_writable_props(component, {key: props.get(key) for key in required},
                                context.get("capabilities"), creation=True, context=context)
        if any(not isinstance(props.get(key), str) or not props[key].strip() for key in required):
            raise ValueError("新增组件必须包含非空字段标题和数据库字段名称")
        if "required" in props and type(props["required"]) is not bool:
            raise ValueError("required 必须为 boolean")
        if "placeholder" in props and not isinstance(props["placeholder"], str):
            raise ValueError("placeholder 必须为文本")
    validate_position(payload.get("target"), nodes, context)


def validate_update(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str]) -> None:
    node_id = target_node_id(payload, context)
    changes = payload.get("changes") if isinstance(payload.get("changes"), Mapping) else {}
    if not changes:
        raise ValueError("form.update_component 必须包含 changes")
    if "name" in changes or "identifiers" in changes:
        raise ValueError("现有字段 props.name 不可修改")
    validate_storage_write(nodes.get(node_id, {}), changes, context)
    component = _text(nodes.get(node_id, {}).get("componentName"))
    if component in PROPERTY_COMPONENTS and component not in LIFECYCLE_COMPONENTS:
        raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"{component} 当前仅登记语义属性规则，请使用 form.property.change；不支持原始 props 修改。")
    validate_writable_props(component, changes, context.get("capabilities"), context=context)
    if "options" in changes:
        if component not in OPTION_COMPONENTS:
            raise ValueError(f"{component} 不支持 options")
        changes["options"] = normalize_field_options(changes, context)


def validate_options(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str]) -> None:
    node_id = target_node_id(payload, context)
    validate_storage_write(nodes.get(node_id, {}), {"options": payload.get("options")}, context)
    component = _text(nodes.get(node_id, {}).get("componentName"))
    if component not in OPTION_COMPONENTS:
        if component in PROPERTY_COMPONENTS and component not in LIFECYCLE_COMPONENTS:
            raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"{component} 不支持平面选项动作，请使用已登记的语义属性路径。")
        raise ValueError(f"{component or node_id} 不支持 options")
    validate_writable_props(component, {"options": payload.get("options")}, context.get("capabilities"), context=context)
    payload["options"] = normalize_field_options(payload, context)


def validate_move(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str]) -> None:
    from ..modes import require_flow
    require_flow(context, properties=True)
    fields = context.get("currentSchema", {}).get("fields", [])
    node_id = target_node_id(payload, context)
    node = nodes.get(node_id, {})
    if (not isinstance(fields, list) or not any(field.get("id") == node_id for field in fields)
            or any("children" in field or "fields" in field for field in fields)
            or node.get("componentCategory", "field") != "field" or node.get("isSystem") is True
            or node.get("props", {}).get("isSystem") is True
            or node.get("componentName") in PROPERTY_COMPONENTS
            and get_component_rules(node["componentName"]).creation_category != "field"):
        raise CapabilityUnavailable("FIELD_MOVE_FORBIDDEN", "当前只支持移动 PC Flow 画布中的普通顶层字段，不移动容器、系统或辅助组件。")
    policy = context.get("nodePolicies", {}).get(node_id, {})
    if not isinstance(policy, Mapping) or policy.get("canMove") is not True or policy.get("canModify") is False:
        raise CapabilityUnavailable("FIELD_MOVE_FORBIDDEN", "宿主未授权移动此字段，请刷新画布或检查节点权限。")
    target = payload.get("target")
    if not isinstance(target, Mapping) or target.get("kind") not in {"root", "relative"}:
        raise CapabilityUnavailable("INVALID_MOVE_TARGET", "移动必须提供表单末尾或真实字段之前／之后的位置。")
    allowed = {"kind", "index"} if target["kind"] == "root" else {
        "kind", "anchorNodeId", "anchorName", "anchorLabel", "useSelection", "position"}
    if set(target) - allowed:
        raise CapabilityUnavailable("INVALID_MOVE_TARGET", "移动位置包含未支持的参数，不能改变容器或隐藏其他位置要求。")
    if target["kind"] == "root" and "index" in target and (
            type(target["index"]) is not int or not 0 <= target["index"] < len(fields)):
        raise CapabilityUnavailable("INVALID_MOVE_TARGET", "移动下标按移除源字段后的列表计算，必须在合法范围内；表单最后可省略下标。")
    if target["kind"] == "relative":
        from ..proposal import _field_insertion_index
        destination = _field_insertion_index(target, fields, context)
        anchor = fields[destination - (target.get("position") == "after")]
        payload["target"] = {"kind": "relative", "anchorNodeId": anchor["id"], "position": target["position"]}
    validate_position(payload.get("target"), nodes, context)


def validate_remove(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str]) -> None:
    """Removal has no extra payload beyond the shared identity check."""


def validate_convert(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any], batch_refs: set[str]) -> None:
    from ..conversion import ConversionInformationRequired, validate_conversion
    from ..components.validation import Rejected
    try:
        validate_conversion(payload, context, nodes)
    except ConversionInformationRequired as error:
        error.node_id = target_node_id(payload, context)
        raise
    except Rejected as error:
        exception = ConversionInformationRequired if error.clarify else CapabilityUnavailable
        raise exception(error.code, error.message) from error


def _text(value: Any) -> str:
    return str(value or "").strip()
