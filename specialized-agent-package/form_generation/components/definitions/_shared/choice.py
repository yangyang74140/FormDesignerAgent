"""Choice-family defaults, option patches and identity-preserving candidates."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Mapping

from ...common import PropertyRule, boolean, string
from ...validation import reject, validate_schema
from .display_formats import choice_options

SINGLE_COMPONENTS = frozenset({"SelectSingle", "Radio.Group"})
MULTI_COMPONENTS = frozenset({"SelectMulti", "CheckboxGroup"})
MAX_OPTION_SEED = 9007199254740991

CHOICE_GENERATION_RULE = (
    "自然语言生成表单或新增选项字段时，先结合已明确的业务场景推断合理的静态选项作为建议，"
    "不要仅因用户未逐项提供选项就追问数据。用户给出的选项、编码及具体组件优先，不能追加、替换或截断明确选项。"
    "未指定组件且为单选语义时，按完整选项数量推荐：1～3个用Radio.Group（单选框），4个及以上用SelectSingle（下拉单选），"
    "不再单独询问使用什么组件。明确多选时保持多选语义，使用已授权的CheckboxGroup或SelectMulti，不按此规则改成单选。"
    "推断选项在摘要中说明为建议并列出名称，直接纳入完整待确认提案，仍需用户确认应用，不宣称是企业真实字典。"
    "组织部门、人员、接口目录和动态数据不能凭空造值；用户要求严格使用真实字典但未提供、业务用途仍不明确或选项冲突时才澄清。"
    "XLSX来源保真规则不变，不从数据样本推导选项。保留宿主创建授权、数字编码和整批校验，不自动设置必填或默认选中项。"
)


def field_options(field: Mapping[str, Any]) -> Any:
    props = field.get("props")
    return props.get("options", field.get("options")) if isinstance(props, Mapping) else field.get("options")


def default_choice_component(field: Mapping[str, Any]) -> str:
    if field.get("component_name"):
        return ""
    options = field_options(field)
    if not isinstance(options, list) or not options:
        return ""
    return "Radio.Group" if len(options) <= 3 else "SelectSingle"


def numeric_option_values(items, next_value_seed=1):
    values = [item["value"] for item in items]
    if len(set(values)) != len(values):
        reject("INVALID_OPTIONS", "选项保存值重复，无法确定默认项或引用的迁移关系。")
    numbers = [int(value) for value in values if re.fullmatch(r"[0-9]+", value)]
    seed = max(1, next_value_seed if type(next_value_seed) in (int, float) and next_value_seed == int(next_value_seed) else 1,
               max(numbers, default=0) + 1)
    seed = int(seed)
    if seed > MAX_OPTION_SEED:
        reject("INVALID_OPTIONS", "选项数字编码超出安全整数范围，无法安全分配后续编码。")
    mapping = {}
    result = deepcopy(items)
    for item in result:
        previous = item["value"]
        if not re.fullmatch(r"[0-9]+", previous):
            if seed >= MAX_OPTION_SEED:
                reject("INVALID_OPTIONS", "选项数字编码超出安全整数范围，无法安全分配后续编码。")
            item["value"] = str(seed)
            mapping[previous] = item["value"]
            seed += 1
    return result, mapping, seed


def remap_option_default(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [mapping.get(item, item) if isinstance(item, str) else item for item in value]
    return value


PATCH_SCHEMA = {
    "type": "array", "minItems": 1, "maxItems": 1000,
    "items": {"type": "object", "properties": {
        "primaryKey": {"type": "string", "minLength": 1, "maxLength": 100},
        "label": {"type": "string", "minLength": 1, "maxLength": 200},
        "disabled": {"type": "boolean"}, "color": {"type": "string", "maxLength": 50},
    }, "required": ["primaryKey"], "additionalProperties": False},
}
NUMERIC_PATCH_SCHEMA = deepcopy(PATCH_SCHEMA)
NUMERIC_PATCH_SCHEMA["items"]["properties"]["value"] = {
    "type": "string", "minLength": 1, "maxLength": 100, "pattern": "^[0-9]+$",
}


def prepare_set(node, prop, value, definition):
    if prop != "options":
        return value
    if definition.get("handlerId") != "option-patches.v2":
        if isinstance(value, list) and any(isinstance(patch, dict) and "value" in patch for patch in value):
            # Keep the v1 field/path diagnostic for forbidden value edits.
            validate_schema(value, PATCH_SCHEMA)
        return value
    validate_schema(value, NUMERIC_PATCH_SCHEMA)
    raw, items = read_options(node)
    _identities(items)
    expected, _, _ = numeric_option_values(items, raw.get("nextValueSeed", 1) if isinstance(raw, dict) else 1)
    by_key = {item["primaryKey"]: item for item in expected}
    patches = deepcopy(value)
    for patch in patches:
        key = patch["primaryKey"]
        if key not in by_key or "value" in patch and patch["value"] != by_key[key]["value"]:
            reject("OPTION_IDENTITY_CHANGED", "选项保存值只能使用本轮快照确定性分配的数字编码。")
    _patch_options(node, patches)
    updates = {patch["primaryKey"]: patch for patch in patches}
    for old, new in zip(items, expected):
        if old["value"] != new["value"]:
            updates.setdefault(old["primaryKey"], {"primaryKey": old["primaryKey"]})["value"] = new["value"]
    return list(updates.values())
PROPERTIES = {
    "placeholder": string(default="请选择", has_default=True, reset="请选择", has_reset=True, description='保存用户指定的未填写时提示文字。它不会成为字段的默认值。', label="占位提示", aliases=("占位符",)),
    "defaultValue": PropertyRule(aliases=('预选项',), label="默认值", description="单选使用真实业务 value 字符串（空串表示无默认项），多选使用唯一字符串数组；设置默认项同步 activeKey 并启用所选项，不能用标签或序号猜 value"),
    "popupMatchSelectWidth": boolean(default=False, has_default=True, aliases=('下拉与输入框同宽',), description='要求下拉菜单匹配选择框宽度时设为 true，取消宽度限制时设为 false。配置默认 false，PC 历史缺失值的渲染回退为 true。', label="下拉菜单宽度限制"),
    "showSearch": boolean(default=False, has_default=True, aliases=('搜索开关', '允许进行搜索'), description='开启选项搜索设为 true，关闭设为 false。它不更改选项来源。', label="可搜索"),
    "relatedParentField": PropertyRule(handler_required=True, editable_after_save=True, reset=None, has_reset=True, aliases=('父选项字段',), label="关联父字段", description="自定义选项内的本表单静态关系，不需要远程接口；引用真实父组件和业务 value，按最终候选核验父子身份、关系及循环；清空删除局部关系，需本轮授权的宿主专用处理器与有界结构；保存后仍可修改，继续校验本轮授权与节点显式锁"),
    "enableColor": boolean(default=False, has_default=True, editable_after_save=True, handler_required=True, label="颜色", aliases=("选项颜色", "启用颜色"), options=((False, "关闭"), (True, "开启")), description="位于选项配置内；专用处理器原子同步 options.isColor/enableColor，关闭清空选项颜色；开启需已有色值或同批明确颜色补丁，不自行生成随机颜色；保存后仍可修改，继续校验本轮授权与节点显式锁"),
    "options": PropertyRule(editable_after_save=True, handler_required=True, label="自定义选项", aliases=("选项", "选项文字", "选项启用状态"), value_format=choice_options(), description="meta 中 label 为空白，所属 setter 标题为自定义选项；按已有 primaryKey 提交 label/disabled/color 补丁，保留原始数组或 dataSource 对象及未知键；完整对象仅在宿主明确授权相应结构时使用，不新增删除或更换 value，不改关联目录与父关系；保存后仍可修改，继续校验本轮授权与节点显式锁"),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop == "relatedParentField":
        from . import choice_relations
        return choice_relations.snapshot(node, prop)
    if prop != "enableColor":
        return None
    props = node.get("props", {})
    raw = props.get("options")
    if isinstance(raw, dict) and "isColor" in raw:
        return {"exists": True, "value": deepcopy(raw["isColor"])}
    return {"exists": True, "value": deepcopy(props["enableColor"])} if "enableColor" in props else {"exists": False}


def read_options(node: Mapping[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
    raw = node.get("props", {}).get("options")
    items = raw.get("dataSource") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        reject("MISSING_OPTIONS", "操作需要真实 options 数组或 dataSource 选项快照。")
    return raw, items


def _identities(items: list[dict[str, Any]]) -> None:
    for key in ("primaryKey", "value"):
        values = [item.get(key) for item in items]
        if any(not isinstance(value, str) or not value for value in values) or len(set(values)) != len(values):
            reject("INVALID_OPTIONS", "选项 primaryKey 和业务 value 必须为真实且唯一的非空字符串。")


def _default_values(node: Mapping[str, Any], value: Any) -> list[str]:
    if node["componentName"] in SINGLE_COMPONENTS:
        validate_schema(value, {"type": "string"})
        return [value] if value else []
    validate_schema(value, {"type": "array", "items": {"type": "string"}, "uniqueItems": True})
    return value


def resolve_default_option(node: Mapping[str, Any], value: Any, *, prefer_value: bool = False) -> Any:
    """Resolve internal business answers, without changing the value-only action contract."""
    wanted_values = _default_values(node, value)
    if not wanted_values:
        return value
    _, items = read_options(node)
    _identities(items)
    by_value = {item["value"] for item in items}
    resolved = []
    for wanted in wanted_values:
        if prefer_value and wanted in by_value:
            resolved.append(wanted)
            continue
        matches = {item["value"] for item in items if item.get("label") == wanted or item["value"] == wanted}
        if len(matches) > 1:
            reject("AMBIGUOUS_DEFAULT_OPTION", "默认值匹配了多个选项，请先区分重名或显示名称与保存值冲突的选项。")
        if not matches:
            reject("INVALID_DEFAULT_OPTION", "默认值未匹配到当前字段的选项，请指定一个已有选项。")
        resolved.append(next(iter(matches)))
    if len(set(resolved)) != len(resolved):
        reject("INVALID_DEFAULT_OPTION", "默认值不能重复选择同一个选项。")
    return resolved[0] if isinstance(value, str) else resolved


def _patch_options(node: Mapping[str, Any], patches: Any) -> list[dict[str, Any]]:
    numeric = isinstance(patches, list) and any(isinstance(patch, dict) and "value" in patch for patch in patches)
    validate_schema(patches, NUMERIC_PATCH_SCHEMA if numeric else PATCH_SCHEMA)
    _, items = read_options(node)
    _identities(items)
    keys = [patch["primaryKey"] for patch in patches]
    if len(set(keys)) != len(keys):
        reject("INVALID_OPTIONS", "同一选项不能重复提交补丁。")
    by_key = {item["primaryKey"]: item for item in items}
    for patch in patches:
        if patch["primaryKey"] not in by_key or len(patch) == 1:
            reject("INVALID_OPTIONS", "选项补丁必须引用已有 primaryKey 并指定可修改属性。")
        if "label" in patch and not patch["label"].strip():
            reject("INVALID_OPTIONS", "选项文字不能仅含空白。")
    updates = {patch["primaryKey"]: patch for patch in patches}
    return [{**deepcopy(item), **deepcopy(updates.get(item["primaryKey"], {}))} for item in items]


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    return {"exists": False} if prop == "relatedParentField" else None


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    if prop == "relatedParentField":
        from . import choice_relations
        return choice_relations.validate(node, prop, value)
    if prop == "options" and isinstance(value, list):
        _patch_options(node, value)
        return True
    if prop != "defaultValue":
        return False
    wanted = _default_values(node, value)
    _, items = read_options(node)
    _identities(items)
    if any(not any(item["value"] == selected for item in items) for selected in wanted):
        reject("INVALID_DEFAULT_OPTION", "默认项必须引用已有选项的真实业务 value。")
    return True


def _write_options(node: dict[str, Any], items: list[dict[str, Any]]) -> None:
    raw, _ = read_options(node)
    node["props"]["options"] = {**raw, "dataSource": items} if isinstance(raw, dict) else items


def _sync_defaults(node: dict[str, Any], items: list[dict[str, Any]]) -> None:
    props = node["props"]
    active = [item.get("value") for item in items if item.get("activeKey") is True]
    if node["componentName"] in MULTI_COMPONENTS:
        props["defaultValue"] = active
    elif active:
        props["defaultValue"] = active[0]
    else:
        props.pop("defaultValue", None)
    if "defaultValueConfig" in props:
        props["defaultValueConfig"] = "custom" if active else "undefined"


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    props, value = node["props"], after.get("value")
    if prop == "relatedParentField":
        from . import choice_relations
        result = choice_relations.simulate(node, prop, after)
        _, items = read_options(node)
        _sync_defaults(node, items)
        return result
    if prop == "enableColor":
        raw, items = read_options(node)
        _identities(items)
        if type(value) is not bool or not after["exists"]:
            reject("INVALID_VALUE", "颜色开关必须为布尔值，并通过成组处理器同步。")
        if not isinstance(raw, dict):
            reject("MISSING_COMPOUND_HANDLER", "历史数组选项的颜色迁移需宿主专用处理器，当前不推测复杂配置。", True)
        raw["isColor"] = value
        props["enableColor"] = value
        if not value:
            for item in items:
                item["color"] = None
        _sync_defaults(node, items)
        return ["同步 options.isColor、enableColor 及 activeKey 对应默认值；关闭时清空各项颜色，开启保留用户明确的色值"]
    if prop == "options" and isinstance(value, list):
        raw, previous = read_options(node)
        items = _patch_options(node, value)
        mapping = {old["value"]: new["value"] for old, new in zip(previous, items) if old["value"] != new["value"]}
        _write_options(node, items)
        if mapping:
            if "defaultValue" in props:
                props["defaultValue"] = remap_option_default(props["defaultValue"], mapping)
            if isinstance(raw, dict):
                props["options"]["nextValueSeed"] = numeric_option_values(items, raw.get("nextValueSeed", 1))[2]
            return ["按真实 primaryKey 更新选项；原子迁移数字保存值、默认项、选项序号及已知静态关联"]
        return ["按真实 primaryKey 更新选项文字、状态或颜色；保留业务 value、顺序、未知键及关联信息"]
    if prop != "defaultValue":
        return None
    _, items = read_options(node)
    wanted = value if isinstance(value, list) else [value] if after["exists"] and value else []
    for item in items:
        item["activeKey"] = item.get("value") in wanted
        if item["activeKey"]:
            item["disabled"] = False
    if after["exists"]:
        props["defaultValue"] = deepcopy(value)
    else:
        props.pop("defaultValue", None)
    if "defaultValueConfig" in props:
        props["defaultValueConfig"] = "custom" if wanted else "undefined"
    return ["同步选项 activeKey 与默认值并启用所选项，保留选项身份和业务 value"]


def effects(node: dict[str, Any], prop: str, value: Any, previous: Any) -> list[str] | None:
    if prop != "options" or not isinstance(value, dict):
        return None
    props = node["props"]
    _sync_defaults(node, value.get("dataSource", []))
    if "isColor" in value:
        props["enableColor"] = value["isColor"]
    return ["同步选项默认项、defaultValue 和颜色开关；保留身份与关联数据，删除须先检查引用"]


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "relatedParentField":
        from . import choice_relations
        return choice_relations.dependencies(prop)
    return ("options",) if prop in {"defaultValue", "enableColor"} else ()


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop == "relatedParentField" and after.get("value") is None:
        return not actual.get("exists")
    if prop == "options" and isinstance(after.get("value"), list):
        raw = actual.get("value")
        items = raw.get("dataSource") if isinstance(raw, dict) else raw
        return isinstance(items, list) and all(any(
            isinstance(item, dict) and item.get("primaryKey") == patch["primaryKey"]
            and all(item.get(key) == value for key, value in patch.items()) for item in items
        ) for patch in after["value"])
    return actual == after


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    if prop not in {"options", "defaultValue", "enableColor", "relatedParentField"}:
        return
    raw, items = read_options(node)
    _identities(items)
    if prop == "enableColor":
        enabled = node.get("props", {}).get("enableColor") is True
        if not isinstance(raw, dict) or raw.get("isColor") is not enabled:
            reject("SEMANTIC_CONFLICT", "选项颜色与颜色开关的显式请求冲突。")
        if enabled and any(not isinstance(item.get("color"), str) or not item["color"].strip() for item in items):
            reject("OPTION_COLORS_REQUIRED", "开启颜色需要为各选项提供明确色值，当前不自动生成随机颜色。", True)
        if not enabled and any(item.get("color") is not None for item in items):
            reject("SEMANTIC_CONFLICT", "关闭颜色不能同时保留显式颜色修改。")
    if not any(item.get("disabled") is not True for item in items):
        reject("INVALID_OPTIONS", "至少保留一个启用选项。")
    active = [item for item in items if item.get("activeKey") is True]
    if any(item.get("disabled") is True for item in active) or node["componentName"] in SINGLE_COMPONENTS and len(active) > 1:
        reject("INVALID_DEFAULT_OPTION", "默认项必须启用，单选至多一个。")
    default = node.get("props", {}).get("defaultValue")
    wanted = default if isinstance(default, list) else [default] if default else []
    if any(not any(item.get("value") == value and item.get("disabled") is not True for item in items) for value in wanted):
        reject("INVALID_DEFAULT_OPTION", "已有默认值引用的选项不能停用或丢失。")


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop == "relatedParentField":
        from . import choice_relations
        choice_relations.validate_compound(node, prop, value, original, candidate)
        return
    if prop != "options":
        return
    old_node = next(item for item in original if item["id"] == node["id"])
    if isinstance(value, list):
        _patch_options(old_node, value)
        if any("value" in patch for patch in value):
            expected = prepare_set(old_node, prop, value, {"handlerId": "option-patches.v2"})
            if expected != value:
                reject("OPTION_IDENTITY_CHANGED", "选项数字编码迁移必须完整，不能遗漏同字段的待改码选项。")
        return
    options = value.get("dataSource") if isinstance(value, dict) else None
    if not isinstance(options, list) or not all(isinstance(item, dict) and type(item.get("disabled")) is bool and type(item.get("activeKey")) is bool for item in options):
        reject("INVALID_OPTIONS", "完整选项配置必须保留真实身份、业务 value 及状态。")
    _identities(options)
    old, old_options = read_options(old_node)
    _identities(old_options)
    for previous in old_options:
        match = next((item for item in options if item["primaryKey"] == previous["primaryKey"]), None)
        if match is None:
            reject("OPTION_REFERENCE_CHECK_REQUIRED", "删除选项需要专用引用检查，当前编译器不开放。")
        if match["value"] != previous["value"]:
            reject("OPTION_IDENTITY_CHANGED", "不得改变已有选项的业务 value。")
        for key in (set(previous) | set(match)) - {"label", "disabled", "activeKey", "color"}:
            if (key in match) != (key in previous) or match.get(key) != previous.get(key):
                reject("OPTION_RELATION_CHANGED", "选项关联关系及未知配置必须原样保留。")
    if len(options) != len(old_options):
        reject("OPTION_REFERENCE_CHECK_REQUIRED", "新增选项需要专用身份与引用处理，当前属性路径不开放。")
    if isinstance(old, dict):
        for key in (set(old) | set(value)) - {"dataSource", "isColor"}:
            if (key in value) != (key in old) or value.get(key) != old.get(key):
                reject("OPTION_RELATION_CHANGED", "选项配置关联关系和未知字段必须保留。")
