"""Static CascaderSelect trees and path defaults; never flat choice identities."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
import math
import re
from typing import Any, Mapping

from ..common import PropertyRule, boolean, enum, string
from ..validation import Rejected, reject, validate_schema
from ._shared.display_formats import tree_default, tree_options

SEGMENT_SCHEMA = {"type": ["string", "number"]}
PATH_SCHEMA = {"type": "array", "maxItems": 16, "items": SEGMENT_SCHEMA}
DEFAULT_SCHEMA = {"anyOf": [PATH_SCHEMA, {"type": "array", "maxItems": 1000, "items": PATH_SCHEMA}, {"type": "null"}]}
RELATED_FIELD_COMPONENT = "CascaderSelect"
TREE_STRUCTURE_RULE = (
    "CascaderSelect 的 props 使用 options；\n"
    "options.dataSource 中的树节点使用 children；\n"
    "禁止把树节点的 children 改成 options。\n"
    "树节点仅可配置label/value/children/disabled；options只属于组件属性层，不是树节点的子级键。"
    "生成、结构修复和回答解释都保留已明确的label、value、层级及顺序，不替换省市、不增删节点或添加接口请求。"
    "修复只能处理具体错误，不能统一或重命名合法树字段；已有元数据由Python原样保留，不在新节点添加。"
)

PROPERTIES = {
    "placeholder": string(default="请选择", has_default=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "showSearch": boolean(default=False, has_default=True, label="显示搜索", aliases=("搜索",), description="PC 下拉是否显示搜索，默认 false；移动端抽屉始终提供搜索，不消费该开关；当前属性操作仅 PC Flow"),
    "allowClear": boolean(default=True, has_default=True, label="清除按钮", aliases=("允许清除",), description="默认 true，PC 运行时清除发出 undefined，不改变默认值配置；reset 恢复 true。当前移动端组件未读取该键，不声称移动清除按钮已接入"),
    "multiple": boolean(reset=True, has_reset=True, label="开启单选", aliases=("单选模式",), options=((False, "开启单选"), (True, "关闭单选（多选）")), description="面板 BoolSetter 使用 inverseValue：开启单选必须提交 multiple=false，关闭提交 true；默认模板 true 为多选。历史缺键运行时按单选，不等于模板默认多选；已有非空默认值时先单独清空，再切换模式及设置默认路径，不自动截断或迁移"),
    "options": PropertyRule(handler_required=True, editable_after_save=True, value_format=tree_options(), label="数据源", aliases=("级联数据源", "级联选项"), description=TREE_STRUCTURE_RULE + "静态树 {dataSource:[{label,value,children?,disabled?}]}，不需要接口，不使用平面数字编码或primaryKey补丁。限16层、1000节点，同级value按字符串匹配唯一，保留真实值类型。仅set最终树，空dataSource清空；无入库及受影响引用时可新增、删除、排序或整体替换。入库字段禁止破坏原路径、value类型或叶子身份，不迁移业务记录；显式锁及引用保护保留。已有同路径同值节点元数据可省略或原样回传，容器附加键原样保留，新节点不能夹带未登记静态属性。必须structured-options.v2：实际树变化与默认值清空null为同一确认动作，内容未变不清空；默认值clear授权、显式锁及公式同样复验，不同时设置新默认值。完整树用于已有属性及已授权原子转换，不扩大普通新增或其他组件。"),
    "defaultValue": PropertyRule(DEFAULT_SCHEMA, default=[], has_default=True, value_format=tree_default(), label="默认值", aliases=("默认路径",), handler_required=True, description="单选为一条真实完整叶子路径，multiple=true 多选为唯一叶子路径数组；允许字符串和有限数字，保留真实 value 类型。面板默认值始终只选叶子，即使 changeOnSelect=true 也不允许中间节点默认值；clear 写 null，reset 恢复模板空数组 []，不写 defaultValueConfig 或 activeKey；依赖最终数据源和单多选模式"),
    "changeOnSelect": boolean(default=False, has_default=True, aliases=('允许选择中间层级',), label="允许选择中间节点", description="隐藏布尔配置，确认卡采用真实宿主语义目录中文名；模板和 PC/移动 Renderer 消费，默认 false，仅运行时选择允许中间节点；不放宽默认值 setter 的叶子限制"),
    "multipleContentDisplay": enum(["space", "wrap"], default="space", has_default=True, label="multipleContentDisplay", description="无本组件面板标准中文名；移动端隐藏展示配置，wrap 逐项换行，否则使用共用可展开显示。PC CascaderSelect 不消费该键，当前 PC Flow 属性路径明确拒绝配置；不是当前可写枚举"),
    "functionFormula": PropertyRule(handler_required=True, reset=None, has_reset=True, label="functionFormula", description="无本组件面板标准中文名；共享运行时读取的隐藏公式配置，配置需要函数资料接口，按当前约定暂缓，不接受手填公式或 JSON 绕过；非本组件静态默认值"),
}


def _deferred(prop: str) -> None:
    if prop == "multipleContentDisplay":
        reject("PROPERTY_MODE_UNSUPPORTED", "multipleContentDisplay 仅移动端消费，当前 PC Flow 属性路径不支持配置。")
    if prop == "functionFormula":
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


def _same_json(left: Any, right: Any) -> bool:
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_same_json(value, right[key]) for key, value in left.items())
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_same_json(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right or (
        type(left) in (int, float) and type(right) in (int, float) and left == right)


def _invalid_options(path, actual, expected, message, *, code="INVALID_CASCADER_OPTIONS", rule=None):
    error = Rejected(code, f"{message} 位置：{path}。\n{rule or TREE_STRUCTURE_RULE}")
    error.diagnostic = {"code": error.code, "path": path, "actual": deepcopy(actual), "expected": expected}
    raise error


def _tree(items: Any) -> dict[tuple[str, ...], Mapping[str, Any]]:
    result: dict[tuple[str, ...], Mapping[str, Any]] = {}

    def walk(level: Any, prefix: tuple[str, ...], location: str) -> None:
        if not isinstance(level, list) or len(prefix) >= 16 and level:
            _invalid_options(location, level, "array，最多16层children树", "级联数据源必须为有界 children 树")
        siblings = set()
        for index, item in enumerate(level):
            current = f"{location}[{index}]"
            if not isinstance(item, dict):
                _invalid_options(current, item, "{label,value,children?,disabled?}", "级联节点必须为对象")
            if "options" in item:
                _invalid_options(current + ".options", item["options"], "children", "级联节点不能使用options表示子级")
            if not _segment(item.get("value")):
                _invalid_options(current + ".value", item.get("value"), "非空字符串或有限数字", "级联节点value无效")
            if not isinstance(item.get("label"), (str, int, float)) or type(item.get("label")) is bool or not _json(item.get("label")):
                _invalid_options(current + ".label", item.get("label"), "字符串或有限数字", "级联节点label无效")
            key = _key(item["value"])
            if key in siblings:
                _invalid_options(current + ".value", item["value"], "同级value按字符串匹配唯一", "级联同级value重复")
            siblings.add(key)
            path = (*prefix, key)
            result[path] = item
            if len(result) > 1000:
                _invalid_options(current, item, "总节点数不超过1000", "级联数据源过大")
            if "disabled" in item and type(item["disabled"]) is not bool:
                _invalid_options(current + ".disabled", item["disabled"], "boolean", "级联节点disabled类型错误")
            if not _json(item):
                _invalid_options(current, item, "有限、安全JSON对象", "级联节点包含非法内容")
            if "children" in item:
                walk(item["children"], path, current + ".children")
    walk(items, (), "$.dataSource")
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
        _invalid_options("$", value, "{dataSource:[{label,value,children?,disabled?}]}",
                         "数据源不接受平面options补丁、远程配置或额外容器指令")
    _tree(value["dataSource"])
    return value["dataSource"]


TREE_EDIT_KEYS = frozenset({"label", "value", "children", "disabled"})
OPTION_FILL_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["entries"],
    "properties": {"entries": {"type": "array", "maxItems": 1000, "items": {
        "type": "object", "additionalProperties": False, "required": ["label", "value", "parent"],
        "properties": {
            "label": {"type": ["string", "number"]},
            "value": {"type": ["string", "number"], "minLength": 1},
            "parent": {"type": ["integer", "null"], "minimum": 0, "maximum": 999},
            "disabled": {"type": "boolean"},
        },
    }}},
}
OPTION_FILL_RULE = (
    "CascaderSelect数据源只填固定槽位{entries:[{label,value,parent,disabled?}]}，不直接生成最终数据源JSON。"
    "entries是完整目标选项的扁平列表，按父项在前、同级业务顺序排列；parent是父项在entries中的从0开始序号，根项填null。"
    "每项只填名称label、真实保存值value、父项序号parent及明确的布尔disabled，不填children、dataSource、元数据或执行指令。"
    "Python按固定模板组装options.dataSource及children，并生成最终动作；清空填{entries:[]}，不是clear操作。"
    "规划填写当前item.cascader_options，不把数据源放confirmed；当前生成或回答填写options的value，转换填写props.options，均使用同一填空格式。"
    "草稿续改更新数据源动作时payload.value填写槽位，更新级联转换动作时payload.props.options填写槽位；其他标准动作参数保持。"
    "保留明确名称、保存值类型、父子关系和同级顺序；已有元数据由Python按真实快照保留。"
    "缺少业务信息走原生问题澄清，不让用户填写槽位、JSON或内部序号。修复不能替换、增删或重排已明确选项。"
)


def assemble_option_fill(value, *, path="$"):
    """Only this template constructs a model-supplied option tree."""
    try:
        validate_schema(value, OPTION_FILL_SCHEMA)
    except Rejected:
        _invalid_options(path, {"invalid": True}, "{entries:[{label,value,parent,disabled?}]}",
                         "级联数据源必须填写固定槽位，不能直接生成数据源树",
                         code="INVALID_CASCADER_FILL", rule=OPTION_FILL_RULE)
    roots, nodes, depths, siblings = [], [], [], {}
    for index, entry in enumerate(value["entries"]):
        parent = entry["parent"]
        location = f"{path}.entries[{index}]"
        if parent is not None and (type(parent) is not int or not 0 <= parent < index):
            _invalid_options(location + ".parent", parent, "null或先前父项的整数序号",
                             "父项必须先于子项，不允许悬空、自引用或循环",
                             code="INVALID_CASCADER_FILL", rule=OPTION_FILL_RULE)
        depth = 1 if parent is None else depths[parent] + 1
        if depth > 16:
            _invalid_options(location + ".parent", parent, "最多16层", "级联填空超出层级限制",
                             code="INVALID_CASCADER_FILL", rule=OPTION_FILL_RULE)
        key = _key(entry["value"])
        if key in siblings.setdefault(parent, set()):
            _invalid_options(location + ".value", entry["value"], "同级value按字符串匹配唯一",
                             "级联同级保存值重复", code="INVALID_CASCADER_FILL", rule=OPTION_FILL_RULE)
        siblings[parent].add(key)
        node = {"label": deepcopy(entry["label"]), "value": deepcopy(entry["value"])}
        if "disabled" in entry:
            node["disabled"] = entry["disabled"]
        (roots if parent is None else nodes[parent].setdefault("children", [])).append(node)
        nodes.append(node)
        depths.append(depth)
    result = {"dataSource": roots}
    _tree(roots)
    return result


def protect_option_fill(value, baseline, *, path, key):
    entries = value.get("entries") if isinstance(value, dict) else None
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return
    if key not in baseline:
        baseline[key] = deepcopy(entries)
        return
    previous = baseline[key]
    if len(previous) != len(entries):
        _invalid_options(path + ".entries", {"changed": True}, "保留原选项数量和顺序",
                         "填空修复不能增删选项", code="CASCADER_REPAIR_CHANGED", rule=OPTION_FILL_RULE)
    for index, (old, new) in enumerate(zip(previous, entries)):
        for member in ("label", "value", "parent", "disabled"):
            valid = (member in old and (
                member == "label" and type(old[member]) in (str, int, float) and _json(old[member])
                or member == "value" and _segment(old[member])
                or member == "disabled" and type(old[member]) is bool
                or member == "parent" and (old[member] is None or type(old[member]) is int and 0 <= old[member] < index)))
            if valid and (member not in new or not _same_json(old[member], new[member])):
                _invalid_options(f"{path}.entries[{index}].{member}", {"changed": True}, "保留原明确值及同级顺序",
                                 "填空修复不能改写已明确选项", code="CASCADER_REPAIR_CHANGED", rule=OPTION_FILL_RULE)
            if member == "disabled" and member not in old and member in new:
                _invalid_options(f"{path}.entries[{index}].disabled", {"changed": True}, "保留原始存在性",
                                 "填空修复不能增加未要求配置", code="CASCADER_REPAIR_CHANGED", rule=OPTION_FILL_RULE)


def option_fill(value):
    """Project trusted snapshot/compiler values into the same model-facing slots."""
    items = value if isinstance(value, list) else value.get("dataSource") if isinstance(value, dict) else None
    _tree(items)
    entries = []

    def walk(level, parent):
        for node in level:
            index = len(entries)
            entry = {"label": deepcopy(node["label"]), "value": deepcopy(node["value"]), "parent": parent}
            if "disabled" in node:
                entry["disabled"] = node["disabled"]
            entries.append(entry)
            walk(node.get("children", []), index)
    walk(items, None)
    return {"entries": entries}


def preserve_empty_children(value, node):
    previous = _previous_tree(node)

    def walk(items, prefix=(), same_parent=True):
        for item in items:
            path = (*prefix, _key(item["value"]))
            old = previous.get(path, {})
            same_path = same_parent and _same_value(item["value"], old.get("value"))
            if same_path and old.get("children") == [] and "children" not in item:
                item["children"] = []
            walk(item.get("children", []), path, same_path)
    walk(value["dataSource"])


def prepare_property_plan(item, node):
    if item["operation"] != "property_changes" or not node or node.get("componentName") != "CascaderSelect":
        return
    for entry in item.get("confirmed", []):
        if entry["property"] == "options" and isinstance(entry["value"], list):
            entry["value"] = {"dataSource": deepcopy(entry["value"])}


def native_option_children(value, node, host, *, path, conversion=False):
    """Validate assembled trees and return only their exact option children paths."""
    from ...properties import _definition, _policy
    if conversion:
        from ...conversion import CONVERSION_CONTRACT, conversion_definition
        from ...host import require_component
        from ...modes import require_flow
        from ...persistence import require_replaceable
        require_flow(host, properties=True)
        require_replaceable(node, host)
        caps = host["capabilities"]
        grant = caps.get("componentConversion", {})
        policy = host.get("nodePolicies", caps.get("nodePolicies", {})).get(node["id"], {})
        if (grant.get("contractVersion") != CONVERSION_CONTRACT or grant.get("atomic") is not True
                or "form.convert_component" not in caps.get("actions", []) or policy.get("canConvert") is not True):
            reject("CONVERSION_UNSUPPORTED", "本轮未授权此节点的原子组件转换。")
        if (policy.get("canModify") is False or "options" in policy.get("lockedProperties", [])
                or "options" in policy.get("readOnlyProperties", [])):
            reject("PROPERTY_READ_ONLY", "级联转换数据源已被宿主锁定。")
        require_component("CascaderSelect", caps, context=host, creation=True)
        definition = conversion_definition("CascaderSelect", "options", host)
    else:
        definition = _definition(node, "options", host["capabilities"], host)
        _policy(node, "options", definition, host)
        if "set" not in definition.get("operations", []):
            reject("OPERATION_UNSUPPORTED", "本轮未授权设置级联数据源。")
    validate_handler("options", definition)
    # Plans may preserve a bare option list; executable fragments still require dataSource.
    candidate = {"dataSource": value} if isinstance(value, list) and not conversion else value
    try:
        if conversion:
            validate_conversion_options(candidate)
            editable = candidate
        else:
            editable = normalize_set(node, "options", candidate)
        validate_schema(editable, definition["valueSchema"])
    except Rejected as error:
        if hasattr(error, "diagnostic"):
            suffix = error.diagnostic["path"][1:]
            if isinstance(value, list) and suffix.startswith(".dataSource"):
                suffix = suffix[len(".dataSource"):]
            error.diagnostic["path"] = path + suffix
        raise
    owned = set()

    def walk(items, location):
        for index, item in enumerate(items):
            if "children" in item:
                child_path = (*location, index, "children")
                owned.add(child_path)
                walk(item["children"], child_path)
    walk(candidate["dataSource"], () if isinstance(value, list) else ("dataSource",))
    return owned


def property_fragment_schema(prop, node, host):
    if prop != "options":
        return None
    from ...properties import _definition
    definition = _definition(node, prop, host["capabilities"], host)
    return {**deepcopy(definition["valueSchema"]),
            "description": TREE_STRUCTURE_RULE + "已有元数据可省略，由Python按原路径原样保留。"}


def prepare_property_fragment(entries, item, group, node):
    values = {}
    for index, entry in enumerate(entries):
        slots = entry.get("slots") if isinstance(entry, dict) else None
        if (not isinstance(slots, dict) or entry.get("capability") != "form.property.change"
                or slots.get("node_id") != item.get("node_id") or slots.get("property") != "options"
                or "options" not in group or slots.get("operation") != "set" or "value" not in slots):
            continue
        try:
            values["options"] = normalize_set(node, "options", slots["value"])
        except Rejected as error:
            if hasattr(error, "diagnostic"):
                error.diagnostic["path"] = (f"$.plan_items[{index}].slots.value"
                                            + error.diagnostic["path"][1:])
            raise
    return values


def protect_property_repairs(ir, baseline, item, group):
    if "options" not in group or not isinstance(ir, dict) or not isinstance(ir.get("plan_items"), list):
        return
    candidates = []
    for index, entry in enumerate(ir["plan_items"]):
        slots = entry.get("slots") if isinstance(entry, dict) else None
        if (not isinstance(slots, dict) or entry.get("capability") != "form.property.change"
                or slots.get("node_id") != item.get("node_id") or slots.get("property") != "options"
                or slots.get("operation") != "set" or not isinstance(slots.get("value"), dict)
                or not isinstance(slots["value"].get("dataSource"), list)):
            continue
        candidates.append((index, slots))
    if not baseline:
        if len(candidates) == 1:
            baseline["slots"] = deepcopy(candidates[0][1])
        return
    expected = baseline["slots"]
    if (len(candidates) != 1 or any(not _same_json(expected.get(key), candidates[0][1].get(key))
            for key in ("node_id", "property", "operation", "selected"))):
        _invalid_options("$.plan_items", {"matches": len(candidates)}, "保留原数据源动作及其目标、操作和勾选",
                         "级联结构修复不能删除或替换原动作", code="CASCADER_REPAIR_CHANGED")
    index, slots = candidates[0]

    def preserve(before, after, path, depth=0):
        if depth > 16:
            _invalid_options(path, {"depth": depth}, "最多16层children树", "级联修复原树超出层级限制")
        if not isinstance(before, list) or not isinstance(after, list) or len(before) != len(after):
            _invalid_options(path, {"changed": True}, "保留节点数量、父子关系和顺序",
                             "级联结构修复不能增删或重排节点", code="CASCADER_REPAIR_CHANGED")
        for position, (old, new) in enumerate(zip(before, after)):
            current = f"{path}[{position}]"
            if not isinstance(old, dict) or not isinstance(new, dict):
                _invalid_options(current, {"changed": True}, "保留原级联节点", "无法无损修复级联节点")
            for key in ("label", "value", "disabled"):
                if key in old and not _same_json(old[key], new.get(key)):
                    _invalid_options(current + "." + key, {"changed": True}, "保留首次生成或确认的原值",
                                     "级联结构修复不能改写节点内容", code="CASCADER_REPAIR_CHANGED")
                if key == "disabled" and key not in old and key in new:
                    _invalid_options(current + ".disabled", {"exists": True}, "保留原始存在性",
                                     "级联修复不能添加未要求配置", code="CASCADER_REPAIR_CHANGED")
            children_key = "children" if "children" in old else "options" if "options" in old else None
            if children_key:
                preserve(old[children_key], new.get("children"), current + ".children", depth + 1)
            elif "children" in new:
                _invalid_options(current + ".children", {"changed": True}, "保留原子级结构",
                                 "级联修复不能猜测缺失子级", code="CASCADER_REPAIR_CHANGED")
    preserve(expected["value"]["dataSource"], slots["value"]["dataSource"],
             f"$.plan_items[{index}].slots.value.dataSource")


def validate_conversion_options(value):
    if not isinstance(value, dict) or set(value) != {"dataSource"}:
        _invalid_options("$", value, "{dataSource:[{label,value,children?,disabled?}]}", "转换数据源必须为静态树对象")
    _tree(value["dataSource"])

    def walk(items, path):
        for index, item in enumerate(items):
            current = f"{path}[{index}]"
            for key in item:
                if key not in TREE_EDIT_KEYS:
                    _invalid_options(f"{current}.{key}", item[key], sorted(TREE_EDIT_KEYS), "新级联节点含未登记静态属性；子级只能使用children")
            if "children" in item:
                walk(item["children"], current + ".children")
    walk(value["dataSource"], "$.dataSource")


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


def _unchanged_metadata(incoming: Mapping[str, Any], previous: Mapping[str, Any], editable: set[str] | frozenset[str],
                        *, path: str = "$") -> None:
    for index, key in enumerate(incoming, 1):
        if key not in editable and (key not in previous or not _json(incoming[key])
                or json.dumps(incoming[key], sort_keys=True, ensure_ascii=False)
                   != json.dumps(previous[key], sort_keys=True, ensure_ascii=False)):
            _invalid_options(f"{path}.<key#{index}>", {"type": type(incoming[key]).__name__},
                "已有元数据原样保留；新节点仅label/value/children/disabled",
                "数据源含未支持或被改写的静态属性；这不表示数据源需要接口", code="CASCADER_METADATA_CHANGED")


def _input_tree(node: Mapping[str, Any], value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict) or "dataSource" not in value:
        return _new_options(value)
    raw = node.get("props", {}).get("options")
    _unchanged_metadata(value, raw if isinstance(raw, dict) else {}, {"dataSource"})
    items = _new_options({"dataSource": value["dataSource"]})
    previous = _previous_tree(node)

    def check_metadata(level, prefix=(), location="$.dataSource", same_parent=True):
        for index, item in enumerate(level):
            path = (*prefix, _key(item["value"]))
            old = previous.get(path, {})
            same_path = same_parent and _same_value(item["value"], old.get("value"))
            current = f"{location}[{index}]"
            _unchanged_metadata(item, old if same_path else {}, TREE_EDIT_KEYS, path=current)
            if "children" in item:
                check_metadata(item["children"], path, current + ".children", same_path)
    check_metadata(items)
    return _editable_tree(items)


def _preserve_tree(items: list[dict[str, Any]], previous: Mapping[tuple[str, ...], Mapping[str, Any]],
                   prefix: tuple[str, ...] = (), same_parent: bool = True) -> list[dict[str, Any]]:
    result = []
    for item in items:
        path = (*prefix, _key(item["value"]))
        old = previous.get(path, {})
        same_path = same_parent and _same_value(item["value"], old.get("value"))
        metadata = {key: deepcopy(value) for key, value in old.items() if key not in TREE_EDIT_KEYS and same_path}
        result.append({**metadata, **deepcopy(item), **({"children": _preserve_tree(item["children"], previous, path, same_path)}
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
        stored = {key: deepcopy(props[key]) for key in ("options", "defaultValue") if key in props}
        return {"exists": bool(stored), **({"value": stored} if stored else {})}
    if prop == "multiple":
        props = node.get("props", {})
        return {"exists": "multiple" in props, **({"value": deepcopy(props["multiple"])} if "multiple" in props else {})}
    return None


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    if prop == "options":
        props = node.get("props", {})
        raw = props.get("options")
        if not (isinstance(raw, list) or isinstance(raw, dict) and isinstance(raw.get("dataSource"), list)) and props.get("customOption") is not None:
            reject("INVALID_SNAPSHOT", "级联数据源仍使用历史customOption，当前复合快照不包含此来源，不能静默重配；请先在设计器规范化数据源。")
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
    if prop == "options" and (definition.get("handlerId") != "structured-options.v2"
            or definition.get("storageKeys") != ["options", "defaultValue"]
            or definition.get("clearsDefaultOnOptionsChange") is not True):
        reject("MISSING_COMPOUND_HANDLER", "静态级联树重配需要宿主structured-options.v2及数据源变更原子清空默认值的真实授权。")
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


def _tree_changed(before: Mapping[str, Any], items: list[dict[str, Any]]) -> bool:
    try:
        previous = _options(before)[1]
    except Rejected as error:
        if error.code != "MISSING_CASCADER_OPTIONS":
            raise
        return True
    return not _same_json(_editable_tree(previous), _editable_tree(items))


def _destructive(old: Mapping[tuple[str, ...], Mapping[str, Any]],
                 new: Mapping[tuple[str, ...], Mapping[str, Any]]) -> bool:
    return any(path not in new or not _same_value(item["value"], new[path]["value"])
               or bool(item.get("children")) != bool(new[path].get("children"))
               for path, item in old.items())


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    props = node.setdefault("props", {})
    value = after.get("value")
    if prop == "options":
        items = _input_tree(node, value)
        changed = _tree_changed(node, items)
        if not changed:
            return []
        preserved = _preserve_tree(items, _previous_tree(node))
        raw = props.get("options")
        props["options"] = {**(deepcopy(raw) if isinstance(raw, dict) else {}), "dataSource": preserved}
        props["defaultValue"] = None
        return ["数据源变化将同时清空默认值；同一动作原子应用并整体撤销，不清除已填写或保存的业务数据"]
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
    if _tree_changed(before, value["dataSource"]) and node.get("props", {}).get("defaultValue") is not None:
        reject("CASCADER_DEFAULT_CONFLICT", "数据源变化必须同时清空默认值，不能在同一批中另设默认路径；请先应用数据源变更。")


def _assert_no_affected_references(node: Mapping[str, Any], context: Mapping[str, Any]) -> None:
    aliases = [value for value in (node.get("id"), node.get("props", {}).get("name"),
                                  node.get("props", {}).get("sourceFieldId"))
               if type(value) is str and value or type(value) in (int, float) and value != 0]

    def references(value: Any, formula: bool = False) -> bool:
        if isinstance(value, Mapping):
            return any(any(_same_value(key, alias) for alias in aliases)
                       or references(child, formula or "formula" in key.lower()) for key, child in value.items())
        if isinstance(value, list):
            return any(references(child, formula) for child in value)
        text = value.removeprefix("__FORMULA__") if isinstance(value, str) else ""
        return any(_same_value(value, alias) or isinstance(value, str) and (formula or value.startswith("__FORMULA__"))
                   and re.search(r"(?<!\w)" + re.escape(str(alias)) + r"(?!\w)", text) for alias in aliases)

    schema = context["currentSchema"]
    current = next((field for field in schema.get("fields", []) if field.get("id") == node["id"]), node)
    own_props = {key: value for key, value in current.get("props", {}).items()
                 if key not in {"label", "name", "sourceFieldId", "options", "defaultValue", "value"}}
    own_extra = {key: value for key, value in current.items() if key not in {"id", "componentName", "props"}}
    if (references({key: value for key, value in schema.items() if key != "fields"})
            or references(own_props) or references(own_extra)
            or references({key: context[key] for key in ("rules", "linkages") if key in context})
            or any(other.get("id") != node.get("id") and references(other) for other in schema.get("fields", []))):
        reject("CASCADER_REFERENCE_CHECK_REQUIRED", "其他字段、规则、关联、公式或未知配置仍引用此字段，不能安全删除、改值或改变级联路径；未修改业务记录。")


def simulate_transaction(node, prop, after, definition, original, candidate, context, candidate_schema):
    if prop != "options":
        return
    from ...persistence import binding_state
    from ...properties import _definition, _operation_allowed, _policy

    validate_handler(prop, definition)
    previous = next(item for item in original if item["id"] == node["id"])
    state = binding_state(previous, context)
    if state == "unknown":
        reject("FIELD_BINDING_UNKNOWN", "字段sourceFieldId无效，不能修改静态级联数据源。")
    host_stored = context.get("resolvedProperties", {}).get(node["id"], {}).get("options", {}).get("stored")
    if host_stored is not None and not _same_json(host_stored, snapshot(previous, "options")):
        reject("INVALID_RESOLVED_PROPERTY", "级联数据源快照必须同时保留当前数据源及默认值的原始存在性与值。")
    items = after["value"]["dataSource"]
    if not _tree_changed(previous, items):
        return
    if previous.get("props", {}).get("defaultValueConfig") == "formula":
        reject("INTERFACE_CONFIGURATION_DEFERRED", "当前默认值为公式，不能通过数据源变更绕过公式配置限制。")
    editing = context["capabilities"].get("propertyEditing", {})
    if "clear" not in editing.get("operations", []):
        reject("OPERATION_UNSUPPORTED", "本轮属性操作范围未授权同时清空默认值。")
    default_definition = _definition(previous, "defaultValue", context["capabilities"], context)
    _operation_allowed(default_definition, "clear")
    _policy(previous, "defaultValue", default_definition, context)
    validate_handler("defaultValue", default_definition)
    if default_definition.get("clearValue") is not None:
        reject("MISSING_COMPOUND_HANDLER", "级联数据源变更必须使用真实默认值清空null的语义。")
    if _destructive(_previous_tree(previous), _tree(items)):
        if state == "persisted":
            reject("SAVED_CASCADER_IDENTITY_LOCKED", "已入库级联字段不能删除、改值、换父级或改变旧叶子身份；需要先核验真实历史数据迁移，当前未修改记录。")
        _assert_no_affected_references(previous, context)


def validate_transaction(node, prop, changes, original, context, candidate_schema):
    if prop != "options":
        return
    previous = next(item for item in original if item["id"] == node["id"])
    if not _tree_changed(previous, _options(node)[1]):
        return
    if any(change["nodeId"] == node["id"] and change["property"] == "defaultValue"
           and change["after"].get("value") not in (None, []) for change in changes):
        reject("PROPERTY_CONFLICT", "数据源变化会清空默认值，不能在同一批另设非空默认路径；请先应用数据源变更。")
    if node.get("props", {}).get("defaultValue") is not None:
        reject("CASCADER_DEFAULT_CONFLICT", "数据源变化后的默认值必须为空。")
    if _destructive(_previous_tree(previous), _tree(_options(node)[1])):
        _assert_no_affected_references(previous, {**context, "currentSchema": candidate_schema})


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
        raw = actual.get("value", {}).get("options")
        if actual.get("exists") is not True or not isinstance(raw, (dict, list)):
            return False
        items = raw.get("dataSource") if isinstance(raw, dict) else raw
        return isinstance(items, list) and _same_json(_editable_tree(items), after["value"].get("dataSource", []))
    return actual == after
