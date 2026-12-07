"""Switch configuration from the field panel and PC/mobile consumers."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, enum, string
from ..validation import reject, validate_schema

COMMON_PROPERTY_NAMES = tuple(name for name in COMMON_PROPERTIES if name not in {"required", "requiredMessage"})
PROPERTIES = {
    "type": enum(["button", "checkbox"], default="button", has_default=True, aliases=('开关样式',), label="开关类型", options=(("button", "按钮开关"), ("checkbox", "复选框")), description="默认按钮开关；PC支持按钮与复选框，移动端两种配置均适配为开关，不会变成复选框；不改变布尔值"),
    "defaultValue": boolean(default=False, has_default=True, reset=False, has_reset=True, label="默认开启", aliases=("默认值",), description="直接布尔值，默认false，不使用mode/value；clear/reset关闭默认，保留实际业务值，unset不支持。运行时兼容历史字符串和数字不授予写入这些类型。面板明确排除必填及必填提示；隐藏函数公式配置依赖接口，当前暂缓，不能以默认值写入表达式；monitoredFields/monitoredType仅适用于计算组件，不给开关新增监控配置"),
    "checkedChildren": string(default="", has_default=True, aliases=('开状态文案',), label="开启代称", description="默认空串；PC按钮开启时显示，PC复选框不消费代称；移动编辑旁文案；主表查看为空时回退“是”，不将回退文字写回配置"),
    "unCheckedChildren": string(default="", has_default=True, label="关闭代称", aliases=("关闭状态文字",), description="注意Schema大小写unCheckedChildren；默认空串，主表查看为空时回退“否”；子表锁定时隐藏代称，不改变实际业务值"),
    "relatedField": PropertyRule(handler_required=True, label="选择关联表单字段", description="配置本身需要远程表单/字段资料，当前暂缓Agent配置；不接受手填字段ID、任意JSON或公式；知识说明不要求当前值读取授权"),
}


def _deferred(prop: str) -> None:
    if prop == "relatedField":
        reject("SWITCH_CONFIGURATION_DEFERRED", "选择关联表单字段配置依赖接口，当前暂不支持通过Agent配置。")


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": False} if prop == "defaultValue" else None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop == "defaultValue" and definition.get("handlerId") in {"modeled-default.v1", "select-default.v1", "option-patches.v1", "temporal-bound.v1", "text-default.v1"}:
        reject("MISSING_COMPOUND_HANDLER", "开关默认开启是布尔标量，不能复用模式默认值或选项处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop != "defaultValue":
        return
    props = node.get("props", {})
    validate_schema(props.get("defaultValue"), {"type": "boolean"})
    if props.get("defaultValueConfig") in ("undefined", "formula") or props.get("enableDefaultValue") is False:
        reject("SWITCH_DEFAULT_SHADOWED", "历史默认值模式会移除或覆盖默认开启，请先由宿主处理兼容配置。", True)
