"""Shared text defaults, length limits and preview behavior."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from ...common import PropertyRule, boolean, default_snapshot, number, simulate_default, string, validate_default
from ...validation import Rejected, reject, validate_schema
from .display_formats import modeled_default, text_length

_LENGTH_SCHEMA = {"type": "number", "minimum": 1}
PROPERTIES = {
    "placeholder": string(default="", has_default=True, reset="", has_reset=True, aliases=('未填时的提示',), label="占位符", description="默认空字符串；未填写时的输入提示，clear/reset 清空；不作为字段值"),
    "defaultValue": PropertyRule(default_content_schema={"type": "string"}, unvalidated_operations=("clear", "reset"), aliases=('初始值',), label="默认值", value_format=modeled_default("string"), description='模式和值成组：无={mode:"undefined"}，自定义={mode:"custom",value:"字符串"}，允许空串和多行内容；面板公式编辑器=formula 依赖公式接口，当前暂不支持通过 Agent 配置；不接受数字、布尔或公式对象；clear/reset 成对清理模式和静态值'),
    "textLengthLimit": number(1, reset={"enabled": False, "maxLength": 200}, has_reset=True, unvalidated_operations=("clear", "reset"), label="显示计数器", aliases=("长度限制", "最多字数"), value_format=text_length(), description="showLimitHint/textMaxLength 的复合语义，默认 false/200；正数 set 开启，真实 AI 目录要求正整数；clear 关闭并保留阈值，reset 关闭并恢复 200；关闭时不施加该输入长度限制；按 UTF-16 计数，最终静态默认文本不能超长；不创建独立运行时长度校验规则"),
    "showLimitHint": boolean(default=False, has_default=True, label="显示计数器开关（存储项）", aliases=("计数器开关",), description="面板标准名为显示计数器，但用户请求该标准名固定走 textLengthLimit 复合语义；此处仅解释底层布尔存储，默认 false，clear/reset 关闭并保留阈值；当前真实目录未开放独立写入"),
    "textMaxLength": number(1, default=200, has_default=True, prerequisite="showLimitHint", label="长度上限（显示计数器）", aliases=("计数器长度上限",), description="面板在显示计数器下无独立标签；有限数值至少 1，面板无整数声明，默认 200；仅开关开启时用于计数和输入限制，reset 恢复 200；真实 AI 目录只通过正整数 textLengthLimit 成组写入，不单独授权此叶子"),
    "enableQuickCopy": boolean(default=False, has_default=True, aliases=('一键复制',), label="快捷复制", description="默认 false；clear/reset 关闭；PC 只读控件可复制原始文本，PC 纯查看无按钮；移动查看开启时字段壳保留 Renderer 提供复制，只读按钮还受 mode 限制；不改变输入值或编辑权限"),
    "enableLinkParser": boolean(default=False, has_default=True, aliases=('自动识别链接',), label="解析超链接", description="默认 false；clear/reset 关闭；PC 和移动的只读/查看路径解析 http(s) 链接，编辑态保持普通文本，不改变输入值"),
}


EXECUTION_PROPERTIES = {"showLimitHint": "textLengthLimit", "textMaxLength": "textLengthLimit"}
_COUNTER_LIMIT_SCHEMA = {"type": "integer", "minimum": 1}


def prepare_property_plan(item, node):
    if item["operation"] != "property_changes":
        return
    for operation in item.get("frozenOperations", []):
        if operation["property"] == "textLengthLimit" and operation.get("node_id") is None:
            operation["node_id"] = item.get("node_id")
    values = {}
    for entry in item.get("confirmed", []):
        prop, value = entry["property"], entry["value"]
        if prop not in {"textLengthLimit", *EXECUTION_PROPERTIES}:
            continue
        if prop in values and (type(values[prop]) is not type(value) or values[prop] != value):
            raise ValueError("显示计数器存在冲突的明确配置。")
        values[prop] = value
    requested = set(item["properties"]) | set(values)
    if not requested.intersection({"textLengthLimit", *EXECUTION_PROPERTIES}):
        return
    enabled = values.get("showLimitHint", True if item.get("counterLimitPending") else None)
    if "showLimitHint" in values and type(enabled) is not bool:
        raise ValueError("显示计数器开关必须为布尔值。")
    maximum = values.get("textLengthLimit", values.get("textMaxLength"))
    if type(maximum) is bool:
        if enabled is not None and enabled is not maximum:
            raise ValueError("显示计数器存在冲突的开启要求。")
        enabled, maximum = maximum, None
    elif "textLengthLimit" in values:
        validate_schema(maximum, _COUNTER_LIMIT_SCHEMA)
    if "textMaxLength" in values:
        leaf_maximum = values["textMaxLength"]
        validate_schema(leaf_maximum, _COUNTER_LIMIT_SCHEMA)
        if maximum is not None and (type(maximum) is not type(leaf_maximum) or maximum != leaf_maximum):
            raise ValueError("显示计数器存在冲突的长度上限。")
        maximum = leaf_maximum
    if enabled is False and maximum is not None:
        raise ValueError("关闭显示计数器不能同时设置开启后的长度上限。")
    if enabled is True and maximum is None and node is not None:
        stored = node.get("props", {}).get("textMaxLength")
        try:
            validate_schema(stored, _COUNTER_LIMIT_SCHEMA)
        except Rejected as error:
            if error.code != "INVALID_VALUE":
                raise
        else:
            maximum = stored
    item["properties"] = list(dict.fromkeys(EXECUTION_PROPERTIES.get(prop, prop)
                                           for prop in [*item["properties"], *values]))
    item["confirmed"] = [entry for entry in item.get("confirmed", [])
                         if entry["property"] not in {"textLengthLimit", *EXECUTION_PROPERTIES}]
    if maximum is not None:
        item["confirmed"].append({"property": "textLengthLimit", "value": deepcopy(maximum)})
        item["resolvedPlanProperties"] = list(dict.fromkeys([
            *item.get("resolvedPlanProperties", []), "textLengthLimit"]))
        item.pop("counterLimitPending", None)
    elif enabled is True:
        item["counterLimitPending"] = True
    elif enabled is False:
        item.pop("counterLimitPending", None)
        item["resolvedPlanProperties"] = list(dict.fromkeys([
            *item.get("resolvedPlanProperties", []), "textLengthLimit"]))
        operation = {"node_id": item["node_id"], "property": "textLengthLimit", "operation": "clear"}
        frozen = item.setdefault("frozenOperations", [])
        if operation not in frozen:
            frozen.append(operation)


async def complete_property_plan(item, host, questions):
    if not item.get("counterLimitPending"):
        return False
    from ....properties import _definition, _policy
    node = next(node for node in host["currentSchema"]["fields"] if node.get("id") == item["node_id"])
    definition = _definition(node, "textLengthLimit", host["capabilities"], host)
    _policy(node, "textLengthLimit", definition, host)
    from ....components import get_component_rules
    get_component_rules(node["componentName"]).validate_handler("textLengthLimit", definition)
    if "set" not in definition.get("operations", []):
        reject("OPERATION_UNSUPPORTED", "本轮宿主未授权开启显示计数器。")
    from ....field_property_questions import _ask, _parse
    from ....guidance import _value
    prefix = f"{item['itemId']}:counter-limit"
    schema = definition["valueSchema"]
    options = [{"id": prefix + ":custom", "label": "自定义上限"}]
    try:
        validate_schema(200, schema)
    except Rejected as error:
        if error.code != "INVALID_VALUE":
            raise
    else:
        options.insert(0, {"id": prefix + ":o0", "label": "使用默认200字"})
    question = f'“{item["label"] or "当前字段"}”开启显示计数器后也会限制输入长度，最多允许多少字？'
    error = ""
    for attempt in range(16):
        answer = await questions.request(key=f"{prefix}:r{attempt + 1}",
            question=(error + "\n" if error else "") + question,
            options=options, allow_free_text=True, max_rounds=128)
        selected = _value(answer, "selected_option_id")
        if selected == prefix + ":custom":
            answered, maximum = await _ask(questions, prefix + ":custom",
                "请输入自定义字数上限（正整数）。", schema, [])
            if not answered:
                return False
        elif selected == prefix + ":o0" and len(options) == 2:
            maximum = 200
        else:
            try:
                maximum = _parse(_value(answer, "text"), schema, [])
            except (ValueError, Rejected) as failure:
                error = str(failure) if isinstance(failure, ValueError) else failure.message
                continue
        validate_schema(maximum, _COUNTER_LIMIT_SCHEMA)
        break
    else:
        raise ValueError("仍需明确显示计数器的字数上限，未生成部分提案。")
    item["confirmed"].append({"property": "textLengthLimit", "value": maximum})
    item["resolvedPlanProperties"] = list(dict.fromkeys([
        *item.get("resolvedPlanProperties", []), "textLengthLimit"]))
    item.pop("counterLimitPending", None)
    return True


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    props = node.get("props", {})
    if prop == "defaultValue":
        return default_snapshot(props)
    if prop == "textLengthLimit":
        return {"exists": True, "value": {"enabled": props.get("showLimitHint", False), "maxLength": props.get("textMaxLength", 200)}} if "showLimitHint" in props or "textMaxLength" in props else {"exists": False}
    return None


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    props = node.get("props", {})
    if prop == "defaultValue":
        return {"exists": True, "value": {"mode": "undefined"}}
    if prop == "textLengthLimit":
        return {"exists": True, "value": {"enabled": False, "maxLength": props.get("textMaxLength", 200)}}
    return None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "defaultValue":
        validate_default(value, "string")
    elif prop == "textLengthLimit":
        if isinstance(value, dict):
            validate_schema(value, {"type": "object", "properties": {"enabled": {"const": False}, "maxLength": _LENGTH_SCHEMA}, "required": ["enabled"], "additionalProperties": False})
        else:
            validate_schema(value, _LENGTH_SCHEMA)
    else:
        return False
    return True


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    props, value = node["props"], after.get("value")
    if prop == "defaultValue":
        return simulate_default(props, value)
    if prop == "textLengthLimit":
        enabled = not isinstance(value, dict)
        props["showLimitHint"] = enabled
        if enabled:
            props["textMaxLength"] = value
        elif "maxLength" in value:
            props["textMaxLength"] = value["maxLength"]
        return ["成组更新计数器与输入长度限制；关闭时保留历史阈值"]
    return None


def normalize_copy(prop: str, value: Any) -> Any:
    if prop == "textLengthLimit" and isinstance(value, dict) and value.get("enabled") is True:
        return value.get("maxLength")
    return value


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "textLengthLimit":
        expected = after["value"]
        return actual == after if isinstance(expected, dict) else actual.get("value", {}).get("enabled") is True and actual["value"].get("maxLength") == expected
    return actual == after


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop not in {"textLengthLimit", "showLimitHint", "textMaxLength", "defaultValue"} or props.get("showLimitHint") is not True:
        return
    maximum = props.get("textMaxLength", 200)
    validate_schema(maximum, _LENGTH_SCHEMA)
    default = default_snapshot(props).get("value", {})
    if default.get("mode") == "custom" and isinstance(default.get("value"), str):
        length = len(default["value"].encode("utf-16-le", errors="surrogatepass")) // 2
        if length > maximum:
            reject("INVALID_DEFAULT_RANGE", "默认文本超过输入长度限制。")


def dependencies(prop: str) -> tuple[str, ...]:
    return ("textLengthLimit", "showLimitHint", "textMaxLength") if prop == "defaultValue" else ()
