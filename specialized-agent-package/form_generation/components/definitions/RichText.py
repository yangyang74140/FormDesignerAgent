"""RichText panel configuration; HTML defaults stay separate from formula defaults."""
from __future__ import annotations

import re
from typing import Any, Mapping

from ..common import PropertyRule, boolean, enum, number, string
from ..validation import reject, validate_schema
from ._shared.safe_html import validate_static_html

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
RAW_PROPERTY_NAMES = ()
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required", "placeholder")
DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "富文本函数公式配置按当前约定暂缓，不能通过通用公式动作配置或改写。",
    "form.upsert_linkage": "富文本尚无已核验的独立联动处理器，不能通过通用联动配置暂缓公式或未登记数据来源。",
}
UNSUPPORTED_EXTENSION_ACTIONS = {
    "form.set_validation": "富文本只开放已登记属性校验，尚无已核验的独立校验处理器，不能通过通用动作配置额外规则。",
}

PROPERTIES = {
    "placeholder": string(default="请输入", has_default=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "defaultValue": string(default="", has_default=True, reset="", has_reset=True, handler_required=True,
                           aliases=('初始值',), label="默认值", description="直接存储安全子集的静态HTML字符串，不使用mode/value；仅接受已登记标签、属性、样式和URL协议，危险或未知内容整批拒绝，不清洗或改写原值。清空/reset为空串，空段落按真实setter归一为空。只配置默认内容，不改当前业务值，不请求文件或公式服务。函数公式及历史公式默认来源配置当前暂缓；图片上传由运行时独立处理，需要formId，不作为普通文字配置前提"),
    "contentHeight": number(0, default=300, has_default=True, aliases=('编辑区高度',), label="内容高度", description="有限数值>=0，单位px，默认300；面板不限制整数或额外上限。允许高度自撑时编辑区取消固定高度；不接受CSS字符串或任意样式"),
    "autoHeight": boolean(default=False, has_default=True, aliases=('高度随内容变化',), label="允许高度自撑", description="默认false；true使编辑区随内容撑高，不删除内容高度配置；clear/reset=false"),
    "autoFocus": boolean(default=False, has_default=True, aliases=('自动聚焦',), label="自动获取光标", description="默认false；仅编辑且未锁定时请求一次聚焦，移动浏览器可能限制；不改变权限"),
    "pasteConfig": enum(["original", "clean", "text"], default="original", has_default=True, aliases=('粘贴格式处理',), label="粘贴设置",
                        options=(("original", "保留源格式"), ("clean", "不保留格式"), ("text", "只粘贴文本")),
                        description="默认保留源格式；clean提取可见文本，text只取剪贴板纯文本。配置不重写已保存正文，不能当作HTML安全校验或脚本执行授权"),
    "enableLinkParser": boolean(default=True, has_default=True, label="识别链接", aliases=("解析超链接",), description="默认true；只读/查看时纯文本中的http/https地址转链接，已有HTML走独立展示处理，不改写存储内容"),
    "functionFormula": PropertyRule(label="函数公式", description="共享运行时扫描的隐藏公式来源，无富文本直接面板入口；公式资料与执行配置按当前约定暂缓，拒绝全部写操作，不接受字符串或任意JSON"),
}


def _deferred(prop: str) -> None:
    if prop == "functionFormula":
        reject("RICHTEXT_CONFIGURATION_DEFERRED", "函数公式配置依赖接口，当前暂不支持通过Agent配置。")


def _content(value: Any) -> str:
    validate_schema(value, {"type": "string"})
    if value.lstrip().startswith("__FORMULA__"):
        reject("RICHTEXT_CONFIGURATION_DEFERRED", "公式默认值配置依赖接口，当前暂不支持通过Agent配置。")
    validate_static_html(value)
    stripped = re.sub(r"<(p|div)><br\s*/?></\1>", "", value.strip(), flags=re.I)
    stripped = re.sub(r"<(p|div)>\s*</\1>", "", stripped, flags=re.I)
    return "" if not stripped.strip() else value


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return _content(value) if prop == "defaultValue" else value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    return _content(value) if prop == "defaultValue" else value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    return {"exists": True, "value": ""} if prop == "defaultValue" else None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop == "defaultValue" and definition.get("handlerId") in {
        "scalar.v1", "modeled-default.v1", "text-default.v1", "default-value.v1", "select-default.v1", "access.v1",
    }:
        reject("MISSING_COMPOUND_HANDLER", "富文本默认值需要静态HTML专用处理器，不能复用模式默认值或通用标量处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "defaultValue":
        _content(value)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop == "defaultValue":
        props = node.get("props", {})
        if props.get("defaultValueConfig") == "formula":
            reject("RICHTEXT_DEFAULT_SHADOWED", "历史公式默认值模式会覆盖静态富文本，请先由宿主处理兼容配置。", True)
        if props.get("defaultValue") and (props.get("defaultValueConfig") == "undefined" or props.get("enableDefaultValue") is False):
            reject("RICHTEXT_DEFAULT_SHADOWED", "历史默认值关闭标记会使Schema保存时删除非空富文本默认内容，请先由宿主处理兼容配置。", True)
