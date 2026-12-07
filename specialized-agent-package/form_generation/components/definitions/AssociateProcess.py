"""AssociateProcess property facts from the designer and flow-instance runtime."""
from copy import deepcopy
from datetime import datetime

from ..common import PropertyRule
from ..validation import reject, validate_schema
from ._shared import association
from ._shared.association import (
    COMMON_PROPERTY_NAMES, canonical_property, clear, dependencies, matches, normalize_copy,
    normalize_set, simulate, snapshot, validate, validate_candidate, validate_handler,
)

PROCESS_FIELDS = (
    ("flowName", "流程名称"), ("flowTitle", "流程标题"), ("flowState", "流程状态"), ("flowNo", "流程编号"),
    ("startUser", "发起人"), ("startTime", "发起时间"), ("startUserDept", "发起人部门"),
    ("endTime", "结束时间"), ("currentNodeName", "当前节点"), ("currentNodeOperator", "当前节点操作人"),
    ("currentNodeCcOperator", "当前节点抄送人"), ("appName", "所属应用"),
)
FIELD_KEYS = [key for key, _ in PROCESS_FIELDS]
COLUMN_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "columns": {"type": "array", "maxItems": 12, "items": {"type": "object", "additionalProperties": False,
        "properties": {"fieldId": {"type": "string", "enum": FIELD_KEYS}, "tableName": {"const": ""}, "tableType": {"const": ""}},
        "required": ["fieldId", "tableName", "tableType"]}},
}, "required": ["columns"]}
SORT_SCHEMA = {"type": "array", "maxItems": 5, "items": {"type": "object", "additionalProperties": False,
    "properties": {"fieldId": {"type": "string", "enum": FIELD_KEYS}, "sortOrder": {"type": "integer", "minimum": 0, "maximum": 4}, "sortOrderBy": {"type": "string", "enum": ["ASC", "DESC"]}},
    "required": ["fieldId", "sortOrder", "sortOrderBy"]}}
FILTER_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {
    "conditions": {"type": "string", "enum": ["AND", "OR"]},
    "items": {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": {
        "name": {"type": "string", "enum": FIELD_KEYS}, "type": {"type": "string"}, "conditionType": {"type": "string"},
        "operator": {"type": "string"}, "valueSourceType": {"type": "string", "enum": ["constant"]},
        "value": {"anyOf": [{"type": "string"}, {"type": "null"}, {"type": "array", "items": {"type": "string"}}]},
    }, "required": ["name", "type", "conditionType", "operator", "value", "valueSourceType"]}},
}, "required": ["conditions", "items"]}

RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
PROPERTIES = {
    "displayColumnConfig": PropertyRule(COLUMN_SCHEMA, handler_required=True, aliases=('流程展示列',), label="显示列设置", options=PROCESS_FIELDS,
        description="本地固定12个流程业务列，不读取远程表单字段；完整columns数组可排序、去重，项为fieldId及空tableName/tableType。clear删除局部配置，运行时回退全部固定列；显式空columns表示无列。需专用handler，不改变流程来源。"),
    "sortConfig": PropertyRule(SORT_SCHEMA, default=[], has_default=True, handler_required=True, aliases=('流程排序',), label="排序设置", options=(("ASC", "升序"), ("DESC", "降序")),
        description="本地固定流程业务列排序，最多5项，fieldId唯一，sortOrder为从0连续的优先级，sortOrderBy为ASC/DESC；clear/reset空数组。运行态原样作为fieldSortList，不请求字段目录。"),
    "dataFilterConfig": PropertyRule(FILTER_SCHEMA, handler_required=True, aliases=('流程筛选条件',), label="数据过滤",
        description="本地固定流程列过滤，conditions为AND/OR，items为无面板id的条件；仅实现本地常量文本、日期、流程状态及为空/不为空。字段须在最终显示列中；人员/部门常量选择、系统参数自定义值依赖接口暂缓，变量禁用，SQL没有受控执行协议而拒绝。clear删除局部配置。保留designerFilter优先级，存在遮蔽时明确拒绝。"),
    **association.properties(),
    **{key: association.deferred_property(key, "流程来源选择器读取流程定义与表单元数据；改变来源还重置列、过滤及默认实例缓存。" if key == "associateProcess" else "") for key in (
        "associateProcess", "relatedField",
    )},
    "align": PropertyRule({"type": "string", "enum": ["left", "center", "right"]}, label="内容对齐方式",
        options=(("left", "左对齐"), ("center", "居中对齐"), ("right", "右对齐")),
        description="仅移动端面板动态增加并由移动流程内容消费；PC Flow无此面板与消费者，当前仅知识登记，PC Flow写操作拒绝，移动操作仍受全局模式门禁。"),
}


LOCAL_REFERENCE_PROPERTIES = ("displayColumnConfig", "sortConfig")
LOCAL_CONFIGS = {"displayColumnConfig": COLUMN_SCHEMA, "sortConfig": SORT_SCHEMA, "dataFilterConfig": FILTER_SCHEMA}


def validate_handler(prop, definition):
    if prop == "align":
        reject("ASSOCIATION_MOBILE_ONLY", "内容对齐方式仅移动关联流程消费，当前PC Flow属性操作不支持。")
    if prop in LOCAL_CONFIGS:
        if definition.get("handlerId") in {"scalar.v1", "access.v1", "option-patches.v1", "select-default.v1", "default-value.v1"}:
            reject("MISSING_COMPOUND_HANDLER", "流程列、排序及过滤需要专用处理器。")
        return
    association.validate_handler(prop, definition)


def clear(node, prop):
    if prop in LOCAL_CONFIGS:
        return {"exists": True, "value": []} if prop == "sortConfig" else {"exists": False}
    return association.clear(node, prop)


def normalize_set(node, prop, value):
    return deepcopy(value) if prop in LOCAL_CONFIGS else association.normalize_set(node, prop, value)


def normalize_copy(prop, value):
    return deepcopy(value) if prop in LOCAL_CONFIGS else association.normalize_copy(prop, value)


def simulate(node, prop, after):
    if prop in LOCAL_CONFIGS:
        if after.get("exists"):
            node.setdefault("props", {})[prop] = deepcopy(after["value"])
        else:
            node.setdefault("props", {}).pop(prop, None)
        return ["仅更新本地固定流程字段配置，不改变流程来源、默认实例或业务值，不发起远程请求"]
    return association.simulate(node, prop, after)


def _field_type(key):
    if key == "flowState":
        return "selectSingle", "select"
    if key in {"startTime", "endTime"}:
        return "date", "datePicker"
    if key in {"startUser", "currentNodeOperator", "currentNodeCcOperator"}:
        return "personSelect", "personSelect"
    if key == "startUserDept":
        return "departmentSelect", "deptSelect"
    return "text", "input"


def validate(node, prop, value):
    if prop not in LOCAL_CONFIGS:
        return association.validate(node, prop, value)
    validate_schema(value, LOCAL_CONFIGS[prop])
    items = value["columns"] if prop == "displayColumnConfig" else value["items"] if prop == "dataFilterConfig" else value
    if prop != "dataFilterConfig" and len({item["fieldId"] for item in items}) != len(items):
        reject("INVALID_VALUE", "流程列或排序字段不能重复。")
    if prop == "sortConfig" and [item["sortOrder"] for item in items] != list(range(len(items))):
        reject("INVALID_VALUE", "排序优先级须从0按数组顺序连续递增。")
    if prop == "dataFilterConfig":
        for item in items:
            kind, layout = _field_type(item["name"])
            if item["conditionType"] != kind or item["type"] != layout:
                reject("INVALID_VALUE", "流程过滤字段类型须与真实固定业务列一致。")
            op, val = item["operator"], item["value"]
            empty = op in {"isEmpty", "isNotEmpty"}
            if empty:
                if val is not None:
                    reject("INVALID_VALUE", "为空/不为空过滤的value必须为null。")
                continue
            if kind in {"personSelect", "departmentSelect"}:
                reject("ASSOCIATION_CONFIGURATION_DEFERRED", "人员/部门过滤值选择依赖接口，当前暂不支持通过 Agent 配置；可用为空/不为空。")
            allowed = {"equals", "notEquals"}
            if kind == "text":
                allowed |= {"contains", "notContains"}
            elif kind == "date":
                allowed |= {"gt", "lt", "gte", "lte", "between"}
            elif kind == "selectSingle":
                allowed |= {"belongsTo", "notBelongsTo"}
            if op not in allowed:
                reject("INVALID_VALUE", "流程过滤关系不属于该字段的真实面板选项。")
            sequence = op in {"between", "belongsTo", "notBelongsTo"}
            if sequence:
                if not isinstance(val, list) or not val or op == "between" and len(val) != 2:
                    reject("INVALID_VALUE", "过滤区间/集合需要非空数组，区间须含起止两项。")
                values = val
            else:
                if not isinstance(val, str):
                    reject("INVALID_VALUE", "过滤常量必须为字符串。")
                values = [val]
            if kind == "selectSingle" and any(v not in [str(i) for i in range(-4, 9)] for v in values):
                reject("INVALID_VALUE", "流程状态须使用真实面板-4至8字符串code。")
            if kind == "date":
                try:
                    dates = [datetime.fromisoformat(v) for v in values]
                except (ValueError, TypeError):
                    reject("INVALID_VALUE", "流程日期常量须为有效ISO日期或日期时间。")
                if op == "between" and dates[0] > dates[1]:
                    reject("INVALID_VALUE", "流程日期过滤起止顺序无效。")
    return True


def validate_candidate(node, prop):
    if prop not in LOCAL_CONFIGS:
        return association.validate_candidate(node, prop)
    props = node.get("props", {})
    source = props.get("associateProcess")
    if not isinstance(source, dict) or not any(source.get(key) for key in ("processDefId", "processDefineId", "flowDefId", "id")):
        reject("PROPERTY_CONDITION_UNMET", "流程列和排序需要已有真实关联流程来源，不允许凭空配置来源身份。", True)
    if prop in {"dataFilterConfig", "displayColumnConfig"}:
        if props.get("designerFilter") is not None:
            reject("ASSOCIATION_FILTER_SHADOWED", "历史designerFilter优先于dataFilterConfig，须先由宿主处理遮蔽配置。", True)
        visible = props.get("displayColumnConfig")
        names = {item["fieldId"] for item in visible.get("columns", [])} if isinstance(visible, dict) else set(FIELD_KEYS)
        configured = props.get("dataFilterConfig")
        if isinstance(configured, dict) and any(item.get("name") not in names for item in configured.get("items", [])):
            reject("PROPERTY_CONDITION_UNMET", "数据过滤只能使用最终显示列中的流程字段。", True)


def dependencies(prop):
    return ("displayColumnConfig",) if prop == "dataFilterConfig" else association.dependencies(prop)


DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "函数公式配置依赖接口资料，当前暂不支持通过 Agent 配置；不能借通用公式动作改写关联组件或系统项目ID。",
    "form.upsert_linkage": "关联来源与数据联动配置需要真实资料、原子绑定及专用协议，当前暂不支持通过通用联动动作配置；静态属性请使用已登记语义。",
}
