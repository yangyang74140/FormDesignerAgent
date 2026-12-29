"""NumberPicker properties and paired numeric defaults."""
from __future__ import annotations

import math
from typing import Any, Mapping

from ..common import PropertyRule, boolean, default_snapshot, enum, number, simulate_default, string, validate_default
from ..validation import reject, validate_schema
from ._shared.display_formats import modeled_default, numeric_range

RAW_PROPERTY_NAMES = ("label", "required", "placeholder")
RAW_CREATE_PROPERTY_NAMES = (*RAW_PROPERTY_NAMES, "name")

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)

RELATED_FIELD_COMPONENT = "NumberPicker"

PROPERTIES = {
    "placeholder": string(reset="请输入数字", has_reset=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符", "提示文字")),
    "defaultValue": PropertyRule(default_content_schema={"type": "number"}, unvalidated_operations=("clear", "reset"), aliases=('初始值',), label="默认值", value_format=modeled_default("number"), description='面板模式为无、自定义、公式编辑器；本地接受 {mode:"undefined"} 或 {mode:"custom",value:有限数字}，0 合法。value 是存储值，百分比显示乘100、千分比乘1000；不接受字符串或布尔；clear/reset 成对清理模式与内容，unset 不支持。公式编辑器配置依赖接口，当前暂不支持通过 Agent 配置'),
    "numericRange": PropertyRule(handler_required=True, reset={}, has_reset=True, unvalidated_operations=("clear", "reset"), label="数值范围", aliases=("最小值和最大值",), value_format=numeric_range(), description="成组处理面板最小值、最大值及各自提示内容，每侧为 {value:有限数字,message?:最多200字}；比较包含端点的存储值，不按百分比显示值比较，也不夹紧输入。省略边界关闭并删除旧值和提示，clear/reset 为 {}；unset 不支持"),
    "precision": number(0, 10, default=0, has_default=True, saved_lock=True, label="小数位数", aliases=("精度",), description="面板 NumberSetter 为有限数值0–10，未声明整数精度；显示 helper 向下取整。真实语义目录额外收窄为整数0–10，仍取本轮目录交集；保存后锁定。仅显示精度，不擅自增加静态默认值小数位校验"),
    "numberType": enum(["numeric", "permille", "percent"], default="numeric", has_default=True, saved_lock=True, label="类型", aliases=("数字类型", "数值类型"), options=(("numeric", "数值"), ("permille", "千分比"), ("percent", "百分比")), description="存储值保持不变：numeric直接显示，percent乘100显示并回写除100，permille乘1000显示并回写除1000；类型后缀%/‰优先于单位；保存后锁定"),
    "showAmountInUppercase": boolean(default=False, has_default=True, aliases=('显示大写金额',), label="金额大写", description="默认false；仅类型numeric时展示金额大写，其他类型保留配置但不显示；不更改数字存储值"),
    "amountInUppercase": enum(["inner", "outer"], default="outer", has_default=True, prerequisite="showAmountInUppercase", aliases=('大写金额位置',), label="金额大写显示", options=(("inner", "大写显示在输入框内"), ("outer", "大写显示在输入框外")), description="依赖金额大写开启，默认outer；inner与单位并列，outer在输入框外；仅numeric生效"),
    "thousandsSeparator": boolean(default=False, has_default=True, label="千位分隔符", aliases=("千分位分隔符",), description="仅格式化显示，输入解析去掉逗号，不把分隔符写入数值"),
    "step": number(0, default=1, has_default=True, aliases=('每次增减量',), label="步长", description="有限数值且不小于0，默认1，0合法；PC步进器按显示值增减，percent/permille的存储增量分别为step/100和step/1000；移动端保留面板配置但无步进器、不消费step"),
    "innerAfter": string(default="", has_default=True, reset="", has_reset=True, aliases=('数字单位',), label="单位", description="默认空串，显示时去除首尾空白；仅numeric使用单位，percent/permille由%/‰覆盖；真实语义目录限制50字，本地不猜面板未声明的上限"),
    "minEnable": boolean(default=False, has_default=True, label="最小值", aliases=("启用最小值",), description="面板开关；最终开启必须存在有限min。关闭保留已有数值和提示；清理整组请使用numericRange。真实宿主仅开放组合范围，未独立开放此叶子"),
    "min": number(prerequisite="minEnable", label="最小值数值", description="面板标签为空，位于最小值开关下；此展示名用于消歧。有限存储值，包含端点；依赖最终minEnable=true，真实宿主仅开放numericRange"),
    "minMessage": PropertyRule({"type": "string", "maxLength": 200}, prerequisite="minEnable", reset="", has_reset=True, label="提示内容（最小值）", aliases=("最小值提示内容", "最小值提示", "提示内容"), description="面板原名提示内容，父项最小值；最多200字来自真实范围目录。空白提示运行时回退数值不能小于边界；真实宿主仅开放numericRange"),
    "maxEnable": boolean(default=False, has_default=True, label="最大值", aliases=("启用最大值",), description="面板开关；最终开启必须存在有限max。关闭保留已有数值和提示；清理整组请使用numericRange。真实宿主仅开放组合范围，未独立开放此叶子"),
    "max": number(prerequisite="maxEnable", label="最大值数值", description="面板标签为空，位于最大值开关下；此展示名用于消歧。有限存储值，包含端点；依赖最终maxEnable=true，真实宿主仅开放numericRange"),
    "maxMessage": PropertyRule({"type": "string", "maxLength": 200}, prerequisite="maxEnable", reset="", has_reset=True, label="提示内容（最大值）", aliases=("最大值提示内容", "最大值提示", "提示内容"), description="面板原名提示内容，父项最大值；最多200字来自真实范围目录。空白提示运行时回退数值不能大于边界；真实宿主仅开放numericRange"),
}


RANGE_PANEL_PROPERTIES = frozenset(
    key for bound in ("min", "max") for key in (bound, bound + "Enable", bound + "Message")
)


def range_panel_values(value: Mapping[str, Any]) -> dict[str, Any]:
    values = {}
    for bound in ("min", "max"):
        side = value.get(bound)
        values[bound + "Enable"] = isinstance(side, Mapping)
        if isinstance(side, Mapping):
            if "value" in side:
                values[bound] = side["value"]
            if "message" in side:
                values[bound + "Message"] = side["message"]
    return values


def numeric_range_from_panel_values(values: Mapping[str, Any]) -> dict[str, Any]:
    """Convert panel leaf values into the compound numericRange value."""
    result = {}
    nested = values.get("numericRange")
    if nested is not None:
        if not isinstance(nested, Mapping):
            raise ValueError("numericRange 必须是对象。")
        result = {bound: dict(side) for bound, side in nested.items()}

    for bound in ("min", "max"):
        enable_key = bound + "Enable"
        message_key = bound + "Message"
        has_leaf = any(key in values for key in (enable_key, bound, message_key))
        if not has_leaf:
            continue
        enabled = values.get(enable_key, bound in values or message_key in values)
        if enabled is False:
            if bound in values or message_key in values or bound in result:
                raise ValueError(f"{bound}范围已关闭，不能同时提供边界值或提示。")
            continue
        side = result.get(bound, {})
        if not isinstance(side, Mapping):
            raise ValueError(f"{bound}范围必须是对象。")
        side = dict(side)
        if bound in values:
            if "value" in side and side["value"] != values[bound]:
                raise ValueError(f"{bound}范围存在冲突的明确值。")
            side["value"] = values[bound]
        if message_key in values:
            if "message" in side and side["message"] != values[message_key]:
                raise ValueError(f"{bound}范围存在冲突的提示内容。")
            side["message"] = values[message_key]
        result[bound] = side
    return result


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    props = node.get("props", {})
    if prop == "defaultValue":
        if "defaultValueConfig" not in props and "defaultValue" in props:
            return default_snapshot({**props, "defaultValueConfig": _inferred_default_mode(props["defaultValue"])})
        return default_snapshot(props)
    if prop == "numericRange":
        keys = ("minEnable", "min", "minMessage", "maxEnable", "max", "maxMessage")
        value = {bound: {"value": props[bound], **({"message": props[bound + "Message"]} if bound + "Message" in props else {})}
                 for bound in ("min", "max") if props.get(bound + "Enable") is True and bound in props}
        return {"exists": True, "value": value} if any(key in props for key in keys) else {"exists": False}
    return None


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "defaultValue":
        return {"exists": True, "value": {"mode": "undefined"}}
    return {"exists": True, "value": {}} if prop == "numericRange" else None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "defaultValue":
        validate_default(value, "number")
    elif prop == "numericRange":
        bound = {"type": "object", "properties": {"value": {"type": "number"}, "message": {"type": "string", "maxLength": 200}}, "required": ["value"], "additionalProperties": False}
        validate_schema(value, {"type": "object", "properties": {"min": bound, "max": bound}, "additionalProperties": False})
        if "min" in value and "max" in value and value["min"]["value"] > value["max"]["value"]:
            reject("INVALID_RANGE", "最小值不能大于最大值。")
    else:
        return False
    return True


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    props, value = node["props"], after.get("value")
    if prop == "defaultValue":
        return simulate_default(props, value)
    if prop == "numericRange":
        for bound in ("min", "max"):
            props[bound + "Enable"] = bound in value
            if bound in value:
                props[bound] = value[bound]["value"]
                if "message" in value[bound]:
                    props[bound + "Message"] = value[bound]["message"]
                else:
                    props.pop(bound + "Message", None)
            else:
                props.pop(bound, None)
                props.pop(bound + "Message", None)
        return ["成组更新最小值、最大值及提示；未指定的边界关闭并清理"]
    return None


def _inferred_default_mode(value: Any) -> str:
    if type(value) in (int, float) and math.isfinite(value):
        return "custom"
    if isinstance(value, dict) and (value.get("mode") == "formula" or any(key in value for key in ("formulaName", "formulaContent", "formulaContentShow"))):
        return "formula"
    if isinstance(value, str) and value.startswith("__FORMULA__") and value[len("__FORMULA__"):].strip():
        return "formula"
    if isinstance(value, list):
        if len(value) == 1 and isinstance(value[0], dict):
            return _inferred_default_mode(value[0])
        if len(value) == 2 and isinstance(value[0], str) and value[0].startswith("__FORMULA__"):
            return _inferred_default_mode(value[0])
    return "undefined"


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    range_properties = {"numericRange", "defaultValue", "min", "max", "minEnable", "maxEnable"}
    if prop not in range_properties:
        return
    for bound in ("min", "max"):
        if props.get(bound + "Enable") is True:
            validate_schema(props.get(bound), {"type": "number"})
    default = props.get("defaultValue")
    mode = props.get("defaultValueConfig", _inferred_default_mode(default))
    if mode == "custom":
        validate_schema(default, {"type": "number"})
        if any(props.get(bound + "Enable") is True and (default < props[bound] if bound == "min" else default > props[bound]) for bound in ("min", "max")):
            reject("INVALID_DEFAULT_RANGE", "默认数字超出配置范围。")


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "defaultValue":
        return ("numericRange", "minEnable", "min", "maxEnable", "max")
    if prop == "numericRange":
        return ("minEnable", "min", "maxEnable", "max")
    return ()
