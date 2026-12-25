"""Attachment configuration from Upload metadata, setters and runtime consumers."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import math
import re
from typing import Any, Mapping

from ..common import COMMON_PROPERTIES, PropertyRule, boolean, enum, number, string
from ..validation import reject, validate_schema

UPLOAD_FORMATS = (
    ("all", "全部"), ("document", "文档类"), ("image", "图片类"),
    ("video", "视频类"), ("audio", "音频类"), ("compressed", "压缩包"), ("custom", "自定义"),
)
UPLOAD_SIZES = tuple((value, f"{value}MB") for value in ("1", "5", "10", "20", "50", "100")) + (("custom", "自定义"),)
DISPLAY_ACTIONS = (
    ("sort", "排序"), ("batchDownload", "批量下载"), ("download", "下载"),
    ("preview", "预览"), ("edit", "编辑"), ("rename", "重命名"), ("delete", "删除"),
)
DISPLAY_FIELDS = (("uploader", "附件上传人"), ("uploadTime", "上传时间"), ("fileSize", "附件大小"))
DISPLAY_DEFAULT = {"hiddenActions": [], "visibleFields": ["uploader", "uploadTime", "fileSize"], "showAttachmentTip": True}
_UPLOAD_TYPE_ALIASES = {
    "pdf": (".pdf",), "application/pdf": (".pdf",),
    "doc": (".doc",), "application/msword": (".doc",),
    "docx": (".docx",), "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (".docx",),
    "xls": (".xls",), "application/vnd.ms-excel": (".xls",),
    "xlsx": (".xlsx",), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (".xlsx",),
    "ppt": (".ppt",), "application/vnd.ms-powerpoint": (".ppt",),
    "pptx": (".pptx",), "application/vnd.openxmlformats-officedocument.presentationml.presentation": (".pptx",),
    "txt": (".txt",), "text/plain": (".txt",),
    "csv": (".csv",), "text/csv": (".csv",),
    "zip": (".zip",), "application/zip": (".zip",),
    "rar": (".rar",), "application/vnd.rar": (".rar",),
    "7z": (".7z",), "application/x-7z-compressed": (".7z",),
    "jpg": (".jpg",), "jpeg": (".jpeg",), "image/jpeg": (".jpg",),
    "png": (".png",), "image/png": (".png",),
    "gif": (".gif",), "image/gif": (".gif",),
    "webp": (".webp",), "image/webp": (".webp",),
    "mp4": (".mp4",), "video/mp4": (".mp4",),
    "mp3": (".mp3",), "audio/mpeg": (".mp3",),
}
DISPLAY_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "hiddenActions": {"type": "array", "items": {"type": "string", "enum": [key for key, _ in DISPLAY_ACTIONS]}, "uniqueItems": True, "maxItems": 7},
        "visibleFields": {"type": "array", "items": {"type": "string", "enum": [key for key, _ in DISPLAY_FIELDS]}, "uniqueItems": True, "maxItems": 3},
        "showAttachmentTip": {"type": "boolean"},
    },
    "required": ["hiddenActions", "visibleFields", "showAttachmentTip"],
}

RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    "relatedField": replace(COMMON_PROPERTIES["relatedField"], description="选择关联表单字段配置需要接口提供来源表单和字段资料并同步关联，当前按约定暂缓，附件模块明确拒绝配置；知识说明不授予读取或写入权限"),
    "uploadType": enum(["click", "drag"], default="click", has_default=True, label="上传类型", options=(("click", "点击"), ("drag", "拖拽")), aliases=("上传方式", "附件上传方式"), description="默认点击；PC 中「点击上传／用按钮上传」设为 click，「拖拽上传／拖放上传」设为 drag；移动端两种配置均适配为点击来源菜单，不提供拖拽上传"),
    "buttonText": string(default="上传附件", has_default=True, label="按钮内容", aliases=("上传按钮文字", "按钮文案", "上传按钮文案"), description="默认上传附件；修改按钮文案时将用户指定的新文字原样作为字符串；空字符串或仅空白在 Renderer 回退上传附件；仅点击入口消费，拖拽入口文案固定"),
    "uploadDirectory": PropertyRule(handler_required=True, label="上传目录", description="固定目录由目录树接口 getMoveTreeList 选择，Schema 存目录 ID；配置本身依赖接口，当前暂不支持通过 Agent 配置。未配置目录会阻止真实上传，但不阻止格式、大小、数量等普通配置；不能手填猜测 ID 或传目录树对象"),
    "uploadFormat": enum([key for key, _ in UPLOAD_FORMATS], default="all", has_default=True, label="上传格式", options=UPLOAD_FORMATS, aliases=("文件类型限制", "允许上传的文件类型"), description="默认全部；预置文档、图片、视频、音频、压缩包由共享运行时映射扩展名；仅允许 Word 文件时应同批设置 uploadFormat='custom' 和 customAllowedTypes='.doc,.docx'，不要用涵盖更多类型的 document；明确指定扩展名时保留用户范围；自定义依赖最终 customAllowedTypes 非空扩展名列表，切换预置保留隐藏的自定义格式"),
    "customAllowedTypes": string(default="", has_default=True, label="自定义格式", aliases=("允许的扩展名", "允许的文件后缀"), description="上传格式为自定义时显示；用带点扩展名字符串表达明确指定的后缀，例如「仅允许 PDF」用 .pdf；要求限制立即生效时，范围同时包含 uploadFormat，必要时同批设为 custom。支持英文或中文逗号或空白分隔，写入归一为小写英文逗号。运行时只校验扩展名，不承诺内容安全；MIME、通配符和路径会被拒绝，避免被运行时当作不限格式"),
    "uploadSizeLimit": enum([key for key, _ in UPLOAD_SIZES], default="10", has_default=True, label="上传大小", options=UPLOAD_SIZES, aliases=("上传大小限制", "上传大小上限", "附件大小限制", "文件大小上限"), description="默认10MB，预置值为字符串1/5/10/20/50/100；请求非预置的明确 MB 上限时，同批设置 uploadSizeLimit='custom' 和 customUploadSizeLimit=对应数值，例如200MB的数值是200；自定义依赖最终 customUploadSizeLimit 为有限正数MB，无源码依据的最大值不补造；上传时按字节/1024/1024比较"),
    "customUploadSizeLimit": number(label="自定义上传大小（上传大小）", aliases=("customUploadSizeLimit", "自定义大小上限"), description="面板原标签为空白（空格），父级上传大小选择自定义时出现；值是以 MB 为单位的有限正数，不带单位字符串。允许小数且没有额外上限；非法非正值拒绝，不能意外变成无限制"),
    "displaySettings": PropertyRule(DISPLAY_SCHEMA, default=DISPLAY_DEFAULT, has_default=True, handler_required=True, label="显示设置", aliases=("附件列表显示设置", "附件操作显示设置", "附件提示语"), description="完整有界对象：hiddenActions 隐藏动作（sort排序、batchDownload批量下载、download下载、preview预览、edit编辑、rename重命名、delete删除），visibleFields 显示信息（uploader附件上传人、uploadTime上传时间、fileSize附件大小），showAttachmentTip 附件提示语；默认动作均显示、三种信息全选、提示开启。仅调整其中一项时以当前有效对象为基础，保留其余配置；例如关闭附件提示语仅将 showAttachmentTip 设为 false，仍提交包含三个键的完整对象。clear/reset恢复默认；这是可见性配置，不是文件服务授权。PC编辑和上传人/时间当前仅保留注释占位，移动排序不执行；PC查看只消费预览/下载显隐"),
    "showUploadButton": boolean(default=True, has_default=True, label="显示上传按钮", aliases=("上传按钮显隐", "隐藏上传按钮"), description="默认true；「显示上传按钮」设为 true，「隐藏上传按钮」设为 false。只控制上传入口，保留已有附件列表和显示设置中的操作；不改变字段显示或编辑权限"),
    "singleFileUpload": boolean(default=False, has_default=True, label="单文件上传", aliases=("单文件模式", "多文件上传"), description="默认false；开启单文件模式用 true，允许多文件上传用 false。true时隐藏数量面板、最大数量为1，后续提交单个附件对象，清空null；false提交数组。仅设置数量上限不切换单文件模式。保留 uploadFileLimit 和已有附件值，不迁移或删除运行时附件；源码没有保存锁"),
    "uploadFileLimit": number(minimum=1, default=5, has_default=True, label="上传文件数量", aliases=("附件数量上限", "上传数量限制", "最多可传附件数"), description="默认5；「最多上传3个附件」设为数字 3。面板最小1且无整数精度或最大值声明；有限数值>=1，运行时slice按截断整数取数量；单文件时隐藏并忽略但保留配置，不把0解释为清空；不改写已有附件值"),
    "enableDefaultValue": boolean(default=False, has_default=True, handler_required=True, label="默认附件", aliases=("默认附件开关",), description="只启停既有默认附件；「开启默认附件」设为 true 并保留既有列表，「关闭默认附件」设为 false 并原子清空默认附件列表。clear/reset 也恢复关闭及空列表，实际操作仍受宿主授权约束。新增或选择默认附件需接口上传，当前暂缓；启用空列表不自动上传。运行时仅value为undefined才回填，显式[]/null不回填；历史 defaultAttachment 为兼容键，不开放写入"),
    "defaultValue": PropertyRule({"type": "array", "items": {"type": "string"}, "maxItems": 0}, default=[], has_default=True, handler_required=True, label="默认附件列表（默认附件）", aliases=("默认值", "默认附件列表", "清空默认附件列表"), description="面板原标签为空白（空格），父级默认附件；默认[]。只允许清空/reset或set空数组，保留开关；已有真实附件列表可按独立授权查询。新附件选择依赖目录与 uploadFileToDirectory 接口，当前暂不支持通过 Agent 配置非空列表或复制附件；不接受文件对象、URL、文档ID、凭据、公式或任意props"),
}

_DEFERRED = {"relatedField": "选择关联表单字段", "uploadDirectory": "上传目录"}


def _deferred(prop: str) -> None:
    if prop in _DEFERRED:
        reject("UPLOAD_CONFIGURATION_DEFERRED", f"{_DEFERRED[prop]}配置依赖接口，当前暂不支持通过 Agent 配置。")


def _extensions(value: Any) -> str:
    validate_schema(value, {"type": "string"})
    tokens = []
    for raw in re.split(r"[,，\s]+", value.strip()):
        if not raw:
            continue
        token = raw.lower()
        alias = _UPLOAD_TYPE_ALIASES.get(token)
        if alias is None and token.startswith("*."):
            alias = _UPLOAD_TYPE_ALIASES.get(token[2:])
        if alias is not None:
            tokens.extend(alias)
        else:
            tokens.append(token)
    if any(not re.fullmatch(r"\.[a-z0-9]+(?:[._-][a-z0-9]+)*", token) for token in tokens):
        reject("INVALID_UPLOAD_FORMAT", "自定义格式必须是带点的文件扩展名；不接受MIME、通配符、路径或任意代码。")
    return ",".join(dict.fromkeys(tokens))


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    if prop == "displaySettings":
        return {"exists": True, "value": deepcopy(DISPLAY_DEFAULT)}
    if prop == "defaultValue":
        return {"exists": True, "value": []}
    return None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return _extensions(value) if prop == "customAllowedTypes" else value


def normalize_requirement_value(prop: str, value: Any) -> Any:
    return _extensions(value) if prop == "customAllowedTypes" else value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "defaultValue":
        reject("UPLOAD_DEFAULT_DEFERRED", "默认附件选择和复制依赖真实附件资料，当前暂不支持通过 Agent 配置。")
    return _extensions(value) if prop == "customAllowedTypes" else value


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    if prop in {"displaySettings", "enableDefaultValue", "defaultValue"} and definition.get("handlerId") in {
        "scalar.v1", "access.v1", "option-patches.v1", "select-default.v1", "default-value.v1",
        "text-default.v1", "temporal-format.v1", "temporal-bound.v1", "text-length.v1",
    }:
        reject("MISSING_COMPOUND_HANDLER", "附件显示设置和默认附件配置需要专用处理器，不能复用标量、选项或其他组件处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "defaultValue" and value != []:
        reject("UPLOAD_DEFAULT_DEFERRED", "默认附件选择依赖接口，当前暂不支持通过 Agent 配置非空附件列表。")
    if prop == "customUploadSizeLimit":
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            reject("INVALID_VALUE", "自定义上传大小必须为有限正数，单位MB。")
    if prop == "customAllowedTypes":
        _extensions(value)
    if prop == "displaySettings":
        validate_schema(value, DISPLAY_SCHEMA)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    if prop == "defaultValue":
        if not after.get("exists") or after.get("value") != []:
            reject("UPLOAD_DEFAULT_DEFERRED", "默认附件选择依赖接口，当前暂不支持通过 Agent 配置非空附件列表。")
        node.setdefault("props", {})[prop] = []
        return ["仅清空默认附件列表，保留默认附件开关；不删除已上传文件或运行时附件"]
    if prop == "enableDefaultValue":
        value = after.get("value")
        if type(value) is not bool or not after.get("exists"):
            reject("INVALID_VALUE", "默认附件开关必须为布尔值，不能删除局部键。")
        props = node.setdefault("props", {})
        props[prop] = value
        if not value:
            props["defaultValue"] = []
            return ["关闭默认附件并原子清空默认附件列表；不删除已上传文件或运行时附件"]
        return ["启用既有默认附件配置，保留列表；不上传或构造新附件"]
    return None


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    _deferred(prop)
    props = node.get("props", {})
    if prop in {"uploadFormat", "customAllowedTypes"} and props.get("uploadFormat", "all") == "custom":
        if not _extensions(props.get("customAllowedTypes", "")):
            reject("UPLOAD_FORMAT_REQUIRED", "自定义上传格式需要非空扩展名列表，不能意外变成不限格式。", True)
    if prop in {"uploadSizeLimit", "customUploadSizeLimit"} and props.get("uploadSizeLimit", "10") == "custom":
        validate(node, "customUploadSizeLimit", props.get("customUploadSizeLimit"))
    if prop == "enableDefaultValue" and props.get("enableDefaultValue") is False and props.get("defaultAttachment") is True:
        reject("UPLOAD_DEFAULT_SHADOWED", "历史 defaultAttachment 仍启用默认附件，需先由宿主处理兼容配置，不能宣称已关闭。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "uploadFormat":
        return ("customAllowedTypes",)
    if prop == "uploadSizeLimit":
        return ("customUploadSizeLimit",)
    return ()
