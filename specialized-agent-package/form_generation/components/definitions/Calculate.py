"""Calculate display settings never configure or execute monitored formulas."""
from __future__ import annotations

from typing import Any, Mapping

from ..common import PropertyRule, boolean, enum
from ..validation import reject

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "display", "titleHidden", "titleAlign", "titlePosition", "size",
)
RAW_PROPERTY_NAMES = ()
RAW_CREATE_PROPERTY_NAMES = ("label", "name")
DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "运算组件监控字段和函数公式配置按当前约定暂缓，不能通过通用公式动作配置或改写。",
    "form.upsert_linkage": "运算组件监控字段和函数公式配置按当前约定暂缓，不能通过通用联动配置公式或未登记数据来源。",
}
UNSUPPORTED_EXTENSION_ACTIONS = {
    "form.set_validation": "运算组件面板排除必填等人工校验入口，尚无已核验的独立校验处理器，不能通过通用动作配置额外规则。",
}

PROPERTIES = {
    "precision": PropertyRule({"type": "integer", "minimum": 0, "maximum": 15}, default=0, has_default=True,
                              label="小数位数", aliases=("精度",), options=tuple((value, str(value)) for value in range(16)),
                              description="面板SelectSetter提供整数0–15，默认0；未声明保存锁。仅普通数字结果显示精度，不修改业务值；函数公式结果原样展示，日期结果不做数字格式化"),
    "showAmountInUppercase": boolean(default=False, has_default=True, aliases=('显示大写金额',), label="金额大写", description="默认false；仅普通有限数字结果有效，函数公式结果与日期结果忽略此展示配置"),
    "amountInUppercase": enum(["inner", "outer"], default="outer", has_default=True, prerequisite="showAmountInUppercase",
                             aliases=('大写金额位置',), label="大写显示位置", options=(("inner", "输入框内"), ("outer", "输入框外")),
                             description="金额大写开启时显示，默认outer；与数字组件的面板名称不同，不更改结果值"),
    "amountInUppercaseInnerMode": enum(["uppercaseOnly", "numberAndUppercase"], default="numberAndUppercase", has_default=True,
                                      prerequisite="showAmountInUppercase", aliases=('输入框内大写显示方式',), label="大写在输入框内时",
                                      options=(("uppercaseOnly", "仅展示大写"), ("numberAndUppercase", "同时展示数字和大写")),
                                      description="同时依赖金额大写开启与最终大写显示位置为inner；默认numberAndUppercase。仅展示策略，不执行金额转换服务"),
    "thousandsSeparator": boolean(default=False, has_default=True, label="千分位", aliases=("千位分隔符", "千分位分隔符"),
                                  description="默认false；仅普通数字结果的显示分隔符，不改变存储或提交值；PC查看Renderer原样展示，移动查看保留格式化"),
    "monitoredType": PropertyRule({"type": "string", "enum": ["number", "date"]}, default="number", has_default=True,
                                  label="监控类型", options=(("number", "数字"), ("date", "日期")),
                                  description="真实面板切换类型会清理monitoredFields并保留functionFormula；监控配置按用户当前约定整体暂缓，拒绝包括clear/reset/copy的全部写入，避免经类型切换绕过"),
    "monitoredFields": PropertyRule(label="监控字段", description="真实setter从当前Schema收集数字/日期/子表字段并生成表达式；按用户明确约定暂缓监控字段配置（本地选择并非都依赖接口），拒绝所有写入和手填表达式/任意JSON；当前值读取仍需宿主授权"),
    "functionFormula": PropertyRule(label="函数公式", description="通过PublicFormulaSelector选择公共函数公式，依赖公式目录/详情接口；当前暂缓全部写入，不接受手填公式字符串、猜ID或任意JSON；运行时执行需独立上下文与执行器，不作为静态展示项配置前提"),
}
_DEFERRED = {"monitoredType": "监控类型", "monitoredFields": "监控字段", "functionFormula": "函数公式"}


def _deferred(prop: str) -> None:
    if prop in _DEFERRED:
        reason = "依赖接口" if prop == "functionFormula" else "属于当前约定暂缓的监控配置"
        reject("CALCULATE_CONFIGURATION_DEFERRED", f"{_DEFERRED[prop]}{reason}，当前暂不支持通过Agent配置。")


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    return value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "amountInUppercaseInnerMode" and node.get("props", {}).get("amountInUppercase", "outer") != "inner":
        reject("PROPERTY_CONDITION_UNMET", "大写在输入框内时配置需要最终大写显示位置为输入框内。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    return ("amountInUppercase",) if prop == "amountInUppercaseInnerMode" else ()
