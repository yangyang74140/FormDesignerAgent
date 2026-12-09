"""Static CascaderSelect trees and path defaults; never flat choice identities."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
import math
from typing import Any, Mapping

from ..common import PropertyRule, boolean, enum, string
from ..validation import Rejected, reject, validate_schema
from ._shared.display_formats import tree_default, tree_options

SEGMENT_SCHEMA = {"type": ["string", "number"]}
PATH_SCHEMA = {"type": "array", "maxItems": 16, "items": SEGMENT_SCHEMA}
DEFAULT_SCHEMA = {"anyOf": [PATH_SCHEMA, {"type": "array", "maxItems": 1000, "items": PATH_SCHEMA}, {"type": "null"}]}
PROPERTIES = {
    "relatedField": PropertyRule(handler_required=True, label="选择关联表单字段", reset=None, has_reset=True, description="配置需要接口提供来源表单和字段资料，按当前约定暂缓 Agent 配置；当前值读取另受 query 授权；不接受手填 ID 或 JSON。set/clear/reset/copy 均在本组件 hook 明确拒绝，不同步表单 relatedFields"),
    "placeholder": string(default="请选择", has_default=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "showSearch": boolean(default=False, has_default=True, label="显示搜索", aliases=("搜索",), description="PC 下拉是否显示搜索，默认 false；移动端抽屉始终提供搜索，不消费该开关；当前属性操作仅 PC Flow"),
    "allowClear": boolean(default=True, has_default=True, label="清除按钮", aliases=("允许清除",), description="默认 true，PC 运行时清除发出 undefined，不改变默认值配置；reset 恢复 true。当前移动端组件未读取该键，不声称移动清除按钮已接入"),
    "multiple": boolean(reset=True, has_reset=True, label="开启单选", aliases=("单选模式",), options=((False, "开启单选"), (True, "关闭单选（多选）")), description="面板 BoolSetter 使用 inverseValue：开启单选必须提交 multiple=false，关闭提交 true；默认模板 true 为多选。历史缺键运行时按单选，不等于模板默认多选；已有非空默认值时先单独清空，再切换模式及设置默认路径，不自动截断或迁移"),
    "options": PropertyRule(handler_required=True, saved_lock=True, value_format=tree_options(), label="数据源", aliases=("级联数据源", "级联选项"), description="静态嵌套树 {dataSource:[{label,value,children?}]}，不是远程数据源；value 为字符串或有限数字，无 primaryKey/activeKey。Agent 限深16层、总计1000节点，同级值按字符串比较唯一；保留已有节点路径、业务值、未知元数据及容器附加键，不删除或改绑已有节点；已有元数据可省略或原样回传，不可改写，执行载荷只含可编辑树结构，候选与宿主从快照保留元数据；可新增有界静态节点。需要宿主专用树处理器和有界 schema，不能使用平面 option-patches.v1；完整树仅用于已有节点属性，不扩展新增七槽位"),
    "defaultValue": PropertyRule(DEFAULT_SCHEMA, default=[], has_default=True, value_format=tree_default(), label="默认值", aliases=("默认路径",), handler_required=True, description="单选为一条真实完整叶子路径，multiple=true 多选为唯一叶子路径数组；允许字符串和有限数字，保留真实 value 类型。面板默认值始终只选叶子，即使 changeOnSelect=true 也不允许中间节点默认值；clear 写 null，reset 恢复模板空数组 []，不写 defaultValueConfig 或 activeKey；依赖最终数据源和单多选模式"),
    "changeOnSelect": boolean(default=False, has_default=True, aliases=('允许选择中间层级',), label="允许选择中间节点", description="隐藏布尔配置，确认卡采用真实宿主语义目录中文名；模板和 PC/移动 Renderer 消费，默认 false，仅运行时选择允许中间节点；不放宽默认值 setter 的叶子限制"),
    "multipleContentDisplay": enum(["space", "wrap"], default="space", has_default=True, label="multipleContentDisplay", description="无本组件面板标准中文名；移动端隐藏展示配置，wrap 逐项换行，否则使用共用可展开显示。PC CascaderSelect 不消费该键，当前 PC Flow 属性路径明确拒绝配置；不是当前可写枚举"),
    "functionFormula": PropertyRule(handler_required=True, reset=None, has_reset=True, label="functionFormula", description="无本组件面板标准中文名；共享运行时读取的隐藏公式配置，配置需要函数资料接口，按当前约定暂缓，不接受手填公式或 JSON 绕过；非本组件静态默认值"),
}


def _deferred(prop: str) -> None:
    if prop == "multipleContentDisplay":
        reject("PROPERTY_MODE_UNSUPPORTED", "multipleContentDisplay 仅移动端消费，当前 PC Flow 属性路径不支持配置。")
    if prop in {"relatedField", "functionFormula"}:
        reject("INTERFACE_CONFIGURATION_DEFERRED", "该属性依赖接口，当前暂不支持通过 Agent 配置；不能手填字段 ID、公式或 JSON 绕过。")


def _segment(value: Any) -> bool:
    return (type(value) is str and bool(value)) or (type(value) in (int, float) and math.isfinite(value))


def _json(value: Any, depth: int = 0) -> bool:
    if depth > 64:
        return False
    if value is None or type(value) in (str, bool):
        return True
    if type(value) in (int, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_json(item, depth + 1) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and key not in {"__proto__", "prototype", "constructor"} and _json(item, depth + 1) for key, item in value.items())
    return False


def _key(value: str | int | float) -> str:
    if type(value) is str:
        return value
    if value == 0:
        return "0"
    absolute = abs(value)
    if 1e-6 <= absolute < 1e21:
        return format(Decimal(str(value)), "f").rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    return repr(float(value)).replace("e-0", "e-").replace("e+0", "e+")


def _same_value(left: Any, right: Any) -> bool:
    return left == right and ((type(left) is str and type(right) is str) or
                              (type(left) in (int, float) and type(right) in (int, float)))


def _tree(items: Any) -> dict[tuple[str, ...], Mapping[str, Any]]:
    result: dict[tuple[str, ...], Mapping[str, Any]] = {}

    def walk(level: Any, prefix: tuple[str, ...]) -> None:
        if not isinstance(level, list) or len(prefix) >= 16 and level:
            reject("INVALID_CASCADER_OPTIONS", "级联数据源必须为有界 children 树，最多16层。")
        siblings = set()
        for item in level:
            if not isinstance(item, dict) or not _segment(item.get("value")) or not isinstance(item.get("label"), (str, int, float)) or type(item.get("label")) is bool or not _json(item):
                reject("INVALID_CASCADER_OPTIONS", "级联节点必须有显示 label 和非空字符串或有限数字 value；不接受平面选项补丁或任意对象。")
            key = _key(item["value"])
            if key in siblings:
                reject("INVALID_CASCADER_OPTIONS", "级联同级 value 按运行时字符串匹配，必须唯一。")
            siblings.add(key)
            path = (*prefix, key)
            result[path] = item
            if len(result) > 1000:
                reject("INVALID_CASCADER_OPTIONS", "级联数据源最多1000节点。")
            if "disabled" in item and type(item["disabled"]) is not bool:
                reject("INVALID_CASCADER_OPTIONS", "级联节点 disabled 必须为布尔值。")
            if "children" in item:
                walk(item["children"], path)
    walk(items, ())
    return result


def _options(node: Mapping[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
    props = node.get("props", {})
    for key in ("options", "customOption"):
        raw = props.get(key)
        if isinstance(raw, list):
            return raw, raw
        if isinstance(raw, dict) and isinstance(raw.get("dataSource"), list):
            return raw, raw["dataSource"]
    reject("MISSING_CASCADER_OPTIONS", "缺少真实级联树快照，不能根据标签、叶值或平面选项猜路径。")


def _new_options(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict) or set(value) != {"dataSource"}:
        reject("INVALID_CASCADER_OPTIONS", "数据源仅接受 {dataSource:[嵌套节点]}，不接受平面 options 补丁、远程配置或额外容器指令。")
    _tree(value["dataSource"])
    return value["dataSource"]


TREE_EDIT_KEYS = frozenset({"label", "value", "children", "disabled"})


def _previous_tree(node: Mapping[str, Any]) -> dict[tuple[str, ...], Mapping[str, Any]]:
    try:
        return _tree(_options(node)[1])
    except Rejected as error:
        if error.code != "MISSING_CASCADER_OPTIONS":
            raise
        return {}


def _editable_tree(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: _editable_tree(value) if key == "children" else deepcopy(value)
             for key, value in item.items() if key in TREE_EDIT_KEYS} for item in items]


def _unchanged_metadata(incoming: Mapping[str, Any], previous: Mapping[str, Any], editable: set[str] | frozenset[str]) -> None:
    for key in set(incoming) - editable:
        if (key not in previous or not _json(incoming[key])
                or json.dumps(incoming[key], sort_keys=True, ensure_ascii=False) != json.dumps(previous[key], sort_keys=True, ensure_ascii=False)):
            reject("CASCADER_METADATA_CHANGED", "已有级联元数据只能原样保留，新增节点不能夹带元数据或接口配置。")


def _input_tree(node: Mapping[str, Any], value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict) or "dataSource" not in value:
        return _new_options(value)
    raw = node.get("props", {}).get("options")
    _unchanged_metadata(value, raw if isinstance(raw, dict) else {}, {"dataSource"})
    items = _new_options({"dataSource": value["dataSource"]})
    previous = _previous_tree(node)
    for path, item in _tree(items).items():
        _unchanged_metadata(item, previous.get(path, {}), TREE_EDIT_KEYS)
    return _editable_tree(items)


def _preserve_tree(items: list[dict[str, Any]], previous: Mapping[tuple[str, ...], Mapping[str, Any]],
                   prefix: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    result = []
    for item in items:
        path = (*prefix, _key(item["value"]))
        metadata = {key: deepcopy(value) for key, value in previous.get(path, {}).items() if key not in TREE_EDIT_KEYS}
        result.append({**metadata, **deepcopy(item), **({"children": _preserve_tree(item["children"], previous, path)}
                      if "children" in item else {})})
    return result


def _validate_paths(node: Mapping[str, Any], value: Any) -> None:
    if value is None or value == []:
        return
    validate_schema(value, DEFAULT_SCHEMA)
    _, items = _options(node)
    _tree(items)
    multiple = node.get("props", {}).get("multiple") is True
    if multiple:
        if not isinstance(value, list) or not all(isinstance(path, list) for path in value):
            reject("INVALID_CASCADER_DEFAULT", "多选默认值必须是完整叶子路径数组，不能提交平面叶值。")
        paths = value
    else:
        if not isinstance(value, list) or not all(_segment(segment) for segment in value):
            reject("INVALID_CASCADER_DEFAULT", "单选默认值必须是一条完整叶子路径。")
        paths = [value]
    seen = set()
    for path in paths:
        if not path or not all(_segment(segment) for segment in path):
            reject("INVALID_CASCADER_DEFAULT", "默认路径不得为空或包含无效值。")
        identity = tuple(_key(segment) for segment in path)
        if identity in seen:
            reject("INVALID_CASCADER_DEFAULT", "多选默认路径不能重复。")
        seen.add(identity)
        level = items
        for segment in path:
            match = next((item for item in level if _same_value(item["value"], segment)), None)
            if match is None or match.get("disabled") is True:
                reject("INVALID_CASCADER_DEFAULT", "默认路径必须逐级引用已启用节点的真实业务 value，保留原类型。")
            level = match.get("children", [])
        if level:
            reject("INVALID_CASCADER_DEFAULT", "默认值只允许完整叶子路径，changeOnSelect 不放宽默认值限制。")


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "options":
        props = node.get("props", {})
        return {"exists": "options" in props, **({"value": deepcopy(props["options"])} if "options" in props else {})}
    if prop == "multiple":
        props = node.get("props", {})
        return {"exists": "multiple" in props, **({"value": deepcopy(props["multiple"])} if "multiple" in props else {})}
    return None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "options":
        return {"dataSource": _input_tree(node, value)}
    return value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "options":
        reject("CASCADER_COPY_UNSUPPORTED", "级联数据源含节点路径身份，不能跨字段整体复制；请明确受控静态树修改。")
    return value


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    if prop == "defaultValue":
        return {"exists": True, "value": None}
    if prop in {"options", "multiple"}:
        reject("CLEAR_UNSUPPORTED", "数据源及单多选模式不支持通用清空；默认值可单独清空。")
    return None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop in {"options", "defaultValue"} and definition.get("handlerId") in {
        "scalar.v1", "access.v1", "option-patches.v1", "select-default.v1", "select-defaults.v1",
        "modeled-default.v1", "temporal-format.v1", "temporal-bound.v1", "weekdays.v1",
        "text-length.v1", "format-validation.v1", "numeric-range.v1", "selection-limit.v1",
    }:
        reject("MISSING_COMPOUND_HANDLER", "级联树及默认路径需要专用宿主处理器，不能使用平面选项或标量处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop == "options":
        _new_options(value)
        return True
    if prop == "defaultValue":
        _validate_paths(node, value)
        return True
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    props = node.setdefault("props", {})
    value = after.get("value")
    if prop == "options":
        items = _input_tree(node, value)
        preserved = _preserve_tree(items, _previous_tree(node))
        raw = props.get("options")
        props["options"] = {**(deepcopy(raw) if isinstance(raw, dict) else {}), "dataSource": preserved}
        return ["更新静态级联树，保留已有路径、业务值及未知元数据；不生成 primaryKey、activeKey 或远程配置"]
    if prop in {"multiple", "defaultValue", "changeOnSelect"}:
        if not after["exists"]:
            reject("UNSET_UNSUPPORTED", "级联模式、默认值和中间节点配置不支持通用删键。")
        props[prop] = deepcopy(value)
        if prop == "defaultValue":
            if props.get("defaultValueConfig") == "formula":
                reject("INTERFACE_CONFIGURATION_DEFERRED", "当前默认值为公式，公式配置依赖接口，暂不支持改写或清空公式。")
            return ["仅更新静态默认路径，不更改业务值类型、数据源或 defaultValueConfig"]
        return []
    return None


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop not in {"options", "multiple"}:
        return
    before = next(item for item in original if item["id"] == node["id"])
    old_default = before.get("props", {}).get("defaultValue")
    if prop == "multiple":
        if (before.get("props", {}).get("multiple") is True) != value and old_default not in (None, []):
            reject("CASCADER_DEFAULT_CLEAR_REQUIRED", "切换单多选前请先单独清空默认值，再设置新模式及默认路径；当前不自动截断或迁移。", True)
        return
    if old_default not in (None, []):
        try:
            old_default_candidate = deepcopy(node)
            old_default_candidate["props"]["multiple"] = before.get("props", {}).get("multiple") is True
            _validate_paths(old_default_candidate, old_default)
        except Rejected:
            reject("CASCADER_DEFAULT_CLEAR_REQUIRED", "数据源修改会使现有默认路径失效，请先单独清空默认值；不能让勾选子集隐式丢失默认项。", True)
    try:
        _, previous = _options(before)
    except Rejected as error:
        if error.code != "MISSING_CASCADER_OPTIONS":
            raise
        previous = []
    old, new = _tree(previous), _tree(_options(node)[1])
    for path, item in old.items():
        updated = new.get(path)
        if updated is None:
            reject("CASCADER_REFERENCE_CHECK_REQUIRED", "删除、改值或移动已有级联节点需要引用检查，当前属性路径不开放。")
        if not _same_value(updated["value"], item["value"]):
            reject("CASCADER_IDENTITY_CHANGED", "不能改变已有级联节点业务 value 的类型或值。")
        for key in (set(item) | set(updated)) - {"label", "children", "disabled"}:
            if (key in item) != (key in updated) or item.get(key) != updated.get(key):
                reject("CASCADER_METADATA_CHANGED", "已有级联节点未知元数据必须原样保留。")
    for path, item in new.items():
        if path not in old and set(item) - {"label", "value", "children", "disabled"}:
            reject("CASCADER_METADATA_CHANGED", "新增级联节点只接受有界静态 label/value/children/disabled，不接受接口或未知配置。")


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop in {"options", "multiple", "defaultValue"}:
        props = node.get("props", {})
        if "multiple" in props and type(props["multiple"]) is not bool:
            reject("INVALID_VALUE", "multiple 必须为布尔值。")
        if props.get("defaultValueConfig") == "formula":
            reject("INTERFACE_CONFIGURATION_DEFERRED", "级联默认值公式依赖接口，当前暂不支持修改其数据源、模式或默认值。")
        _validate_paths(node, props.get("defaultValue"))


def dependencies(prop: str) -> tuple[str, ...]:
    return ("options", "multiple") if prop == "defaultValue" else ()


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "options" and isinstance(after.get("value"), dict):
        raw = actual.get("value")
        if actual.get("exists") is not True or not isinstance(raw, dict) or not isinstance(raw.get("dataSource"), list):
            return False
        return _editable_tree(raw["dataSource"]) == _editable_tree(after["value"].get("dataSource", []))
    return actual == after
