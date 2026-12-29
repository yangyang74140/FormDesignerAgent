"""Input properties and single-line format validation."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import PropertyRule, boolean, enum, string
from ..validation import reject, validate_schema
from ._shared import text
from ... import related_fields
from ._shared.text import (EXECUTION_PROPERTIES as TEXT_EXECUTION_PROPERTIES,
                           complete_property_plan, matches, normalize_copy)
from ._shared.display_formats import format_validation

INPUT_FORMAT_OPTIONS = (
    ("none", "无"), ("chinese", "中文"), ("number", "数字"), ("letter", "字母"),
    ("letter_num", "字母和数字"), ("phone", "手机号码"), ("tel", "电话号码"),
    ("postcode", "邮政编码"), ("idcard", "身份证号码"), ("email", "邮箱"),
)
INPUT_FORMATS = [value for value, _ in INPUT_FORMAT_OPTIONS]
EXECUTION_PROPERTIES = {
    **TEXT_EXECUTION_PROPERTIES,
    "format": "formatValidation",
    "formatMessage": "formatValidation",
}
LOCAL_REFERENCE_PROPERTIES = ("relatedField",)
FORMAT_VALIDATION_SCHEMA = {
    "type": "object",
    "properties": {
        "format": {"type": "string", "enum": INPUT_FORMATS},
        "message": {"type": "string", "maxLength": 200},
    },
    "required": ["format"],
    "additionalProperties": False,
}


def prepare_property_plan(item, node):
    text.prepare_property_plan(item, node)
    if item["operation"] != "property_changes":
        return

    if item.get("related_field_operation") == "clear":
        if any(entry["property"] == "relatedField" for entry in item.get("confirmed", [])):
            reject("RELATED_OPERATION_CONFLICT", "解除关联不应同时指定新的关联字段。")
        operation = {"node_id": item["node_id"], "property": "relatedField", "operation": "clear"}
        frozen = item.setdefault("frozenOperations", [])
        if operation not in frozen:
            frozen.append(operation)
    confirmed = item.get("confirmed", [])
    leaf_values = {entry["property"]: entry["value"] for entry in confirmed
                   if entry["property"] in {"format", "formatMessage"}}
    requested = set(item.get("properties", [])) | set(leaf_values)
    if not requested.intersection({"format", "formatMessage"}):
        return

    props = node.get("props", {}) if isinstance(node, Mapping) else {}
    value = {"format": leaf_values.get("format", props.get("format", "none"))}
    if "formatMessage" in leaf_values:
        value["message"] = leaf_values["formatMessage"]
    elif "formatMessage" in props:
        value["message"] = props["formatMessage"]

    item["properties"] = list(dict.fromkeys(
        "formatValidation" if prop in {"format", "formatMessage"} else prop
        for prop in item["properties"]
    ))
    item["confirmed"] = [entry for entry in confirmed
                         if entry["property"] not in {"format", "formatMessage"}]
    item["confirmed"].append({"property": "formatValidation", "value": value})
    item["resolvedPlanProperties"] = list(dict.fromkeys([
        *item.get("resolvedPlanProperties", []), "formatValidation"
    ]))


PROPERTIES = {
    **text.PROPERTIES,
    "relatedField": PropertyRule(schema=related_fields.VALUE_SCHEMA, handler_required=True,
        unvalidated_operations=("clear",), editable_after_save=True, label="选择关联表单字段",
        aliases=("关联字段", "关联表单字段"), value_format={"kind": "related-field",
            "labels": {"source": "关联来源", "field": "关联字段", "unresolved": "原有关联来源无法唯一确定"}},
        description="仅已有单行文本：设置或改绑先用两轮原生澄清选择画布真实来源、再读取真实目录选字段；解除使用clear，无value。"
            "新增/copy/unset/reset暂不支持；来源按sourceNodeId固定，不从类型猜第一个，节点绑定与表单relatedFields由宿主原子同步。"),
    "allowClear": boolean(reset=False, has_reset=True, aliases=('清空按钮',), description='显示清除按钮设为 true，隐藏设为 false。修改开关不会立即清空字段值。', label="清除按钮"),
    "isUnique": boolean(handler_required=True, reset=False, has_reset=True, aliases=('禁止重复值',), label="不允许重复值", description="只配置唯一性开关；配置不要求查重服务，不表示已执行查重或后端约束生效；reset 为 false 并保留提示"),
    "uniqueMessage": string(prerequisite="isUnique", reset="", has_reset=True, label="提示内容（不允许重复值）", aliases=("重复提示", "重复值提示", "重复提示内容"), description="可同批开启 isUnique 后填写；clear/reset 为空串，真实重复判定及提示展示由设计器负责"),
    "format": enum(INPUT_FORMATS, reset="none", has_reset=True, label="格式校验", options=INPUT_FORMAT_OPTIONS, description="与格式提示按宿主 formatValidation 复合语义处理；已有自定义 pattern 会遮蔽内置格式，冲突须先处理"),
    "formatMessage": string(label="格式校验提示内容", description="依赖最终 format 非 none；不得绕过复合语义授权单独写入"),
    "formatValidation": PropertyRule(handler_required=True, aliases=('输入格式校验',), label="格式校验及提示", value_format=format_validation(INPUT_FORMAT_OPTIONS), description='成组配置 {format,message?}，message 最多 200 字符；format 枚举为 ' + '/'.join(INPUT_FORMATS) + '；省略 message 删除旧提示，clear/reset 写 none 并删除提示，unset 不支持；已有非空 pattern 时拒绝'),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "formatValidation":
        props = node.get("props", {})
        if "format" not in props and "formatMessage" not in props:
            return {"exists": False}
        value = {"format": props.get("format", "none")}
        if "formatMessage" in props:
            value["message"] = props["formatMessage"]
        return {"exists": True, "value": value}
    return text.snapshot(node, prop)


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "relatedField":
        return {"exists": False}
    if prop == "formatValidation":
        return {"exists": True, "value": {"format": "none"}}
    if prop == "format":
        return {"exists": True, "value": "none"}
    return text.clear(node, prop)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "relatedField":
        validate_schema(value, related_fields.VALUE_SCHEMA)
        return True
    if prop == "formatValidation":
        validate_schema(value, FORMAT_VALIDATION_SCHEMA)
        return True
    return text.validate(node, prop, value)


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    if prop == "relatedField":
        if after["exists"]:
            from copy import deepcopy
            node["props"][prop] = deepcopy(after["value"])
        else:
            node["props"].pop(prop, None)
        return ["由宿主原子同步节点绑定与表单关联映射；不读取业务记录，保存独立"]
    if prop == "formatValidation":
        props, value = node["props"], after.get("value")
        props["format"] = value["format"]
        if "message" in value:
            props["formatMessage"] = value["message"]
        else:
            props.pop("formatMessage", None)
        return ["成组更新内置格式校验及提示，不创建任意 rules 数组"]
    return text.simulate(node, prop, after)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    text.validate_candidate(node, prop)
    props = node.get("props", {})
    if prop == "formatMessage" and props.get("format", "none") == "none":
        reject("PROPERTY_CONDITION_UNMET", "格式提示需要启用非 none 的格式校验。", True)
    if prop in {"format", "formatMessage", "formatValidation"}:
        format_value = props.get("format", "none")
        validation = props.get("validation")
        validation_pattern = validation.get("pattern") if isinstance(validation, Mapping) else None
        if (prop == "formatValidation" or format_value != "none") and (_has_pattern(props.get("pattern")) or _has_pattern(validation_pattern)):
            reject("FORMAT_VALIDATION_SHADOWED", "已有自定义 pattern 优先于内置格式校验；请先处理冲突。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "formatMessage":
        return ("format",)
    if prop == "uniqueMessage":
        return ("isUnique",)
    return text.dependencies(prop)


def validate_compound(node, prop, value, original, candidate):
    if prop != "relatedField":
        return
    source_id = value["sourceNodeId"]
    before = next((source for source in original if source["id"] == source_id), None)
    after = next((source for source in candidate if source["id"] == source_id), None)
    if before is None or before != after:
        reject("CHANGE_OVERLAP", "关联来源在同批中被修改或重建，不能沿用原字段目录。")


def simulate_transaction(node, prop, after, definition, original, candidate, context, candidate_schema):
    if prop != "relatedField":
        return
    if definition.get("handlerId") != "related-field.v1":
        reject("MISSING_COMPOUND_HANDLER", "关联字段缺少本轮真实专用处理器。")
    if after["exists"]:
        related_fields.validate_binding(node, after["value"], context["currentSchema"],
            getattr(context, "related_metadata", {}))
    related_fields.simulate_binding(node, after, context, candidate_schema)


def _has_pattern(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())
