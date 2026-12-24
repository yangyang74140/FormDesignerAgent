"""Shared property definitions and paired scalar-default behavior."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Mapping

from .validation import reject, validate_schema

ACCESS = {"required": "required", "edit": "editable", "display": "visible", "disableManualEdit": "forbidManualInput"}
ACCESS_DEFAULTS = {"required": False, "editable": True, "visible": True, "forbidManualInput": False}
ALIASES = {
    "extra": "description", "描述": "description", "描述信息": "description",
    "extraType": "descriptionDisplay", "hideTitle": "titleHidden", "textAlign": "titleAlign",
    "labelPosition": "titlePosition", "标题": "label", "字段标题": "label",
    "必填": "required", "必添": "required", "requried": "required", "requied": "required",
    "占位提示": "placeholder", "占位符": "placeholder", "默认值": "defaultValue",
    "隐藏标题": "titleHidden", "标题对齐": "titleAlign", "标题位置": "titlePosition", "尺寸": "size",
    "可编辑": "edit", "显示": "display", "禁止手工编辑": "disableManualEdit",
    "数据库字段名称": "name",
}
STORAGE = {"description": "extra", "descriptionDisplay": "extraType", "titleHidden": "hideTitle", "titleAlign": "textAlign", "titlePosition": "labelPosition"}


@dataclass(frozen=True)
class PropertyRule:
    schema: Mapping[str, Any] | None = None
    default: Any = None
    has_default: bool = False
    reset: Any = None
    has_reset: bool = False
    prerequisite: str | None = None
    saved_lock: bool = False
    handler_required: bool = False
    unvalidated_operations: tuple[str, ...] = ()
    label: str | None = None
    aliases: tuple[str, ...] = ()
    options: tuple[tuple[Any, str], ...] = ()
    description: str = ""
    value_format: Mapping[str, Any] | None = None
    editable_after_save: bool = False
    display_options: tuple[tuple[Any, str], ...] = ()
    default_content_schema: Mapping[str, Any] | None = None


def boolean(**kwargs: Any) -> PropertyRule:
    return PropertyRule({"type": "boolean"}, **kwargs)


def number(minimum: Any = None, maximum: Any = None, **kwargs: Any) -> PropertyRule:
    return PropertyRule({"type": "number", **({"minimum": minimum} if minimum is not None else {}), **({"maximum": maximum} if maximum is not None else {})}, **kwargs)


def string(**kwargs: Any) -> PropertyRule:
    return PropertyRule({"type": "string"}, **kwargs)


def enum(values: list[str], **kwargs: Any) -> PropertyRule:
    return PropertyRule({"type": "string", "enum": values}, **kwargs)


COMMON_PROPERTIES = {
    "label": PropertyRule({"type": "string", "maxLength": 50, "minLength": 1}, aliases=('字段名称',), label="字段标题", description="字段显示名称，不能清空；reset 需要宿主明确默认值"),
    "enableCustomTitle": boolean(default=False, has_default=True, label="自定义标题", aliases=("开启自定义标题",), description="关闭保留自定义标题文字；开启且文字非空时作为显示标题"),
    "customTitle": PropertyRule({"type": "string", "maxLength": 50, "minLength": 0}, prerequisite="enableCustomTitle", default="", has_default=True, reset="", has_reset=True, description='填写用户指定的标题文字，最多 50 字符。自定义标题要生效，最终须开启自定义标题。', label="自定义标题文字", aliases=("自定义标题内容",)),
    "description": PropertyRule({"type": "string", "maxLength": 200}, default="", has_default=True, reset="", has_reset=True, description='保存用户指定的描述文本，最多 200 字符。描述如何呈现由描述显示方式控制。', label="描述信息", aliases=("描述", "说明")),
    "descriptionDisplay": enum(["text", "icon"], default="icon", has_default=True, aliases=('说明展示方式',), label="描述显示方式", options=(("text", "平铺"), ("icon", "问号")), description="可设置为平铺或问号；不因表单级 extraType、字段保存或入库状态限制配置，不要求修改全局设置；实际显示与当前值来源仍以宿主真实上下文为准"),
    "required": boolean(aliases=('必填项', '不能为空'), label="必填", description="权限默认 false；开启同时开启显示和编辑"),
    "requiredMessage": PropertyRule({"type": "string", "maxLength": 200}, prerequisite="required", default="", has_default=True, reset="", has_reset=True, label="提示内容（必填）", aliases=("提示内容", "必填提示内容", "必填提示"), description="父级为必填；非空提示依赖最终必填开启，清空或重置为空串不要求开启"),
    "edit": boolean(aliases=('允许编辑',), label="编辑", description="权限默认 true；开启同时开启显示，关闭同时关闭必填和禁止手工编辑，不等于禁用"),
    "display": boolean(aliases=('字段显隐',), label="显示", description="权限默认 true；关闭同时关闭编辑、必填和禁止手工编辑"),
    "disableManualEdit": boolean(aliases=('禁止手动录入',), label="禁止手工编辑", description="权限默认 false；开启同时开启显示和编辑，不等于禁用"),
    "titleHidden": boolean(default=False, has_default=True, aliases=('标题显隐',), label="隐藏标题", description="仅 Flow；隐藏字段标题，不隐藏字段本身"),
    "readOnlyDisplay": boolean(default=False, has_default=True, aliases=('只读展示方式',), label="只读显示", options=((False, "显示输入框"), (True, "显示文本")), description="仅改变只读态展示形式，默认 false，不改变编辑权限"),
    "titleAlign": enum(["left", "right"], aliases=('标题对齐方式',), label="文字对齐方式", options=(("left", "左对齐"), ("right", "右对齐")), description="控制字段标题；未设置时继承表单，unset/reset 恢复继承，最终回退 left"),
    "titlePosition": enum(["top", "left"], aliases=('标题摆放位置',), label="字段标题位置", options=(("top", "上下"), ("left", "左右")), description="未设置时继承表单，unset/reset 恢复继承，最终回退 left"),
    "size": enum(["small", "medium", "large"], default="medium", has_default=True, aliases=('控件尺寸',), description='小、默认（中）、大分别使用 small、medium、large。', label="组件尺寸", options=(("medium", "默认"), ("large", "大"), ("small", "小"))),
    "relatedField": PropertyRule(handler_required=True, label="选择关联表单字段", description="配置需要接口提供来源表单和字段资料，当前按约定暂缓 Agent 配置；已有条件处理仍需专用宿主处理器、远程元数据及绑定同步，不表示接口已接入"),
}


def default_snapshot(props: Mapping[str, Any]) -> dict[str, Any]:
    if "defaultValueConfig" not in props and "defaultValue" not in props:
        return {"exists": False}
    mode = props.get("defaultValueConfig", "custom" if "defaultValue" in props else "undefined")
    value = {"mode": mode}
    if mode in ("custom", "formula") and "defaultValue" in props:
        value["value"] = deepcopy(props["defaultValue"])
    return {"exists": True, "value": value}


def validate_default(value: Any, value_type: str, system_mode: str | None = None) -> None:
    if not isinstance(value, dict) or set(value) - {"mode", "value"}:
        reject("INVALID_DEFAULT", "默认值必须包含受控 mode/value。")
    mode = value.get("mode")
    modes = {"undefined", "custom"} | ({system_mode} if system_mode else set())
    if mode not in modes or (mode == "custom") != ("value" in value):
        reject("UNSUPPORTED_DEFAULT_MODE", "默认值模式无效；公式执行未注册。")
    if mode == "custom":
        validate_schema(value["value"], {"type": value_type})


def simulate_default(props: dict[str, Any], value: Any) -> list[str]:
    props["defaultValueConfig"] = value["mode"]
    if value["mode"] == "custom":
        props["defaultValue"] = deepcopy(value["value"])
    else:
        props.pop("defaultValue", None)
    return ["成对更新默认值模式和内容；非静态模式删除静态值"]
