"""Controlled PC Flow configuration of the form's root props."""

import unicodedata
from copy import deepcopy
from typing import Any, Mapping

from .components.validation import Rejected, validate_schema
from .contracts import declared
from .host import CapabilityUnavailable, node_index
from .modes import require_flow

ACTION = "form.update_form_config"
VERSION = "form_change_actions.v3"
CONTRACT = "form_container_properties.v1"
_NAMES = {
    "columns": ("列数", "表单列数"),
    "rowHeight": ("行高", "行间距"),
    "labelPosition": ("字段标题位置", "全局标题位置"),
    "labelWidth": ("字段标题宽度", "标题宽度"),
    "textAlign": ("标题对齐方式", "文字对齐方式", "全局文字对齐"),
    "titlePrefix": ("标题前缀", "自定义标题前缀"),
    "titleSuffix": ("标题后缀", "自定义标题后缀"),
    "margin": ("外边距", "全局外边距"),
    "padding": ("内边距", "全局内边距"),
    "backgroundColor": ("背景颜色", "背景色", "表单背景色"),
    "border": ("边框", "边框样式"),
}
_HANDLERS = {
    "titlePrefix": "form-config.affix.v1", "titleSuffix": "form-config.affix.v1",
    "margin": "form-config.spacing.v1", "padding": "form-config.spacing.v1",
    "border": "form-config.border.v1",
}
_DIRECTIONS = {"top": "上", "right": "右", "bottom": "下", "left": "左"}
_BORDER_KEYS = {"width": "borderWidth", "style": "borderStyle", "color": "borderColor", "radius": "borderRadius"}
_OPTIONS = {
    "columns": [(value, f"{value}列") for value in (1, 2, 3, 4)],
    "rowHeight": [("16px", "默认"), ("12px", "紧凑"), ("20px", "宽松")],
    "labelPosition": [("top", "上下"), ("left", "左右")],
    "textAlign": [("left", "左对齐"), ("right", "右对齐")],
}


def canonical_property(prop: str) -> str:
    return next((key for key, names in _NAMES.items() if prop == key or prop in names), prop)


def property_index() -> dict[str, list[str]]:
    return {key: list(names) for key, names in _NAMES.items()}


def _reject(code: str, prop: str, message: str) -> None:
    label = _NAMES.get(prop, (prop,))[0]
    raise CapabilityUnavailable(code, f"表单容器的“{label}”未通过：{message}")


def definition(prop: str, context: Mapping[str, Any]) -> dict[str, Any]:
    require_flow(context, properties=True)
    if prop not in _NAMES:
        _reject("UNSUPPORTED_FORM_PROPERTY", prop, "尚未登记此项配置。")
    caps = context.get("capabilities", {})
    config = caps.get("formConfig")
    if (not isinstance(config, Mapping) or config.get("version") != CONTRACT
            or config.get("atomic") is not True or config.get("supported") is False):
        _reject("FORM_CONFIG_UNSUPPORTED", prop, "宿主未授权表单容器原子配置。")
    value = config.get("properties", {}).get(prop)
    if (not isinstance(value, Mapping) or value.get("supported") is False
            or value.get("writable") is False or "set" not in value.get("operations", [])):
        _reject("FORM_CONFIG_UNSUPPORTED", prop, "本轮宿主未授权设置此项配置。")
    handler = _HANDLERS.get(prop, "form-config.scalar.v1")
    if value.get("handlerId") != handler or value.get("storageKeys") != storage_keys(prop):
        _reject("FORM_CONFIG_DEFINITION_MISMATCH", prop, "执行处理器或存储映射与本地登记不一致。")
    if not isinstance(value.get("valueSchema"), Mapping) or not value["valueSchema"]:
        _reject("MISSING_VALUE_SCHEMA", prop, "缺少真实值约束。")
    return deepcopy(dict(value))


def storage_keys(prop: str) -> list[str]:
    if prop in ("margin", "padding"):
        return [f"styles.{prop}{key.title()}" for key in _DIRECTIONS]
    if prop == "border":
        return [f"styles.{key}" for key in _BORDER_KEYS.values()]
    return [f"styles.{prop}" if prop == "backgroundColor" else prop]


def snapshot(prop: str, context: Mapping[str, Any]) -> dict[str, Any]:
    from .properties import _json_safe
    props = context.get("currentSchema", {}).get("props", {})
    if not isinstance(props, Mapping):
        _reject("INVALID_FORM_CONFIG", prop, "表单 props 必须是对象。")
    if not _json_safe(props):
        _reject("INVALID_FORM_CONFIG", prop, "表单属性快照必须是有界、有限的 JSON。")
    if prop in ("margin", "padding", "border"):
        styles = props.get("styles", {})
        if not isinstance(styles, Mapping):
            _reject("INVALID_FORM_CONFIG", prop, "表单样式存储必须是对象。")
        values = {path.split(".")[1]: deepcopy(styles[path.split(".")[1]])
                  for path in storage_keys(prop) if path.split(".")[1] in styles}
        return {"exists": True, "value": values} if values else {"exists": False}
    source = props.get("styles", {}) if prop == "backgroundColor" else props
    if not isinstance(source, Mapping):
        _reject("INVALID_FORM_CONFIG", prop, "表单样式存储必须是对象。")
    return {"exists": True, "value": deepcopy(source[prop])} if prop in source else {"exists": False}


def _field_options(context: Mapping[str, Any]) -> list[dict[str, Any]]:
    schema = context.get("currentSchema", {})
    return [{"value": node_id, "label": node.get("props", {}).get("label") or "未命名字段"}
            for node_id, node in node_index({"fields": schema.get("fields", [])}).items()]


def display_metadata(prop: str, context: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {"version": "1.0", "label": _NAMES[prop][0]}
    if prop in _OPTIONS:
        result["options"] = [{"value": value, "label": label} for value, label in _OPTIONS[prop]]
    fields = []
    if prop in ("titlePrefix", "titleSuffix"):
        fields = [
            {"key": "enabled", "label": "启用", "valueType": "boolean"},
            {"key": "symbol", "label": "符号", "valueType": "string"},
            {"key": "scope", "label": "应用范围", "valueType": "string", "options": [
                {"value": "global", "label": "全局"}, {"value": "fields", "label": "字段"}]},
            {"key": "fieldIds", "label": "指定字段", "valueType": "string-array", "options": _field_options(context)},
        ]
    elif prop in ("margin", "padding"):
        fields = [{"key": key, "label": label, "valueType": "number", "storageKey": f"{prop}{key.title()}"}
                  for key, label in _DIRECTIONS.items()]
    elif prop == "border":
        fields = [{"key": key, "label": label, "valueType": kind, "storageKey": _BORDER_KEYS[key]}
                  for key, label, kind in (
                      ("width", "宽度", "number"), ("style", "样式", "string"),
                      ("color", "颜色", "string"), ("radius", "圆角", "number"))]
        fields[1]["options"] = [{"value": value, "label": label} for value, label in (
            ("none", "无"), ("solid", "实线"), ("dashed", "虚线"), ("dotted", "点线"))]
    if fields:
        result["valueFormat"] = {"kind": "object", "fields": fields}
    return result


def model_view(context: Mapping[str, Any], requested: list[str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    visible, unavailable = {}, []
    for prop in requested:
        try:
            rule = definition(prop, context)
            stored = snapshot(prop, context)
            view = {**rule, "display": display_metadata(prop, context), "stored": stored}
            if "defaultValue" in rule:
                current = deepcopy(rule["defaultValue"])
                if stored["exists"]:
                    if prop in ("margin", "padding", "border"):
                        mapping = (_BORDER_KEYS if prop == "border" else
                                   {key: f"{prop}{key.title()}" for key in _DIRECTIONS})
                        current.update({key: deepcopy(stored["value"][storage])
                                        for key, storage in mapping.items() if storage in stored["value"]})
                    elif prop in ("titlePrefix", "titleSuffix") and isinstance(stored["value"], Mapping):
                        current.update(deepcopy(stored["value"]))
                    else:
                        current = deepcopy(stored["value"])
                view["currentValue"] = current
            elif stored["exists"]:
                view["currentValue"] = deepcopy(stored["value"])
            visible[prop] = view
        except CapabilityUnavailable as error:
            unavailable.append({"formProperty": prop, "reason": str(error)})
    return visible, unavailable


def validate_payload(payload: dict[str, Any], context: Mapping[str, Any]) -> None:
    from .properties import _json_safe
    if set(payload) != {"changes"} or not isinstance(payload.get("changes"), dict) or len(payload["changes"]) != 1:
        _reject("INVALID_FORM_CONFIG", "配置", "每个动作必须且只能包含 changes 中的一项配置。")
    if not _json_safe(payload):
        _reject("INVALID_FORM_CONFIG", "配置", "配置必须是有界、有限的 JSON。")
    prop, value = next(iter(payload["changes"].items()))
    prop = canonical_property(prop)
    rule = definition(prop, context)
    try:
        validate_schema(value, rule["valueSchema"])
    except Rejected as error:
        _reject(error.code, prop, error.message)
    if prop in ("titlePrefix", "titleSuffix"):
        symbol = value["symbol"]
        if (value["enabled"] and not symbol) or any(
                unicodedata.category(char)[0] not in {"P", "S"} for char in symbol):
            _reject("INVALID_VALUE", prop, "启用时须提供非空符号；符号不能包含文字、数字或空白。")
    payload["changes"] = {prop: value}


def require_version(context: Mapping[str, Any], actions: list[dict[str, Any]]) -> None:
    caps = context.get("capabilities", {})
    if not isinstance(caps.get("catalogVersion"), str) or not caps["catalogVersion"].strip():
        _reject("MISSING_CATALOG_VERSION", "配置", "缺少真实属性目录版本。")
    if caps.get("supportedActionVersions", context.get("supportedActionVersions")) is None:
        _reject("ACTION_VERSION_UNSUPPORTED", "配置", f"宿主未授权 {VERSION}。")
    for source in (caps.get("supportedActionVersions"), context.get("supportedActionVersions")):
        if source is not None and not declared(source, VERSION) and not (
                isinstance(source, Mapping) and all(declared(source.get(action["action"]), VERSION) for action in actions)):
            _reject("ACTION_VERSION_UNSUPPORTED", "配置", f"宿主未授权 {VERSION}。")
    for action in actions:
        declarations = caps.get("actions")
        grant = declarations.get(action["action"]) if isinstance(declarations, Mapping) else None
        if isinstance(grant, Mapping) and ("versions" in grant or "schemaVersions" in grant) and not declared(grant, VERSION):
            _reject("ACTION_VERSION_UNSUPPORTED", "配置", "动作未获得表单容器配置版本授权。")


def validate_candidate(actions: list[dict[str, Any]], context: Mapping[str, Any]) -> None:
    """Check global references against the final batch, without changing the snapshot."""
    configs = [action for action in actions if action["action"] == ACTION]
    if not configs:
        return
    seen = set()
    props = deepcopy(context.get("currentSchema", {}).get("props", {}))
    for action in configs:
        prop, value = next(iter(action["payload"]["changes"].items()))
        if prop in seen:
            _reject("PROPERTY_CONFLICT", prop, "同一批不能重复写入同一项配置。")
        seen.add(prop)
        if prop in ("titlePrefix", "titleSuffix"):
            props[prop] = deepcopy(value)
    field_ids = {option["value"] for option in _field_options(context)}
    for action in actions:
        if action["action"] in {"form.remove_component", "form.convert_component"}:
            field_ids.discard(action["payload"].get("nodeId") or action["payload"].get("fieldId"))
    for prop in ("titlePrefix", "titleSuffix"):
        value = props.get(prop)
        if not isinstance(value, Mapping):
            continue
        ids = value.get("fieldIds", [])
        if (not isinstance(ids, list) or any(not isinstance(item, str) for item in ids)
                or len(set(ids)) != len(ids) or set(ids) - field_ids):
            _reject("INVALID_FORM_REFERENCE", prop, "指定范围只能引用真实且在本批执行后仍存在的字段。")
        if value.get("enabled") is True and value.get("scope") == "fields" and not ids:
            _reject("INVALID_FORM_REFERENCE", prop, "启用指定字段范围时，至少选择一个字段。")
