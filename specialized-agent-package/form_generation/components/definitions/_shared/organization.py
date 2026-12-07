"""Shared static organization-picker rules; directory configurations stay deferred."""
from __future__ import annotations

import json
from typing import Any, Mapping

from ...common import PropertyRule, boolean, enum
from ...validation import reject

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required", "placeholder")
CONTENT_OPTIONS = (("wrap", "换行显示"), ("space", "空格分隔显示"))
DEFERRED = frozenset({"defaultValue", "defaultValueSetting", "enableDefaultValue", "personScope",
                      "departmentSelectRange", "relatedField", "functionFormula"})
PROPERTIES = {
    "multiple": boolean(default=True, has_default=True, saved_lock=True, aliases=('单选模式', '多选模式'), label="开启单选",
        options=((False, "开启单选"), (True, "关闭单选（多选）")),
        description="面板反向开关：开启单选写multiple=false，关闭写true；模板默认true。保存后锁定；clear不支持，reset恢复多选。人员/部门历史缺键按单选，收发文单位缺键按多选。仅改配置，不改业务ID数组；切到单选若会裁掉已有多项值或多对象默认配置，先明确处理原值，不能静默截断或重选真实对象"),
    "multipleContentDisplay": enum([value for value, _ in CONTENT_OPTIONS], default="space", has_default=True,
        aliases=('多选结果排版',), label="多选内容显示", options=CONTENT_OPTIONS,
        description="换行显示=wrap、空格分隔显示=space；仅最终多选模式配置。PC编辑/只读/查看及移动独立标签展示消费；不改变ID数组或实际对象名称。模板默认space，reset恢复space，clear不支持；人员历史缺键PC编辑回退wrap，与新模板默认分开"),
    "allowClear": boolean(default=False, has_default=True, label="清除按钮", aliases=("允许清除",),
        description="默认false；控制PC人员/部门编辑选择框的清除入口，clear/reset关闭；不清空默认对象或当前业务值。移动选择页仍有自身清理交互，不消费PC入口开关"),
    "relatedField": PropertyRule(handler_required=True, label="选择关联表单字段",
        description="配置需要真实来源表单/字段接口与绑定同步，当前按约定暂缓；set/clear/unset/reset/copy全部拒绝，不能手填ID或JSON绕过；当前值查询另需真实读取授权"),
    "functionFormula": PropertyRule(handler_required=True, label="functionFormula",
        description="无本组件直接面板项；共享runtime扫描functionFormula和formula默认模式。函数资料与配置依赖接口，当前暂缓所有写入；monitoredFields/monitoredType仅计算组件消费，对本组不适用"),
}


def deferred(prop: str) -> None:
    if prop in DEFERRED:
        reject("ORGANIZATION_CONFIGURATION_DEFERRED", "该默认值、对象范围、关联或公式配置依赖接口，当前暂不支持通过Agent配置；set/clear/unset/reset/copy均不开放，不能手填ID或JSON绕过。")


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    deferred(prop)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    deferred(prop)
    return value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    deferred(prop)
    if prop in {"multiple", "multipleContentDisplay"}:
        reject("CLEAR_UNSUPPORTED", "单多选和多选显示方式没有清空语义，请使用明确set或reset。")
    return None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    deferred(prop)


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    deferred(prop)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    deferred(prop)
    if prop in {"multiple", "multipleContentDisplay"} and not after["exists"]:
        reject("UNSET_UNSUPPORTED", "单多选和多选显示方式不能通过删除底层键改变历史回退。")
    return None


def multiple(node: Mapping[str, Any]) -> bool:
    props = node.get("props", {})
    return props.get("multiple") is not False if node.get("componentName") == "CorrespondenceUnit" else props.get("multiple") is True


def resolve(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    props = node.get("props", {})
    if prop == "multiple" and "multiple" not in props:
        return {"source": "default", "resolvedValue": multiple(node)}
    if prop == "multipleContentDisplay" and "multipleContentDisplay" not in props and node.get("componentName") == "PersonSelect":
        reject("MISSING_RESOLVED_PROPERTY", "历史人员多选显示缺键时PC编辑与查看回退不同，请由宿主提供真实resolvedProperties。")
    return None


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop != "multiple" or value is not False:
        return
    before = next(item for item in original if item["id"] == node["id"])
    if not multiple(before):
        return
    props = before.get("props", {})
    for configured in (props.get("defaultValue"), props.get("defaultValueSetting"), before.get("value")):
        if isinstance(configured, dict):
            if isinstance(configured.get("list"), list) and len(configured["list"]) > 1:
                reject("ORGANIZATION_SINGLE_VALUE_CONFLICT", "切换单选可能截断多对象默认值；默认对象配置依赖接口，当前暂缓，请先由宿主明确处理。", True)
        elif isinstance(configured, list) and len(configured) > 1:
            reject("ORGANIZATION_SINGLE_VALUE_CONFLICT", "切换单选会隐藏或截断已有多项值，请先由宿主明确处理原值；Agent不会自动保留首项。", True)
        elif isinstance(configured, str) and node.get("componentName") == "DepartmentSelect" and configured.strip().startswith("["):
            try:
                values = json.loads(configured)
            except (ValueError, TypeError):
                continue
            if isinstance(values, list) and len(values) > 1:
                reject("ORGANIZATION_SINGLE_VALUE_CONFLICT", "历史部门值为多项JSON数组，切换单选会截断；请先由宿主明确处理原值。", True)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "multipleContentDisplay" and not multiple(node):
        reject("PROPERTY_CONDITION_UNMET", "多选内容显示需要最终multiple=true；可同批先关闭单选后配置。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    return ("multiple",) if prop == "multipleContentDisplay" else ()
