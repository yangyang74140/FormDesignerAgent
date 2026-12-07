"""CorrespondenceUnit static controls and atomic tree-level configuration."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, string
from ..validation import reject, validate_schema
from ._shared import organization
from ._shared.organization import COMMON_PROPERTY_NAMES, RAW_CREATE_PROPERTY_NAMES, dependencies, normalize_copy, validate_compound

DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "收发文单位的函数公式配置依赖函数和字段资料接口，当前暂缓，不能通过通用公式动作绕过。",
    "form.upsert_linkage": "收发文单位没有已核验的可写关联配置；真实默认单位来源依赖单位目录接口，当前暂缓，不能通过通用联动动作配置单位对象或远程来源。",
}

TREE_DEFAULT = {"mode": "system", "level": 2}
TREE_SCHEMA = {"type": "object", "properties": {
    "mode": {"type": "string", "enum": ["system", "custom"]},
    "level": {"type": "integer", "minimum": 0}}, "required": ["mode"], "additionalProperties": False}
PROPERTIES = {
    **{key: rule for key, rule in organization.PROPERTIES.items() if key not in {"allowClear", "relatedField"}},
    "placeholder": string(default="请输入", has_default=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "enableAdd": boolean(default=True, has_default=True, aliases=('允许新增',), label="开启新增",
        description="默认true；静态开关仅控制前台添加单位入口，clear为false、reset为true。运行时实际新增单位需要服务及权限，不由Agent执行；关闭不删除已存单位或当前业务值。移动端只在外部单位tab显示新增，群组新增仍未开放"),
    "multipleContentDisplay": organization.PROPERTIES["multipleContentDisplay"],
    "enableDefaultValue": boolean(default=False, has_default=True, handler_required=True, label="默认值",
        description="面板父级开关，关闭会同时清空defaultValue=[]；涉及真实默认单位对象，当前连同子配置全部写入按约定暂缓，不能通过clear/reset/unset/copy绕过；已有开关/对象保留"),
    "defaultValue": PropertyRule(handler_required=True, label="默认单位（默认值）", aliases=("默认单位列表",),
        description="面板子项原label为空格，父级默认值；真实单位ID数组，由TsCorrespondenceUnitSelect选择并通过batch-detail/history反显名称。配置需真实单位目录，全部写操作暂缓，不能手填ID或JSON；运行时业务value与默认配置分开"),
    "treeExpandLevelMode": PropertyRule(TREE_SCHEMA, default=TREE_DEFAULT, has_default=True, handler_required=True,
        aliases=('树形列表层级上限',), label="树形列表最大级数",
        description="原子配置{mode:system}或{mode:custom,level:非负整数}，成对写treeExpandLevelMode/treeExpandLevel；系统模式重置底层level=2，PC默认收起但可逐级展开不限制最大层级；自定义0仅根节点、其他整数限制最大可见层级。clear/reset恢复系统/2，unset拒绝；不需要组织目录即可设置。移动当前仅控制初始展开深度且可继续展开，不承诺与PC最大可见语义一致"),
    "enableDataHyperlink": boolean(default=True, has_default=True, aliases=('关联数据链接',), label="数据超链接",
        description="面板静态布尔配置，默认true；clear为false、reset为true，配置本身不需目录接口。当前PC/移动CorrespondenceUnit编辑和查看均未消费此键，允许按宿主授权保存配置但不能承诺已生成链接或打开真实单位资料"),
    "readOnlyDisplay": PropertyRule({"type": "boolean"}, default=True, has_default=True, aliases=('只读展示方式',), label="只读显示",
        options=COMMON_PROPERTIES["readOnlyDisplay"].options,
        description="本组件覆盖公共默认为true，显示文本；false显示输入框。PC编辑只读和独立查看均消费，历史缺键编辑回退input而查看回退text；移动面板隐藏且不消费PC双外观。只改展示，不设置权限；clear为false、reset为true"),
}


def canonical_property(prop: str) -> str | None:
    return "enableDefaultValue" if prop == "默认值" else None


def property_storage(prop: str) -> str | None:
    return "treeExpandLevelMode + treeExpandLevel" if prop == "treeExpandLevelMode" else None


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop != "treeExpandLevelMode":
        return None
    props = node.get("props", {})
    if "treeExpandLevelMode" not in props and "treeExpandLevel" not in props:
        return {"exists": False}
    return {"exists": True, "value": {semantic: deepcopy(props[key]) for semantic, key in (
        ("mode", "treeExpandLevelMode"), ("level", "treeExpandLevel")) if key in props}}


def resolve(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    if prop == "treeExpandLevelMode":
        props = node.get("props", {})
        if props.get("treeExpandLevelMode") == "custom":
            level = props.get("treeExpandLevel", 2)
            if type(level) is not int or level < 0:
                reject("MISSING_RESOLVED_PROPERTY", "历史自定义级数无有效非负整数，请由宿主提供真实resolvedProperties。")
            value = {"mode": "custom", "level": level}
        else:
            value = deepcopy(TREE_DEFAULT)
        return {"source": "local" if snapshot(node, prop)["exists"] else "default", "resolvedValue": value}
    if prop == "readOnlyDisplay" and "readOnlyDisplay" not in node.get("props", {}):
        reject("MISSING_RESOLVED_PROPERTY", "历史单位只读显示缺键时编辑/查看回退不同，模板默认true不能代替当前值，请由宿主提供真实resolvedProperties。")
    return organization.resolve(node, prop, context)


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    organization.deferred(prop)
    return value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    organization.deferred(prop)
    if prop == "treeExpandLevelMode":
        return {"exists": True, "value": deepcopy(TREE_DEFAULT)}
    return organization.clear(node, prop)


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    organization.validate_handler(prop, definition)
    if prop == "treeExpandLevelMode" and definition.get("handlerId") in {"scalar.v1", "access.v1", "modeled-default.v1", "select-default.v1", "option-patches.v1"}:
        reject("MISSING_COMPOUND_HANDLER", "树形列表最大级数需要成对写模式/级数的专用处理器，不能使用标量或默认值处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    organization.deferred(prop)
    if prop == "treeExpandLevelMode":
        validate_schema(value, TREE_SCHEMA)
        if value["mode"] == "custom" and "level" not in value:
            reject("TREE_LEVEL_REQUIRED", "自定义树形列表最大级数必须明确非负整数level。", True)
        if value["mode"] == "system" and "level" in value and value["level"] != 2:
            reject("INVALID_TREE_LEVEL", "系统模式会恢复level=2，不能夹带其他级数。")
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    organization.deferred(prop)
    if prop == "treeExpandLevelMode":
        if not after["exists"]:
            reject("UNSET_UNSUPPORTED", "树形列表模式与级数不可通用删键，请用clear/reset恢复系统。")
        value = after.get("value")
        validate(node, prop, value)
        node.setdefault("props", {}).update(treeExpandLevelMode=value["mode"], treeExpandLevel=2 if value["mode"] == "system" else value["level"])
        return ["成对更新树形模式与最大级数；系统恢复level=2，自定义0仅显示根节点；不修改单位ID、默认对象或当前值"]
    return organization.simulate(node, prop, after)


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "treeExpandLevelMode" and actual.get("exists") and after.get("exists"):
        value = deepcopy(after["value"])
        if value.get("mode") == "system":
            value["level"] = 2
        return actual.get("value") == value
    return actual == after


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    organization.validate_candidate(node, prop)
    if prop == "treeExpandLevelMode":
        validate(node, prop, snapshot(node, prop)["value"])
