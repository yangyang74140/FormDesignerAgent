"""Compile one indivisible, capability-negotiated component replacement."""
from copy import deepcopy
from typing import Any, Mapping
import re

from .components import FIELD_COMPONENTS, OPTION_COMPONENTS, PROPERTY_COMPONENTS, get_component_rules
from .completion import normalize_field_options
from .host import CapabilityUnavailable, require_component, target_node_id, validate_writable_props, writable_props
from .persistence import binding_state, require_replaceable
from .modes import require_flow

CONVERSION_CONTRACT = "component_replacement.v1"
MIGRATED_PROPERTIES = ("label", "placeholder", "description", "required")
CONVERSION_EFFECT = "确认后删除旧组件并在原位置重建；节点身份改变，原组件专有配置及默认值不自动迁移；应用后尚未保存，可整体撤销。"


class ConversionInformationRequired(CapabilityUnavailable):
    """A business value can be supplied without relaxing capability checks."""


def assert_no_replacement_references(node: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    aliases = {node.get("id"), node.get("props", {}).get("name")} - {None, ""}
    keys = {"nodeId", "fieldId", "fieldRef", "fieldName", "sourceFieldId", "targetFieldId",
            "sourceNodeId", "targetNodeId", "sourceFieldName", "targetFieldName", "fieldIds",
            "nodeIds", "formulaFieldName", "relatedComponentName", "parentComponentId", "parentFieldName"}

    def references(value: Any, key: str = "", formula: bool = False) -> bool:
        if isinstance(value, str):
            return key in keys and value in aliases or formula and any(
                re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", value) for alias in aliases)
        if isinstance(value, list):
            return any(references(child, key, formula) for child in value)
        if isinstance(value, Mapping):
            return any(key == "relatedFields" and child_key in aliases
                       or references(child, child_key, formula or "formula" in child_key.lower())
                       for child_key, child in value.items())
        return False

    schema = context.get("currentSchema", {})
    if references(schema.get("props", {})) or any(
            other.get("id") != node.get("id") and references(other)
            for other in schema.get("fields", [])):
        raise CapabilityUnavailable("REPLACEMENT_REFERENCED", "其他字段、公式或联动仍引用目标组件，尚无安全引用迁移处理器，不能删除重建。")


def validate_replacement_batch(actions: list[dict[str, Any]], context: Mapping[str, Any]) -> None:
    structural = any(action["action"] in ("form.add_component", "form.convert_component") for action in actions)
    if not structural:
        return
    nodes = {node.get("id"): node for node in context.get("currentSchema", {}).get("fields", [])}
    for action in actions:
        if action["action"] == "form.remove_component":
            node = nodes.get(target_node_id(action["payload"], context), {})
            if binding_state(node, context) not in ("unbound", "temporary"):
                raise CapabilityUnavailable("PERSISTED_FIELD_REPLACEMENT_FORBIDDEN",
                                            "不能将已入库或入库状态不明确的字段删除与新增／转换组合为替换；普通删除须单独按删除权限确认。")


def validate_conversion(payload: dict[str, Any], context: Mapping[str, Any], nodes: Mapping[str, Any]) -> None:
    from .properties import compile_property_request

    require_flow(context, properties=True)
    node_id = target_node_id(payload, context)
    node = nodes.get(node_id, {})
    require_replaceable(node, context)
    roots = context.get("currentSchema", {}).get("fields", [])
    if sum(other.get("id") == node_id for other in roots) != 1 or any(other.get("children") or other.get("fields") for other in roots):
        raise CapabilityUnavailable("CONVERSION_LAYOUT_UNSUPPORTED", "组件替换仅支持单层 Flow 的唯一顶层节点。")
    if node.get("componentName") not in PROPERTY_COMPONENTS or node.get("componentCategory") in ("system", "container", "layout") or node.get("props", {}).get("isSystem") is True:
        raise CapabilityUnavailable("NODE_READ_ONLY", "系统、容器或未登记组件不允许替换。")
    component = payload.get("componentName", payload.get("targetComponentName"))
    if payload.get("componentName") and payload.get("targetComponentName") not in (None, component):
        raise CapabilityUnavailable("INVALID_CONVERSION", "目标组件类型不一致。")
    if component not in FIELD_COMPONENTS:
        raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"尚未登记目标组件新增规则: {component}。")
    require_component(component, context.get("capabilities"), context=context, creation=True)
    caps = context.get("capabilities", {})
    conversion = caps.get("componentConversion", {})
    policies = context.get("nodePolicies", caps.get("nodePolicies", {}))
    if not isinstance(conversion, Mapping) or conversion.get("contractVersion") != CONVERSION_CONTRACT or conversion.get("atomic") is not True:
        raise CapabilityUnavailable("CONVERSION_UNSUPPORTED", "宿主尚未声明受控目标属性及原子替换能力，不能删除重建。")
    if not isinstance(policies, Mapping) or policies.get(node_id, {}).get("canConvert") is not True:
        raise CapabilityUnavailable("NODE_READ_ONLY", "宿主未授权此节点进行组件替换。")
    if not isinstance(caps.get("catalogVersion"), str) or not caps["catalogVersion"].strip():
        raise CapabilityUnavailable("MISSING_PROPERTY_CATALOG", "组件替换需要真实属性目录版本。")
    if component == node.get("componentName"):
        raise CapabilityUnavailable("CONVERSION_SAME_TYPE", "组件类型未改变，请通过普通属性修改处理，不删除重建。")
    assert_no_replacement_references(node, context)
    raw = payload.get("props", {})
    if not isinstance(raw, Mapping):
        raise CapabilityUnavailable("INVALID_CONVERSION", "目标属性必须为对象。")
    rules = get_component_rules(component)
    props = {}
    for key, value in raw.items():
        canonical = rules.canonical_property(key)
        if canonical in {"id", "name", "identifiers", "sourceFieldId", "componentName", "disabledName",
                         "__proto__", "prototype", "constructor"} or "." in canonical or "[" in canonical:
            raise CapabilityUnavailable("FORBIDDEN_PROPERTY", "组件替换不能改写字段身份、绑定或任意属性路径。")
        if canonical in props:
            raise CapabilityUnavailable("PROPERTY_CONFLICT", "同一目标属性不能用多个别名重复配置。")
        props[canonical] = deepcopy(value)
    allowed = writable_props(component, caps, creation=True, context=context)
    metadata = require_component(component, caps)
    definitions = metadata.get("properties", {})
    source_rules = get_component_rules(node["componentName"])
    for prop in MIGRATED_PROPERTIES:
        if prop not in props and prop in rules.properties and prop in source_rules.properties:
            before = source_rules.snapshot(node, prop)
            if before["exists"] and (prop in allowed or prop in definitions):
                props[prop] = deepcopy(before["value"])
    if not isinstance(props.get("label"), str) or not props["label"].strip():
        raise ConversionInformationRequired("CONVERSION_LABEL_REQUIRED", "请提供目标组件的字段标题。")
    candidate = {"id": node_id, "componentName": component,
                 "props": {"name": node.get("props", {}).get("name")}}
    basic = {key: value for key, value in props.items() if key in {"label", "placeholder", "required", "options"}}
    if component in OPTION_COMPONENTS:
        if "options" not in basic:
            raise ConversionInformationRequired("CONVERSION_OPTIONS_REQUIRED", "请提供目标组件的真实选项名称和保存值，再确认替换。")
        basic["options"] = normalize_field_options({"options": basic["options"]}, context)
        props["options"] = basic["options"]
    elif "options" in basic:
        raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", "目标组件不支持平面选项。")
    validate_writable_props(component, basic, caps, creation=True, context=context)
    for prop, value in basic.items():
        if prop == "options":
            candidate["props"]["options"] = {"dataSource": [
                {**option, "primaryKey": str(index), "activeKey": False, "disabled": False, "color": None}
                for index, option in enumerate(value, 1)], "isColor": False, "nextValueSeed": len(value) + 1}
        else:
            rules.validate(candidate, prop, value, definitions.get(prop, {}))
            rules.simulate(candidate, prop, {"exists": True, "value": value})
    advanced = {key: value for key, value in props.items() if key not in basic}
    expected_basic = {prop: rules.snapshot(candidate, prop) for prop in basic if prop != "options"}
    if advanced:
        synthetic = deepcopy(dict(context))
        synthetic["capabilities"].pop("propertyCatalog", None)
        synthetic["capabilities"]["components"] = {component: deepcopy(metadata)}
        synthetic["currentSchema"]["fields"] = [
            candidate if other.get("id") == node_id else other
            for other in synthetic["currentSchema"]["fields"]]
        synthetic["resolvedProperties"] = {}
        synthetic["nodePolicies"] = {**dict(policies), node_id: {
            "canModify": True, "canRead": True, "saved": False, "disabledName": False,
            "bindingState": "unbound", "allowedProperties": list(definitions)}}
        items = [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}}] + [
            {"capability": "form.property.change", "slots": {
                "node_id": node_id, "property": prop, "operation": "set", "value": value}}
            for prop, value in advanced.items()]
        result = compile_property_request(items, synthetic, {"proposalId": "replacement-validation"})
        if result["status"] not in ("ready", "no_change"):
            error = result["diagnostics"][0]
            exception = ConversionInformationRequired if result["status"] == "needs_clarification" else CapabilityUnavailable
            raise exception(error["code"], error["message"])
        for action in result.get("actions", []):
            change = action["payload"]
            rules.simulate(candidate, change["property"], {"exists": True, "value": change["value"]})
            props[change["property"]] = deepcopy(change["value"])
    for prop, expected in expected_basic.items():
        if not rules.matches(prop, rules.snapshot(candidate, prop), expected):
            raise CapabilityUnavailable("SEMANTIC_CONFLICT", "目标属性的派生影响无法同时满足全部配置，未生成替换动作。")
    for prop in basic:
        if prop != "options":
            rules.validate_candidate(candidate, prop)
    payload.pop("targetComponentName", None)
    payload["componentName"] = component
    payload["props"] = props
