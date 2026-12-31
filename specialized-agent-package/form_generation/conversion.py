"""Compile one indivisible, capability-negotiated component replacement."""
from copy import deepcopy
from typing import Any, Mapping
import re

from .components import COMPONENT_ALIASES, FIELD_COMPONENTS, OPTION_COMPONENTS, PROPERTY_COMPONENTS, get_component_rules
from .completion import normalize_field_options
from .components.validation import Rejected
from .context_contract import execution_definition
from .host import CapabilityUnavailable, require_component, target_node_id, validate_writable_props, writable_props
from .persistence import binding_state, require_replaceable
from .modes import require_flow, validate_scope

CONVERSION_CONTRACT = "component_replacement.v1"
CONVERSION_EXCLUDED_PROPERTIES = frozenset({"name", "id", "identifiers", "sourceFieldId", "componentName", "disabledName"})
CONVERSION_QUESTIONS = {"Input.TextArea": {"rows": (3, 4, 6)}}
CONVERSION_EFFECT = "确认后删除旧组件并在原位置重建；节点身份改变，同名属性按目标规则迁移，数据库字段名称及绑定不作为迁移配置；目标不支持的专有配置不迁移；应用后尚未保存，可整体撤销。"
CONVERSION_TARGETS = frozenset(FIELD_COMPONENTS) | {"CascaderSelect"}
CONVERSION_FRAGMENT_RULE = (
    "转换片段仅生成当前目标组件的配置slots.payload.props；已确认nodeId和目标componentName由Python填入，不必重复生成。"
    "component_work.component_name/node_id/target_component_name是计划参数，不是执行动作参数；"
    "正式动作的componentName始终是目标类型，不能填写源类型。若显式提供身份或类型，必须与冻结计划一致，冲突会拒绝而非覆盖。"
    "props使用菜单按目标契约提供的语义键和值结构；CascaderSelect.options仅填写{entries:[{label,value,parent,disabled?}]}，"
    "parent为在前父项的从0开始序号，根项填null；Python构造dataSource和children，模型不生成完整树。"
    "不使用平面选项补丁或模板示例数据。"
    "结构修复保留已经明确的省市label、value、层级及顺序，不擅自替换内容或添加远程请求。"
)


class ConversionInputError(ValueError):
    def __init__(self, path, actual, expected, reason, *, code="INVALID_CONVERSION"):
        import json
        self.diagnostic = {"code": code, "path": path, "actual": deepcopy(actual),
                           "expected": deepcopy(expected), "reason": reason}
        actual_text = json.dumps(actual, ensure_ascii=False, default=str)
        expected_text = json.dumps(expected, ensure_ascii=False, default=str)
        super().__init__(f"转换配置错误，位置：{path}；实际值：{actual_text}；期望：{expected_text}；{reason}。")


def _same_input(left, right):
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        return left.keys() == right.keys() and all(_same_input(value, right[key]) for key, value in left.items())
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_same_input(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right


def normalize_conversion_fragment(payload, item, host, group, schema, *, path):
    """Translate the model envelope once; never rewrite component business data."""
    if not isinstance(payload, dict):
        raise ConversionInputError(path, payload, "object", "动作参数必须为对象")
    allowed = {"nodeId", "node_id", "fieldId", "containerId", "useSelection", "componentName",
               "targetComponentName", "target_component_name", "component_name", "props", "properties"}
    for key in payload:
        if key not in allowed:
            raise ConversionInputError(f"{path}.{key}", payload[key], sorted(allowed), "未登记的转换参数")
    expected_node, expected_target = item.get("node_id"), item.get("target_component_name")
    if not isinstance(expected_node, str) or not expected_node:
        raise ConversionInputError(path + ".nodeId", expected_node, "冻结计划中的真实node_id", "缺少已确认节点")
    if not isinstance(expected_target, str) or not expected_target:
        raise ConversionInputError(path + ".componentName", expected_target, "冻结计划中的target_component_name", "缺少已确认目标类型")
    for key in ("nodeId", "node_id", "fieldId", "containerId", "useSelection"):
        if key not in payload:
            continue
        value = payload[key]
        if key == "useSelection" and value is not True:
            raise ConversionInputError(f"{path}.{key}", value, True, "useSelection仅接受布尔true，且选中节点须与冻结节点一致")
        actual = target_node_id({"useSelection": True}, host) if key == "useSelection" else value
        if not isinstance(actual, str) or actual != expected_node:
            raise ConversionInputError(f"{path}.{key}", value, expected_node, "节点身份不符合冻结计划")
    targets = []
    for key in ("componentName", "targetComponentName", "target_component_name"):
        if key in payload:
            value = payload[key]
            canonical = COMPONENT_ALIASES.get(value, value) if isinstance(value, str) else value
            if targets and canonical != targets[0][1]:
                raise ConversionInputError(f"{path}.{key}", value, targets[0][1], "重复目标类型冲突")
            targets.append((key, canonical))
    for key, value in targets:
        if value != expected_target:
            raise ConversionInputError(f"{path}.{key}", payload[key], expected_target, "目标类型不符合冻结计划")
    if "component_name" in payload:
        source = payload["component_name"]
        canonical = COMPONENT_ALIASES.get(source, source) if isinstance(source, str) else source
        if not targets or canonical != item.get("component_name"):
            raise ConversionInputError(path + ".component_name", source,
                {"source": item.get("component_name"), "target_component_name": expected_target},
                "计划层源类型只能随明确目标校验，不能当作执行目标类型")
    if "props" in payload and "properties" in payload and not _same_input(payload["props"], payload["properties"]):
        raise ConversionInputError(path + ".properties", payload["properties"], payload["props"], "重复目标配置冲突")
    bucket = "props" if "props" in payload or "properties" not in payload else "properties"
    raw = payload.get(bucket, {})
    if not isinstance(raw, dict):
        raise ConversionInputError(f"{path}.{bucket}", raw, "object", "目标配置必须为对象")
    rules, props, original_keys = get_component_rules(expected_target), {}, {}
    for key, value in raw.items():
        prop = rules.canonical_property(key)
        normalized = rules.normalize_requirement_value(prop, value)
        if prop in props and not _same_input(props[prop], normalized):
            raise ConversionInputError(f"{path}.{bucket}.{key}", value, props[prop], "同一语义属性的别名值冲突")
        props[prop] = normalized
        original_keys.setdefault(prop, key)
    for entry in item.get("confirmed", []):
        prop = rules.canonical_property(entry["property"])
        props.setdefault(prop, rules.normalize_requirement_value(prop, entry["value"]))
    result = {"nodeId": expected_node, "componentName": expected_target, "props": props}
    try:
        validate_conversion_fragment(result, group, schema, path=path)
    except ConversionInputError as error:
        canonical_path = error.diagnostic["path"]
        for prop, key in original_keys.items():
            prefix = f"{path}.props.{prop}"
            if canonical_path == prefix or canonical_path.startswith((prefix + ".", prefix + "[")):
                error_path = f"{path}.{bucket}.{key}" + canonical_path[len(prefix):]
                raise ConversionInputError(error_path, error.diagnostic["actual"], error.diagnostic["expected"],
                    error.diagnostic["reason"], code=error.diagnostic["code"]) from error
        raise
    return result


def conversion_fragment_schema(item, group, context):
    """Project the executable target value contracts into the model's config-only input."""
    from .creation import creation_schemas

    component = item["target_component_name"]
    basic, properties = creation_schemas(component), {}
    rules = get_component_rules(component)
    for prop in group:
        if prop in basic and prop in {"label", "required", "placeholder", "options"}:
            schema = basic[prop]
        else:
            try:
                definition = conversion_definition(component, prop, context)
                schema = definition.get("valueSchema", definition.get("schema"))
            except CapabilityUnavailable:
                continue
        if isinstance(schema, Mapping):
            properties[prop] = {**deepcopy(schema), "description": rules.properties[prop].description
                                if prop in rules.properties else "目标组件配置"}
    return {"type": "object", "additionalProperties": False, "required": ["props"], "properties": {
        "nodeId": {"const": item["node_id"]}, "componentName": {"const": component},
        "props": {"type": "object", "additionalProperties": False, "properties": properties}}}


def _validate_fragment_schema(value, schema, path):
    from .components.validation import validate_schema
    try:
        validate_schema(value, schema)
        return
    except Rejected as error:
        if error.code not in {"INVALID_VALUE", "UNBOUNDED_OBJECT"}:
            raise
        failure = error
    if isinstance(value, dict) and schema.get("type") == "object":
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                raise ConversionInputError(f"{path}.{key}", {"exists": False}, properties.get(key), "缺少必填配置")
        for key, child in value.items():
            if key not in properties:
                raise ConversionInputError(f"{path}.{key}", child, sorted(properties), "未登记的目标配置")
            _validate_fragment_schema(child, properties[key], f"{path}.{key}")
    elif isinstance(value, list) and schema.get("type") == "array":
        for index, child in enumerate(value):
            _validate_fragment_schema(child, schema["items"], f"{path}[{index}]")
    raise ConversionInputError(path, value, schema, failure.message) from failure


def validate_conversion_fragment(payload, group, schema, *, path):
    component, props = payload["componentName"], payload["props"]
    if component == "CascaderSelect" and "options" in props:
        from .components.definitions.CascaderSelect import validate_conversion_options
        try:
            validate_conversion_options(props["options"])
        except Rejected as error:
            detail = error.diagnostic
            raise ConversionInputError(path + ".props.options" + detail["path"][1:], detail["actual"],
                detail["expected"], error.message, code=error.code) from error
    for prop in props:
        if prop not in group:
            raise ConversionInputError(f"{path}.props.{prop}", props[prop], list(group), "目标配置越出当前工作组")
    _validate_fragment_schema(payload, schema, path)


class ConversionInformationRequired(CapabilityUnavailable):
    """A business value can be supplied without relaxing capability checks."""

    def __init__(self, code, message, *, property_name=None):
        super().__init__(code, message)
        self.property_name = property_name
        self.node_id = None


def conversion_definition(component, prop, context):
    caps = context["capabilities"]
    grant = require_component(component, caps).get("properties", {}).get(prop)
    if not isinstance(grant, Mapping) or grant.get("supported") is False or grant.get("writable") is False:
        raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"目标组件不支持或未授权迁移、设置“{prop}”。")
    if "set" not in grant.get("operations", []):
        raise CapabilityUnavailable("OPERATION_UNSUPPORTED", f"目标组件未授权设置“{prop}”。")
    definition = execution_definition(component, prop, grant, caps.get("propertyRules", {}))
    validate_scope(definition, context, f"{component}.{prop}")
    return definition


def conversion_properties(node, component, explicit, context):
    """Read semantic snapshots, never copy a raw props object or field identity."""
    from .components.definitions._shared.choice import MULTI_COMPONENTS, read_options

    source = get_component_rules(node["componentName"])
    target = get_component_rules(component)
    deferred = context.get("_conversion_decisions", {}).get("deferred", {}).get(node["id"], [])
    props, migrated = deepcopy(explicit), set()
    for prop in source.properties:
        if prop in CONVERSION_EXCLUDED_PROPERTIES or prop not in target.properties or prop in props or prop in deferred:
            continue
        before = source.snapshot(node, prop)
        if prop == "required" and not before["exists"] and "required" in node.get("props", {}):
            before = {"exists": True, "value": node["props"]["required"]}
        if prop == "defaultValue" and node["componentName"] in OPTION_COMPONENTS:
            if node.get("props", {}).get("defaultValueConfig") == "formula":
                raise CapabilityUnavailable("UNSUPPORTED_DEFAULT_MODE", "默认值公式暂不支持迁移，不能作为静态默认项转换。")
            if not before["exists"] and "options" in node.get("props", {}):
                _, options = read_options(node)
                active = [item.get("value") for item in options if item.get("activeKey") is True]
                if node["componentName"] not in MULTI_COMPONENTS and len(active) > 1:
                    raise CapabilityUnavailable("INVALID_DEFAULT_OPTION", "原单选字段存在多个默认项，不能安全转换。")
                if active:
                    before = {"exists": True, "value": active if node["componentName"] in MULTI_COMPONENTS else active[0]}
        if not before["exists"]:
            continue
        value = before["value"]
        if prop == "options":
            if component == "CascaderSelect":
                continue  # A flat source has no lossless province/city tree representation.
            raw, options = read_options(node)
            if (isinstance(raw, dict) and set(raw) - {"dataSource", "isColor", "nextValueSeed"}
                    or any(set(item) - {"label", "value", "primaryKey", "activeKey", "disabled", "color"}
                           or item.get("disabled") is True or item.get("color") not in (None, "")
                           for item in options)):
                raise CapabilityUnavailable(
                    "CONVERSION_OPTION_METADATA_UNSUPPORTED",
                    "原选项含停用、颜色、层级、关联或未知配置，当前替换的平面选项合同不能完整保留，尚不能安全转换。",
                )
            if any(key in item and type(item[key]) is not bool
                   for item in options for key in ("activeKey", "disabled")):
                raise CapabilityUnavailable("INVALID_OPTIONS", "原选项的默认或停用状态无效，不能安全转换。")
            value = [{key: deepcopy(item.get(key)) for key in ("label", "value")} for item in options]
        else:
            value = target.normalize_copy(prop, value)
        props[prop] = deepcopy(value)
        migrated.add(prop)
    return props, migrated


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
            if binding_state(node, context) != "unbound":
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
    if component not in CONVERSION_TARGETS:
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
    writable_props(component, caps, creation=True, context=context)
    metadata = require_component(component, caps)
    definitions = metadata.get("properties", {})
    props, migrated = conversion_properties(node, component, props, context)
    node_policy = policies[node_id]
    locked = set(node_policy.get("lockedProperties", [])) | set(node_policy.get("readOnlyProperties", []))
    if node_policy.get("canModify") is False or locked.intersection(props):
        raise CapabilityUnavailable("PROPERTY_READ_ONLY", "转换目标配置包含宿主明确锁定的属性，不能通过替换绕过。")
    for prop in props:
        if prop not in {"label", "placeholder", "required", "options"} and prop not in definitions:
            raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", f"目标组件不支持或未授权迁移、设置“{prop}”。")
    if not isinstance(props.get("label"), str) or not props["label"].strip():
        raise ConversionInformationRequired("CONVERSION_LABEL_REQUIRED", "请提供目标组件的字段标题。", property_name="label")
    candidate = {"id": node_id, "componentName": component,
                 "props": {"name": node.get("props", {}).get("name")}}
    basic_keys = {"label", "placeholder", "required", "options"}
    if component == "CascaderSelect":
        from .components.definitions.CascaderSelect import validate_conversion_options
        basic_keys.remove("options")
        if "options" not in props:
            raise ConversionInformationRequired("CONVERSION_OPTIONS_REQUIRED", "请提供级联选择的完整静态层级数据源。", property_name="options")
        validate_conversion_options(props["options"])
        if not props["options"]["dataSource"]:
            raise ConversionInformationRequired("CONVERSION_OPTIONS_REQUIRED", "转换级联选择需要非空真实数据源，不能使用模板示例选项。", property_name="options")
        if "defaultValue" in migrated and props["defaultValue"] is not None:
            raise ConversionInformationRequired("CONVERSION_PROPERTY_REQUIRED",
                "原平面默认项不能当作级联路径迁移，请确认不设置默认值或稍后手动更新。", property_name="defaultValue")
        if "defaultValue" in props and props["defaultValue"] is not None:
            raise CapabilityUnavailable("CASCADER_DEFAULT_CONFLICT",
                "配置新级联数据源会原子清空默认值，本次只能使用defaultValue=null，不能同时设置默认路径。")
    basic = {key: value for key, value in props.items() if key in basic_keys}
    if component in OPTION_COMPONENTS:
        validate_writable_props(component, {"options": basic.get("options")}, caps, creation=True, context=context)
        if "options" not in basic:
            raise ConversionInformationRequired("CONVERSION_OPTIONS_REQUIRED", "请提供目标组件的真实选项名称和保存值，再确认替换。", property_name="options")
        from .completion import FormInformationRequired
        previous_options = basic["options"]
        source_options = node.get("props", {}).get("options")
        seed = source_options.get("nextValueSeed", 1) if isinstance(source_options, dict) else 1
        try:
            basic["options"] = normalize_field_options({"options": previous_options}, context, next_value_seed=seed)
        except FormInformationRequired as error:
            raise ConversionInformationRequired("CONVERSION_OPTIONS_REQUIRED", str(error), property_name="options") from error
        props["options"] = basic["options"]
        from .components.definitions._shared.choice import remap_option_default, read_options
        mapping = {old["value"].strip(): new["value"] for old, new in zip(previous_options, basic["options"])}
        if node["componentName"] in OPTION_COMPONENTS and source_options is not None:
            _, source_items = read_options(node)
            for item in source_items:
                matches = [option for option in basic["options"] if option["label"] == item.get("label")]
                if (item.get("value") not in mapping and len(matches) == 1
                        and sum(other.get("label") == item.get("label") for other in source_items) == 1):
                    mapping[item["value"]] = matches[0]["value"]
        if "defaultValue" in props:
            props["defaultValue"] = remap_option_default(props["defaultValue"], mapping)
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
    for prop in list(advanced):
        definition = conversion_definition(component, prop, context)
        equivalent_default = (prop in migrated and "default" in definition
                              and type(advanced[prop]) is type(definition["default"])
                              and advanced[prop] == definition["default"])
        prerequisite = rules.properties.get(prop).prerequisite if prop in rules.properties else None
        if prerequisite and props.get(prerequisite) is not True and not (prop == "requiredMessage" and not advanced[prop]):
            if equivalent_default:
                props.pop(prop)
                advanced.pop(prop)
                continue
            conversion_definition(component, prerequisite, context)
            from .creation import property_label
            raise ConversionInformationRequired(
                "CONVERSION_PROPERTY_CONDITION_REQUIRED",
                f"保留{property_label(component, prop)}需要开启{property_label(component, prerequisite)}。",
                property_name=prerequisite,
            )
        try:
            rules.validate(candidate, prop, advanced[prop], definition)
        except Rejected as error:
            if equivalent_default and error.code == "INVALID_VALUE":
                props.pop(prop)
                advanced.pop(prop)
                continue
            if prop in migrated and error.code in {"INVALID_VALUE", "INVALID_DEFAULT", "INVALID_DEFAULT_OPTION"}:
                raise ConversionInformationRequired(
                    "CONVERSION_PROPERTY_REQUIRED", "原配置不能直接用于目标组件，请确认此项配置。",
                    property_name=prop,
                ) from error
            raise
    expected_basic = {prop: rules.snapshot(candidate, prop) for prop in basic if prop != "options"}
    if advanced:
        synthetic = deepcopy(dict(context))
        synthetic.pop("_conversion_decisions", None)
        synthetic["capabilities"].pop("propertyCatalog", None)
        synthetic["capabilities"]["components"] = {component: deepcopy(metadata)}
        synthetic["currentSchema"]["fields"] = [
            candidate if other.get("id") == node_id else other
            for other in synthetic["currentSchema"]["fields"]]
        synthetic["resolvedProperties"] = {}
        synthetic["nodePolicies"] = {**dict(policies), node_id: {
            **dict(node_policy), "canModify": True, "canRead": True, "allowedProperties": list(definitions)}}
        items = [{"capability": "proposal.begin", "slots": {"result_kind": "property_changes"}}] + [
            {"capability": "form.property.change", "slots": {
                "node_id": node_id, "property": prop, "operation": "set", "value": value}}
            for prop, value in advanced.items()]
        result = compile_property_request(items, synthetic, {"proposalId": "replacement-validation"})
        if result["status"] not in ("ready", "no_change"):
            error = result["diagnostics"][0]
            if result["status"] == "needs_clarification":
                raise ConversionInformationRequired(error["code"], error["message"])
            raise CapabilityUnavailable(error["code"], error["message"])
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
