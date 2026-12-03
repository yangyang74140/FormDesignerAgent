"""Button helper configuration from button.meta.ts and its event/runtime consumers."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import ipaddress
import re
from typing import Any, Mapping
from urllib.parse import parse_qsl, unquote, urlsplit

from ..common import COMMON_PROPERTIES, PropertyRule, enum, string
from ..validation import reject, validate_schema
from ._shared import helper

COMMON_PROPERTY_NAMES = helper.COMMON_PROPERTY_NAMES
EVENT_EMPTY = {"executeEvent": []}
_ID_SCHEMA = {"type": "string", "minLength": 1, "maxLength": 100, "pattern": r"[A-Za-z0-9_-]+"}
_PARAM_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "id": _ID_SCHEMA,
        "valueType": {"type": "string", "enum": ["customize"]},
        "customizeField": {"type": "string", "minLength": 1, "maxLength": 100, "pattern": r"[A-Za-z0-9_.~-]+"},
        "customizeData": {"type": "string", "maxLength": 2000},
    },
    "required": ["valueType", "customizeField", "customizeData"],
}
_EVENT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "id": _ID_SCHEMA,
        "type": {"type": "string", "enum": ["customize"]},
        "actionType": {"type": "string", "enum": ["openPage"]},
        "name": {"type": "string", "maxLength": 50},
        "entity": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "isOpen": {"type": "boolean"},
                "linkType": {"type": "string", "enum": ["external"]},
                "openMode": {"type": "string", "enum": ["current", "new", "modal", "drawer"]},
                "width": {"type": "string", "maxLength": 20, "pattern": r"(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?)?"},
                "widthUnit": {"type": "string", "enum": ["px", "%"]},
                "height": {"type": "string", "maxLength": 20, "pattern": r"(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?)?"},
                "heightUnit": {"type": "string", "enum": ["px", "%"]},
                "external": {
                    "type": "object", "additionalProperties": False,
                    "properties": {
                        "url": {"type": "string", "minLength": 1, "maxLength": 2048},
                        "params": {"type": "array", "maxItems": 100, "items": _PARAM_SCHEMA},
                    },
                    "required": ["url"],
                },
            },
            "required": ["linkType", "openMode", "external"],
        },
    },
    "required": ["type", "actionType", "entity"],
}
EVENT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"executeEvent": {"type": "array", "maxItems": 100, "items": _EVENT_SCHEMA}},
    "required": ["executeEvent"],
}

RAW_CREATE_PROPERTY_NAMES = ("label", "name")
CREATION_CATEGORY = "helper"
PROPERTIES = {
    **helper.PROPERTIES,
    "label": replace(COMMON_PROPERTIES["label"], default="按钮", has_default=True, description="默认按钮；字段标题最多50字符且不能仅含空白；不等于按钮文字。Flow在辅助组件内部显示，Grid标题由单元格承载；开启自定义标题后沿公共标题解析替换显示标题"),
    "buttonText": string(default="按钮", has_default=True, label="按钮文字", aliases=("按钮内容", "按钮文案"), description="默认按钮；字符串可为空，空串保留为空按钮文字；不随字段标题或自定义标题自动修改。clear写空串，reset恢复按钮；不接受HTML对象、脚本或运行时函数"),
    "type": enum(["primary", "normal", "text"], default="normal", has_default=True, label="按钮类型", aliases=("按钮样式类型",), options=(("primary", ""), ("normal", ""), ("text", "")), description="图像选项的原始中文label均为空，值primary/normal/text，图像标识与值同名，不伪造面板选项名。primary映射主按钮，normal映射默认按钮，text映射link外观；Renderer历史secondary仅兼容默认外观，不作为面板新值开放"),
    "size": enum(["small", "medium", "large"], default="large", has_default=True, label="按钮尺寸", aliases=("组件尺寸", "尺寸"), options=(("small", "小"), ("medium", "中"), ("large", "大")), description="按钮独立尺寸默认large（大），面板小/中/大，不继承普通字段的默认/大/小；medium映射UI middle，历史middle仅Renderer兼容，不作为可写值"),
    "buttonStatus": enum(["normal", "disabled"], default="normal", has_default=True, label="按钮状态", aliases=("禁用状态", "按钮禁用状态"), options=(("normal", "普通"), ("disabled", "禁用")), description="默认普通；disabled是真实禁用语义，Renderer禁止点击；设计模式也独立禁用。设置状态不执行按钮事件，不修改access.editable或禁止手工编辑；reset恢复normal，clear无已约定的空状态"),
    "buttonColor": PropertyRule({"type": "string", "pattern": r"^(?:#[0-9a-fA-F]{3}|#[0-9a-fA-F]{4}|#[0-9a-fA-F]{6}|#[0-9a-fA-F]{8})?$"}, reset="", has_reset=True, label="按钮颜色", aliases=("按钮背景色",), description="ColorSetter经FormColorPicker输出hex字符串，未配置无自定义色；接受十六进制颜色或空串，不透传CSS对象、url()或表达式。normal保持白底并将颜色用于边框，primary/text将颜色用于背景并移除边框；clear/reset写空串恢复无自定义色，不改变按钮类型"),
    "onClick": PropertyRule(EVENT_SCHEMA, reset=EVENT_EMPTY, has_reset=True, handler_required=True, label="按钮事件", aliases=("点击事件", "onclick"), description="配置onClick不等于执行按钮。支持现有executeEvent结构中的有界静态HTTP(S)外部链接配置及清空{executeEvent:[]}，set/copy可表达名称、启停、顺序、静态参数、打开方式和窗口尺寸；clear/reset无事件，unset拒绝。最多100事件、每事件100参数，URL最多2048字符、参数值2000字符，这些是Agent受控入参边界，不冒充面板上限；需真实宿主有界schema及专用原子handler。没有默认事件，不构造事件ID。setter自定义动作：openPage打开页面、executeFlow执行流程、executeJavaScript执行JavaScript。事件id/type/actionType/name、entity.isOpen及数组顺序分别是身份、来源、动作、最多50字符事件名称、启停与串行顺序；已支持静态子集的非空事件名称/启停/顺序使用同一完整onClick值，不新增动作或IR；未知字段、未开放事件、脚本不透传；整批替换前保留真实before快照。openPage包含linkType系统页面systemPage/系统菜单systemMenu/外部链接external；系统页面bindMode为page/formPage/flow，含page.pageId、formPage.formId/pageType(new新建/edit编辑/detail详情)/params、flow.flowId/flowName/flowTitle/params/extension；菜单含systemMenuId/systemMenuTarget.appId/pageId。页面/表单/流程/菜单选择与字段参数配置依赖接口，当前暂不支持通过Agent配置。external.url及静态自定义参数不依赖接口，支持完整HTTP(S)公网域名/公网IP；拒绝相对地址、脚本/data/file协议、控制字符、反斜杠、本地/内网/特殊IP、URL账号密码和已知凭据参数名。仅配置URL，不实际访问或跳转；域名不联网解析，目的站点权限和运行时访问仍由宿主负责。openMode为current当前页面/new新页面/modal弹窗/drawer抽屉；弹窗窗口宽度width/widthUnit与窗口高度height/heightUnit，抽屉仅宽，单位px/%；无目标不能独立执行。静态参数只接受valueType=customize、非空customizeField/customizeData及可选id，名称限ASCII字母数字_.~-且唯一，参数ID及事件ID不得重复；URL已有同名query时Runtime以静态参数覆盖，配置保留原值；脚本、插值、凭据拒绝，不伪造系统参数。完整来源参数名称/参数值还包含id/isDefaultDataId/valueType/formField/fieldName/customizeField/customizeData/paramName，取值方式自定义值customize/表单字段formField；新建页删除默认数据ID行，编辑/详情仅规范已有默认行而不强制新增。系统参数需categoryList/systemParametersList获取categoryId分类与paramKey键、paramName显示名，过滤FLOW分类；流程entity.flow含appId/flowDefId/fieldGroups（groupId/groupName/basisValue/fieldList及字段id/fieldName/fieldId/fieldType/isArray/required/description/valueType/customizeData/formField/paramName），取值方式含主表formField/自定义customize/子表subTable:ID来源，字段来源需getFormField；流程页面extension仅保留隐藏配置。执行流程当前Renderer仅警告未实现；JavaScript代码javascriptCode、eval、任意公式和凭据禁止。历史内置batchDelete批量删除数据/importData导入数据/deleteData删除数据/createAndSave新建保存数据/updateAndSave编辑保存数据/saveAndCreate保存数据并新建/saveAndCopy保存数据并复制只保留标签，当前按钮Runtime未实现。清空不调用接口、不点击、不跳转、不删除数据；当前值查询另需真实读取授权，历史字符串和{value}包装只读保留，不转为任意可写值"),
}

snapshot = helper.snapshot
simulate = helper.simulate
property_storage = helper.property_storage


def canonical_property(prop: str) -> str | None:
    return "onClick" if prop == "onclick" else None


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "onClick":
        return {"exists": True, "value": deepcopy(EVENT_EMPTY)}
    return None


_SECRET_KEY = re.compile(r"(?:password|passwd|pwd|secret|token|authorization|credential|api[-_]?key|cookie|session[-_]?id)", re.I)
_DYNAMIC_VALUE = re.compile(r"\$\{|\{\{|\b(?:javascript|vbscript|data)\s*:|\b(?:eval|Function)\s*\(", re.I)


def _static_text(value: str) -> None:
    decoded = unquote(value)
    if any(ord(char) < 32 or ord(char) == 127 for char in decoded) or _DYNAMIC_VALUE.search(decoded):
        reject("BUTTON_STATIC_VALUE_REQUIRED", "按钮静态参数不能包含控制字符、脚本、公式或动态插值。")
    if re.search(r"\bBearer\s+|-----BEGIN [A-Z ]*PRIVATE KEY-----", value, re.I):
        reject("BUTTON_CREDENTIAL_FORBIDDEN", "按钮链接和参数不能携带凭据。")


def _external_url(value: str) -> None:
    _static_text(value)
    if value != value.strip() or "\\" in value or any(char.isspace() for char in value):
        reject("BUTTON_URL_UNSUPPORTED", "按钮URL必须是完整HTTP(S)地址，不接受空白、反斜杠或隐式相对目标。")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        reject("BUTTON_URL_UNSUPPORTED", "按钮URL结构或端口无效。")
    if parsed.scheme.lower() not in {"http", "https"} or not host or port == 0:
        reject("BUTTON_URL_UNSUPPORTED", "按钮静态跳转仅允许完整HTTP(S)地址；脚本、data、file及其他协议拒绝。")
    if parsed.username is not None or parsed.password is not None:
        reject("BUTTON_CREDENTIAL_FORBIDDEN", "按钮URL不能包含用户名或密码。")
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local")):
        reject("BUTTON_URL_UNSUPPORTED", "本地、内网或特殊地址需要明确目标授权，当前静态链接子集不开放。")
    try:
        address = ipaddress.ip_address(host)
        if not address.is_global or address.is_multicast or address.is_reserved or "%" in host:
            reject("BUTTON_URL_UNSUPPORTED", "本地、内网或特殊地址需要明确目标授权，当前静态链接子集不开放。")
    except ValueError:
        if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.?", host):
            reject("BUTTON_URL_UNSUPPORTED", "按钮URL主机名必须是明确的域名或公网IP地址。")
    for key, child in parse_qsl(parsed.query, keep_blank_values=True):
        if _SECRET_KEY.search(key):
            reject("BUTTON_CREDENTIAL_FORBIDDEN", "按钮URL查询参数不能携带凭据。")
        _static_text(child)
    if _SECRET_KEY.search(unquote(parsed.fragment)):
        reject("BUTTON_CREDENTIAL_FORBIDDEN", "按钮URL片段不能携带凭据。")


def _dimensions(entity: Mapping[str, Any]) -> None:
    mode = entity["openMode"]
    active = ("width", "height") if mode == "modal" else ("width",) if mode == "drawer" else ()
    # Setter flushes empty dimensions and units even when those inputs are hidden.
    if any(entity.get(axis, "") != "" for axis in ("width", "height") if axis not in active):
        reject("BUTTON_DIMENSION_UNSUPPORTED", "窗口尺寸仅属于弹窗或抽屉；隐藏尺寸只保留setter空串占位，抽屉只配置宽度。")
    for axis in active:
        if not entity.get(axis) or axis + "Unit" not in entity:
            reject("BUTTON_DIMENSION_REQUIRED", "弹窗需要窗口宽高及单位，抽屉需要窗口宽度及单位。", True)
        size = float(entity[axis])
        if size <= 0 or entity[axis + "Unit"] == "%" and size > 100:
            reject("BUTTON_DIMENSION_UNSUPPORTED", "窗口尺寸必须为正数，百分比不得超过100；不接受CSS表达式。")


def _event_value(value: Any) -> None:
    if isinstance(value, dict) and isinstance(value.get("executeEvent"), list):
        for event in value["executeEvent"]:
            if not isinstance(event, dict):
                continue
            action = event.get("actionType")
            entity = event.get("entity", {})
            if action == "executeJavaScript" or isinstance(entity, dict) and "javascriptCode" in entity:
                reject("EXPRESSION_FORBIDDEN", "按钮事件禁止JavaScript、eval或任意公式；不能通过配置执行代码。")
            if action == "executeFlow" or action == "openPage" and isinstance(entity, dict) and entity.get("linkType", "systemPage") in ("systemPage", "systemMenu"):
                reject("BUTTON_CONFIGURATION_DEFERRED", "按钮事件的页面、表单、流程或系统菜单配置依赖接口，当前暂不支持通过 Agent 配置。")
            if action != "openPage":
                reject("BUTTON_EVENT_UNSUPPORTED", "按钮仅支持已核验的静态HTTP(S)外部链接动作；未实现的消息、删除、保存等事件拒绝。")
    validate_schema(value, EVENT_SCHEMA)
    event_ids = set()
    for event in value["executeEvent"]:
        if "id" in event:
            if event["id"] in event_ids:
                reject("BUTTON_EVENT_ID_CONFLICT", "按钮事件ID不能重复。")
            event_ids.add(event["id"])
        entity = event["entity"]
        _external_url(entity["external"]["url"])
        _dimensions(entity)
        names, row_ids = set(), set()
        for row in entity["external"].get("params", []):
            key = row["customizeField"]
            if key in names or "id" in row and row["id"] in row_ids:
                reject("BUTTON_PARAM_CONFLICT", "静态链接参数名称和参数ID不能重复，避免运行时覆盖。")
            names.add(key)
            if "id" in row:
                row_ids.add(row["id"])
            if _SECRET_KEY.search(key):
                reject("BUTTON_CREDENTIAL_FORBIDDEN", "按钮静态参数不能携带凭据。")
            _static_text(row["customizeData"])
            if not row["customizeData"]:
                reject("BUTTON_PARAM_REQUIRED", "静态链接参数值不能为空；运行时会忽略空值。", True)


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    if prop == "onClick":
        _event_value(value)
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    if prop == "onClick":
        _event_value(value)
    return value


def _bounded_event_schema(schema: Any, reference: Mapping[str, Any]) -> bool:
    if not isinstance(schema, Mapping) or schema.get("type") != reference["type"] or any(key in schema for key in ("oneOf", "anyOf")):
        return False
    if "enum" in reference and (not isinstance(schema.get("enum"), list) or not schema["enum"] or any(value not in reference["enum"] for value in schema["enum"])):
        return False
    if reference["type"] == "string":
        maximum = schema.get("maxLength")
        return "maxLength" not in reference or type(maximum) is int and 0 <= maximum <= reference["maxLength"]
    if reference["type"] == "array":
        maximum = schema.get("maxItems")
        return (type(maximum) is int and 0 <= maximum <= reference["maxItems"] and isinstance(schema.get("items"), Mapping)
                and (maximum == 0 or _bounded_event_schema(schema["items"], reference["items"])))
    if reference["type"] == "object":
        fields = schema.get("properties")
        required = schema.get("required", [])
        return (schema.get("additionalProperties") is False and isinstance(fields, Mapping)
                and isinstance(required, list) and all(isinstance(key, str) for key in required)
                and set(reference.get("required", [])) <= set(required) <= set(fields)
                and set(fields) <= set(reference["properties"])
                and all(_bounded_event_schema(child, reference["properties"][key]) for key, child in fields.items()))
    return True


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    if prop != "onClick":
        return
    schema = definition.get("valueSchema", definition.get("schema"))
    if schema is None and "type" in definition:
        schema = definition
    handler = definition.get("handlerId")
    incompatible = {"scalar.v1", "access.v1", "option-patches.v1", "select-default.v1", "default-value.v1", "modeled-default.v1", "text-default.v1", "text-length.v1", "format-validation.v1", "numeric-range.v1", "temporal-format.v1", "temporal-bound.v1", "weekdays.v1"}
    if not isinstance(handler, str) or not handler.strip() or handler in incompatible or not _bounded_event_schema(schema, EVENT_SCHEMA):
        reject("MISSING_COMPOUND_HANDLER", "按钮事件需要宿主专用原子处理器和有界静态事件schema；清空、重置同样校验，不能复用标量、单日期或选项处理器。")
    reset = definition.get("reset")
    if any(key in definition and definition[key] != EVENT_EMPTY for key in ("default", "clearValue")) or isinstance(reset, Mapping) and reset.get("source") == "inherited":
        reject("BUTTON_EVENT_RESET_UNSUPPORTED", "按钮事件清空和重置只恢复无事件配置，不能通过宿主默认值或继承注入非空事件。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "onClick":
        _event_value(value)
        return True
    if prop == "buttonColor":
        helper.validate_color(value)
    return False


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop == "display" and props.get("access", {}).get("visible") is True and props.get("display") is False:
        reject("BUTTON_DISPLAY_SHADOWED", "历史props.display=false仍隐藏按钮，请先由宿主处理该兼容门禁；不能声称显示开关已使按钮可见。", True)
    if prop == "onClick":
        _event_value(props.get("onClick"))
