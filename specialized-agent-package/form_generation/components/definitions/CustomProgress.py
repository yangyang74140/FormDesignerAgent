"""Progress metadata preserves numeric configuration and fixed runtime bounds."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import PropertyRule, number
from ..validation import reject

DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "进度条函数公式配置依赖函数和字段资料接口，当前暂缓，不能通过通用公式动作绕过。",
    "form.upsert_linkage": "进度条关联来源配置依赖真实表单及字段接口，当前暂缓，不能借通用联动动作手填来源或公式。",
}

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    "defaultValue": number(default=0, has_default=True, label="defaultValue", aliases=("默认值", "默认进度"), description="无独立面板setter；模板静态默认0，runtime收集显式有限数字；存储值不被偷偷夹紧，PC/移动显示时夹紧0–100，移动拖动提交整数。0为已填；clear/reset写0，不创建mode/value、不改运行时value。隐藏公式/默认模式需宿主先处理"),
    "functionFormula": PropertyRule(handler_required=True, label="函数公式", description="真实CustomFormulaSetter内联编辑公式，函数/字段资料需要接口；当前按约定暂缓，set/clear/unset/reset/copy全部拒绝。当前共享runtime可在注入formulaExecutor时执行，不能把旧移动文档无公式执行链当作当前源码事实"),
    "relatedField": PropertyRule(handler_required=True, label="选择关联表单字段", description="配置需要接口提供来源表单和字段资料，当前暂缓；数值回填时数组取首个数值不代表已授权配置。全部写操作拒绝，不接受手填ID/任意JSON；监控字段仅计算组件适用，不给进度条新增监控配置"),
}


def _deferred(prop: str) -> None:
    if prop in {"functionFormula", "relatedField"}:
        reject("PROGRESS_CONFIGURATION_DEFERRED", f"{PROPERTIES[prop].label}配置依赖接口，当前暂不支持通过Agent配置。")


def resolve(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    if prop == "defaultValue" and "defaultValue" not in node.get("props", {}):
        reject("MISSING_RESOLVED_PROPERTY", "历史进度条未存储静态默认值；模板0与运行时显示0不能代替当前默认来源，请宿主提供真实resolvedProperties。")
    return None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": 0} if prop == "defaultValue" else None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop == "defaultValue" and definition.get("handlerId") in {"modeled-default.v1", "text-default.v1", "select-default.v1", "numeric-range.v1"}:
        reject("MISSING_COMPOUND_HANDLER", "进度条静态默认值是独立数字，不能使用模式默认值或其他组件复合处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "defaultValue":
        props = node.get("props", {})
        if props.get("defaultValueConfig") in {"formula", "undefined"} or props.get("enableDefaultValue") is False or props.get("functionFormula"):
            reject("PROGRESS_DEFAULT_SHADOWED", "现有公式或默认模式会覆盖静态默认进度，需先由宿主处理；不能宣称默认进度配置已生效。", True)
