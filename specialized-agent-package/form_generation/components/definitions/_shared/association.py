"""Shared local association configuration; source selection remains deferred."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from ...common import COMMON_PROPERTIES, PropertyRule, boolean, enum
from ...validation import reject, validate_schema

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
CONTENT_OPTIONS = (("wrap", "换行显示"), ("space", "空格分隔显示"))
DEFERRED_LABELS = {
    "associateProcess": "关联流程", "associateForm": "关联表单", "titleBar": "标题栏",
    "displayColumnConfig": "显示列设置", "sortConfig": "排序设置", "dataFilterConfig": "数据过滤",
    "relatedField": "选择关联表单字段", "defaultFolderWhenAdd": "新增时默认文件夹",
    "dataType": "数据类型", "optionType": "类型",
}
FORM_MODAL_DEFAULT = {"width": 1440, "widthUnit": "px", "height": 70, "heightUnit": "%"}
DATA_MODAL_DEFAULT = {"title": "", "width": 1000, "widthUnit": "px", "height": 560}
FORM_MODAL_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "width": {"type": "number", "minimum": 1}, "widthUnit": {"type": "string", "enum": ["px", "%"]},
        "height": {"type": "number", "minimum": 1}, "heightUnit": {"type": "string", "enum": ["px", "%"]},
    }, "required": ["width", "widthUnit", "height", "heightUnit"],
}
DATA_MODAL_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "title": {"type": "string"}, "width": {"type": "number", "minimum": 1},
        "widthUnit": {"type": "string", "enum": ["px", "%"]}, "height": {"type": "integer", "minimum": 1},
    }, "required": ["title", "width", "widthUnit", "height"],
}


def deferred_property(prop: str, detail: str = "") -> PropertyRule:
    label = DEFERRED_LABELS[prop]
    return PropertyRule(handler_required=True, label=label, description=f"{label}配置依赖接口提供真实来源及身份，当前暂不支持通过 Agent 配置；set/clear/unset/reset/copy 均拒绝，不能手填 ID 或任意对象绕过。{detail}知识说明与获授权的当前值查询分开。")


def properties(*, add_property: str = "enableCreate", add_default: bool = True, single_property: str = "multiple", saved_lock: bool = True) -> dict[str, PropertyRule]:
    single = single_property == "single"
    return {
        single_property: boolean(default=not single, has_default=True, saved_lock=saved_lock, label="开启单选", aliases=("单选模式", "多选模式"),
            options=((True, "开启"), (False, "关闭")) if single else ((False, "开启"), (True, "关闭")),
            description=("single=true开启单选，false关闭，默认false；无保存锁。" if single else "面板反向开关：multiple=false开启单选，true关闭，默认true；保存后锁定。") + "只改变后续选择方式，不截断业务值或既有默认项；已有多项默认值时须先清空再切为单选。"),
        "multipleContentDisplay": enum([key for key, _ in CONTENT_OPTIONS], default="space", has_default=True,
            aliases=('多选结果排版',), label="多选内容显示", options=CONTENT_OPTIONS, description="换行显示wrap／空格分隔显示space，默认space；仅最终多选模式可配置，切换单选保留此配置，不改写实际选中值。"),
        add_property: boolean(default=add_default, has_default=True, label="开启新增", aliases=("允许新增",),
            description="只配置新增入口显隐；不创建远程流程、表单、文档或数据。执行新增仍需运行时上下文、来源和服务权限；关闭不移除已有值。"),
        "enableDataHyperlink": boolean(default=True, has_default=True, aliases=('关联数据链接',), label="数据超链接",
            description="只配置关联内容的超链接入口，不改变字段权限，不发起浏览或鉴权；真正跳转需宿主运行时支持。"),
        "enableDefaultValue": boolean(default=False, has_default=True, handler_required=True, label="默认值", aliases=("启用默认值",),
            description="默认false；true仅启用已存在的默认资料，不选择新来源；false/clear/reset原子清空默认值及该组件派生缓存。需要专用处理器；配置已有开关不要求远程服务。"),
        "defaultValue": PropertyRule({"type": "array", "maxItems": 0, "items": {"type": "string"}}, default=[], has_default=True,
            handler_required=True, label="默认值内容（默认值）", aliases=("默认关联内容",),
            description="面板子项原标签为空白，父级默认值；选择非空流程实例、表单记录、文档或数据需接口，按约定暂缓。仅set空数组/clear/reset清空本地默认及派生缓存，不删除远程资料；copy不开放。当前值查询可按独立读取授权保留真实原结构。"),
    }


def canonical_property(prop: str) -> str | None:
    return "enableDefaultValue" if prop == "默认值" else None


def deferred(prop: str) -> None:
    if prop in DEFERRED_LABELS:
        reject("ASSOCIATION_CONFIGURATION_DEFERRED", f"{DEFERRED_LABELS[prop]}配置依赖接口，当前暂不支持通过 Agent 配置；清空、删除、重置和复制也不能绕过暂缓范围。")


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    deferred(prop)
    if prop == "defaultValue":
        return {"exists": True, "value": []}
    if prop in {"modalProps", "meetingStartTime", "meetingEndTime"}:
        return {"exists": False}
    return None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    deferred(prop)
    if prop == "modalProps":
        schema = FORM_MODAL_SCHEMA if node["componentName"] == "AssociateForm" else DATA_MODAL_SCHEMA
        validate_schema(value, schema)
        value = deepcopy(value)
        dimensions = ("width", "height") if node["componentName"] == "AssociateForm" else ("height",)
        for key in dimensions:
            if value.get(f"{key}Unit", "px") == "px":
                value[key] = int(value[key])
        return value
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    deferred(prop)
    if prop == "defaultValue":
        reject("ASSOCIATION_DEFAULT_DEFERRED", "复制默认关联内容需要真实远程资料，当前暂不支持通过 Agent 配置。")
    if prop == "modalProps":
        component = "AssociateForm" if isinstance(value, dict) and "heightUnit" in value else "AssociateData"
        return normalize_set({"componentName": component}, prop, value)
    return value


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    deferred(prop)
    if prop in {"modalProps", "enableDefaultValue", "defaultValue", "meetingRoomUsage", "meetingStartTime", "meetingEndTime"}:
        if definition.get("handlerId") in {"scalar.v1", "access.v1", "default-value.v1", "text-default.v1", "select-default.v1", "option-patches.v1", "temporal-format.v1", "temporal-bound.v1", "numeric-range.v1"}:
            reject("MISSING_COMPOUND_HANDLER", "关联组件的弹框、默认值或会议配置需要专用处理器，不能使用通用标量或其他组件处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    deferred(prop)
    if prop == "defaultValue" and value != []:
        reject("ASSOCIATION_DEFAULT_DEFERRED", "非空默认关联内容需接口资料，当前暂不支持通过 Agent 配置；不能手填 ID 或资料对象。")
    if prop == "modalProps":
        schema = FORM_MODAL_SCHEMA if node["componentName"] == "AssociateForm" else DATA_MODAL_SCHEMA
        validate_schema(value, schema)
        if node["componentName"] == "AssociateForm":
            for key in ("width", "height"):
                if value[f"{key}Unit"] == "%" and value[key] > 100:
                    reject("INVALID_VALUE", "关联表单弹窗百分比尺寸范围为1至100。")
                if value[f"{key}Unit"] == "px" and value[key] != int(value[key]):
                    reject("INVALID_VALUE", "关联表单弹窗像素尺寸必须归一为整数。")
        return True
    return False


def _clear_default(node: dict[str, Any], *, disable: bool = False) -> None:
    props = node.setdefault("props", {})
    if props.get("defaultValueConfig") == "formula" or props.get("functionFormula"):
        reject("ASSOCIATION_FORMULA_DEFERRED", "已有默认值公式配置依赖接口，当前暂不支持改写或清空公式。")
    if node["componentName"] in {"AssociateForm", "AssociateProcess"}:
        props["defaultValueConfig"] = "undefined"
        if disable or node["componentName"] == "AssociateForm" and props.get("multiple") is not True:
            props.pop("defaultValue", None)
        else:
            props["defaultValue"] = []
        if node["componentName"] == "AssociateProcess":
            if disable:
                props.pop("defaultValueRows", None)
            else:
                props["defaultValueRows"] = []
    else:
        props["defaultValue"] = []


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "defaultValue" and node["componentName"] in {"AssociateForm", "AssociateProcess"}:
        props = node.get("props", {})
        keys = ("defaultValue", "defaultValueConfig", "defaultValueRows") if node["componentName"] == "AssociateProcess" else ("defaultValue", "defaultValueConfig")
        values = {key: deepcopy(props[key]) for key in keys if key in props}
        return {"exists": bool(values), **({"value": values} if values else {})}
    return None


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    deferred(prop)
    props = node.setdefault("props", {})
    if prop in {"multiple", "single", "meetingRoomUsage"} and not after.get("exists"):
        reject("UNSET_UNSUPPORTED", "选择模式与会议开关不能通过删除局部键更改，须使用显式布尔值。")
    if prop in {"meetingStartTime", "meetingEndTime"}:
        value = after.get("value") if after.get("exists") else None
        if props.get(prop) and props[prop] != value:
            reject("ASSOCIATION_CROSS_NODE_REQUIRED", "解绑或切换会议日期需跨节点同步必填，当前缺少跨节点授权协议；请先由宿主处理旧绑定。")
    if prop in {"defaultValue", "enableDefaultValue"}:
        if not after.get("exists"):
            reject("UNSET_UNSUPPORTED", "默认值配置必须经专用清空，不能通用删键。")
        value = after.get("value")
        if prop == "defaultValue":
            if value != []:
                reject("ASSOCIATION_DEFAULT_DEFERRED", "非空默认关联内容依赖接口，当前暂不支持通过 Agent 配置。")
            _clear_default(node)
            return ["原子清空默认关联内容及派生缓存，保留默认值开关和运行时业务值；不删除远程资料"]
        if type(value) is not bool:
            reject("INVALID_VALUE", "默认值开关必须为布尔值。")
        props[prop] = value
        if not value:
            _clear_default(node, disable=True)
            return ["关闭默认值并原子清空默认内容及派生缓存；不删除远程资料或业务值"]
        return ["仅启用已有默认配置，不选择或构造新的远程资料"]
    if prop == "modalProps":
        if after.get("exists"):
            props[prop] = deepcopy(after["value"])
        else:
            props.pop(prop, None)
        return ["仅更新本地弹框显示配置；清除后按运行时回退，不打开或创建远程内容"]
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    deferred(prop)
    props = node.get("props", {})
    if prop == "multipleContentDisplay":
        single = props.get("single", props.get("multiple") is False) is True if node["componentName"] == "AssociateDocument" else props.get("multiple") is not True
        if single:
            reject("PROPERTY_CONDITION_UNMET", "多选内容显示需要最终为多选模式。", True)
    if prop in {"multiple", "single", "enableDefaultValue"}:
        single = props.get("single") is True if node["componentName"] == "AssociateDocument" else props.get("multiple") is False
        default = props.get("defaultValue")
        if single and isinstance(default, list) and len(default) > 1:
            reject("ASSOCIATION_DEFAULT_CLEAR_REQUIRED", "切换单选前须先清空多项默认值；不自动截断或迁移远程记录。", True)
        if single and isinstance(props.get("defaultValueRows"), list) and len(props["defaultValueRows"]) > 1:
            reject("ASSOCIATION_DEFAULT_CLEAR_REQUIRED", "单选不能保留多项流程默认记录，请先清空默认值。", True)
        if prop == "enableDefaultValue" and props.get("enableDefaultValue") is True and (props.get("defaultValueConfig") == "formula" or props.get("functionFormula")):
            reject("ASSOCIATION_FORMULA_DEFERRED", "默认值公式依赖接口，当前暂不支持配置或启用。")


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "multipleContentDisplay":
        return ("multiple", "single")
    if prop == "modalProps":
        return ("enableCreate",)
    if prop in {"multiple", "single", "enableDefaultValue"}:
        return ("defaultValue", "enableDefaultValue") if prop != "enableDefaultValue" else ()
    return ()


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "defaultValue" and after == {"exists": True, "value": []}:
        value = actual.get("value")
        return not actual.get("exists") or value == [] or isinstance(value, dict) and value.get("defaultValueConfig") == "undefined" and value.get("defaultValue", []) == [] and value.get("defaultValueRows", []) == []
    return actual == after
