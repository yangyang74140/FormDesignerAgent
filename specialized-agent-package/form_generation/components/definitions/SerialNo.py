"""SerialNo configuration from local canvas selectors and bounded condition setters."""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any, Mapping

from ..common import PropertyRule, enum, number, string
from ..validation import reject, validate_schema

COMMON_PROPERTY_NAMES = (
    "label", "enableCustomTitle", "customTitle", "description", "descriptionDisplay",
    "required", "requiredMessage", "edit", "display", "disableManualEdit", "titleHidden",
    "readOnlyDisplay", "titleAlign", "titlePosition", "size",
)
RAW_PROPERTY_NAMES = ()
RAW_CREATE_PROPERTY_NAMES = ("label", "name", "required")
DEFERRED_EXTENSION_ACTIONS = {
    "form.set_formula": "编号隐藏函数公式配置按当前约定暂缓，不能通过通用公式动作配置或改写。",
    "form.upsert_linkage": "编号只开放已核验的本地来源和专用联动语义，不能通过通用联动配置暂缓公式或未登记数据来源。",
}
UNSUPPORTED_EXTENSION_ACTIONS = {
    "form.set_validation": "编号只开放已登记属性校验，尚无已核验的独立校验处理器，不能通过通用动作配置额外规则。",
}

CONDITION_SCHEMA = {
    "type": "array", "minItems": 1, "maxItems": 2,
    "items": {"type": "object", "additionalProperties": False,
              "properties": {"type": {"type": "string"}, "label": {"type": "string"}, "value": {"type": "string"}},
              "required": ["type", "value"]},
}
EMPTY_CONDITIONS = [{"type": "", "value": ""}]
DIGITS = tuple((str(value), str(value)) for value in range(1, 11))
PROPERTIES = {
    "numberingOptionType": enum(["serialNo", "option"], default="serialNo", has_default=True, aliases=('流水号编号方式',), label="编号选项",
                                options=(("serialNo", "统一编号"), ("option", "根据选项组件")),
                                description="默认统一编号；根据选项组件依赖最终numberingOptionComponent指向当前主表真实SelectSingle或Radio.Group，不通过接口选择，不猜字段名。配置只用于设计预览/后端编号，不生成真实编号"),
    "numberingOptionComponent": string(default="", has_default=True, handler_required=True,
                                      label="选项组件（编号选项）", aliases=("请选择选项组件",),
                                      description="面板原标签为空白，父级编号选项；CanvasFieldSelectSetter从当前Schema主表筛选SelectSingle/Radio.Group，存业务字段name；排除自身与子表。清空/reset为空串；选项模式开启时必须有有效来源；专用引用校验，不修改来源节点"),
    "dateOptionComponent": enum(["systemDate", "dateComponent"], default="systemDate", has_default=True,
                               handler_required=True, aliases=('编号日期来源',), label="日期选项", options=(("systemDate", "系统日期"), ("dateComponent", "日期组件")),
                               description="默认系统日期；切换真正改变日期选项时原子删除repeatCycle，保留隐藏来源。日期组件模式依赖当前主表真实DatePicker；需要专用编号日期处理器，不能透传标量"),
    "dateOptionType": string(default="", has_default=True, handler_required=True, label="日期组件（日期选项）", aliases=("请选择日期组件",),
                             description="面板原标签为空白，父级日期选项；只选当前主表DatePicker并存真实name，不接受TimePicker或节点ID；不改日期字段必填/格式。清空/reset为空串，日期组件模式时不可缺少来源"),
    "dateRuleType": enum(["", "year", "yearMonth", "yearMonthDay"], default="", has_default=True, handler_required=True,
                        aliases=('编号日期规则',), label="日期规则", options=(("year", "年"), ("yearMonth", "年月"), ("yearMonthDay", "年月日")),
                        description="允许清空，空串表示无日期前缀；实际更改时原子删除重复周期，等同面板linkage。系统日期设计预览只拼年/年月/年月日；不执行生成服务"),
    "repeatCycle": enum(["", "year", "month", "day"], reset="", has_reset=True, aliases=('编号重置周期',), label="重复周期",
                       options=(("year", "年"), ("month", "月"), ("day", "日")),
                       description="仅系统日期配置；日期规则为年时仅年，为年月时年/月，为年月日或无规则时年/月/日。clear/reset空串停用；日期选项/规则改变时删除旧周期，同批显式周期需后置、依赖前置动作"),
    "numberOfDigits": enum([value for value, _ in DIGITS], default="5", has_default=True, handler_required=True,
                           aliases=('流水号位数',), label="编号位数", options=DIGITS,
                           description="字符串1–10，新建模板/重置为5；历史缺失时PC和移动设计预览实际回退1，查询保留stored缺失并解释此来源。变更时专用处理器将既有起始编号限制到1至10^位数-1（非法来源回到1）。同批显式起始编号须后置并符合最终位数，不改业务值"),
    "startingNumber": number(1, default=1, has_default=True, aliases=('流水号起始值',), label="起始编号", description="面板NumberSetter最小1，最大由最终编号位数决定，无整数精度声明；允许有限小数配置，设计预览向下取整。默认1，不据后端生成服务增加配置前提"),
    "connector": string(default="-", has_default=True, aliases=('编号分隔符',), label="连接符", description="默认-；可为空字符串表示各段直接拼接，clear空串，reset为-；不改变现有编号值"),
    "prefixConditions": PropertyRule(CONDITION_SCHEMA, default=EMPTY_CONDITIONS, has_default=True, handler_required=True,
                                     aliases=('编号前缀',), label="前缀", description="本地有界1–2项，每项{type,value,label?}；常量type=constant（别名常量），label只能常量/缺省，value为文字；字段项type为当前主表真实name、value为空且label须与真实字段标题一致。空项type/value为空，clear/reset一条空项；排除自身/子表/悬空/环形引用，不猜ID或透传任意JSON"),
    "suffixConditions": PropertyRule(CONDITION_SCHEMA, default=EMPTY_CONDITIONS, has_default=True, handler_required=True,
                                     aliases=('编号后缀',), label="后缀", description="与前缀同一有界本地结构和引用校验，最多2项；保留顺序，clear/reset一条空项；来源选择由本地Schema提供，不以接口服务为前提"),
    "functionFormula": PropertyRule(label="函数公式", description="共享运行时可扫描隐藏functionFormula，但编号无直接函数公式面板；公式配置按约定暂缓，全部写入拒绝，不把静态编号规则当公式执行"),
}
_REFERENCE_PROPERTIES = {"numberingOptionType", "numberingOptionComponent", "dateOptionComponent", "dateOptionType", "dateRuleType", "repeatCycle", "prefixConditions", "suffixConditions"}
_SPECIAL_HANDLERS = {"dateOptionComponent", "dateRuleType", "numberOfDigits", "numberingOptionComponent", "dateOptionType", "prefixConditions", "suffixConditions"}


def _deferred(prop: str) -> None:
    if prop == "functionFormula":
        reject("SERIALNO_CONFIGURATION_DEFERRED", "函数公式配置依赖接口，当前暂不支持通过Agent配置。")


def _conditions(value: Any) -> list[dict[str, str]]:
    validate_schema(value, CONDITION_SCHEMA)
    result = deepcopy(value)
    for item in result:
        if item["type"] == "常量":
            item["type"] = "constant"
        if not item["type"] and (item["value"] or item.get("label")):
            reject("INVALID_SERIAL_CONDITION", "空条件不能携带常量文字或字段标签。")
        if item["type"] == "constant" and item.get("label", "常量") != "常量":
            reject("INVALID_SERIAL_CONDITION", "常量条件标签只能为常量。")
        if item["type"] not in ("", "constant") and item["value"]:
            reject("INVALID_SERIAL_CONDITION", "字段条件的value应为空，不能夹带公式或替代引用。")
    return result


def normalize_set(node: Mapping[str, Any], prop: str, value: Any) -> Any:
    _deferred(prop)
    return _conditions(value) if prop in {"prefixConditions", "suffixConditions"} else value


def normalize_copy(prop: str, value: Any) -> Any:
    _deferred(prop)
    return _conditions(value) if prop in {"prefixConditions", "suffixConditions"} else value


_DERIVED_SNAPSHOT_KEYS = {
    "numberOfDigits": ("numberOfDigits", "startingNumber"),
    "dateOptionComponent": ("dateOptionComponent", "repeatCycle"),
    "dateRuleType": ("dateRuleType", "repeatCycle"),
}


def snapshot(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    if prop not in _DERIVED_SNAPSHOT_KEYS:
        return None
    props = node.get("props", {})
    value = {key: deepcopy(props[key]) for key in _DERIVED_SNAPSHOT_KEYS[prop] if key in props}
    return {"exists": bool(value), **({"value": value} if value else {})}


def resolve(node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    if prop in _DERIVED_SNAPSHOT_KEYS:
        props = node.get("props", {})
        return {"source": "local" if prop in props else "default",
                "resolvedValue": deepcopy(props.get(prop, "1" if prop == "numberOfDigits" else PROPERTIES[prop].default))}
    return None


def matches(prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    if prop in _DERIVED_SNAPSHOT_KEYS and actual.get("exists") and after.get("exists"):
        return isinstance(actual.get("value"), Mapping) and actual["value"].get(prop) == after.get("value")
    return actual == after


def clear(node: Mapping[str, Any], prop: str) -> dict[str, Any] | None:
    _deferred(prop)
    if prop in {"prefixConditions", "suffixConditions"}:
        return {"exists": True, "value": deepcopy(EMPTY_CONDITIONS)}
    if prop in {"dateRuleType", "repeatCycle"}:
        return {"exists": True, "value": ""}
    return None


def validate_handler(prop: str, definition: Mapping[str, Any]) -> None:
    _deferred(prop)
    if prop in _SPECIAL_HANDLERS and definition.get("handlerId") in {
        "scalar.v1", "access.v1", "modeled-default.v1", "text-default.v1", "numeric-range.v1", "option-patches.v1",
    }:
        reject("MISSING_COMPOUND_HANDLER", "编号来源、条件和联动需专用编号处理器，不能复用通用标量或其他组件处理器。")


def validate(node: Mapping[str, Any], prop: str, value: Any) -> bool:
    _deferred(prop)
    if prop in {"prefixConditions", "suffixConditions"}:
        _conditions(value)
    return False


def simulate(node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str] | None:
    _deferred(prop)
    if prop not in _SPECIAL_HANDLERS:
        return None
    if not after.get("exists"):
        reject("UNSET_UNSUPPORTED", "编号联动和来源配置不能用删除局部键代替专用清空。")
    value = after.get("value")
    rule = PROPERTIES[prop]
    validate_schema(value, rule.schema)
    props = node.setdefault("props", {})
    previous = props.get(prop, rule.default)
    props[prop] = deepcopy(value)
    if prop in {"dateOptionComponent", "dateRuleType"} and previous != value:
        props.pop("repeatCycle", None)
        return ["日期配置改变时原子删除重复周期，保留隐藏的本地来源；不改业务编号"]
    if prop == "numberOfDigits":
        start = props.get("startingNumber", 1)
        maximum = 10 ** int(value) - 1
        props["startingNumber"] = 1 if type(start) not in (int, float) or not math.isfinite(start) or start < 1 else min(start, maximum)
        return ["按最终编号位数限制起始编号至有效范围，保留其他编号规则和业务值"]
    if prop in {"prefixConditions", "suffixConditions"}:
        props[prop] = _conditions(value)
        return ["按顺序更新最多两条本地常量或真实字段条件，不调用编号服务，不改当前编号值"]
    return []


def _main_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    excluded = set()
    def exclude(children: Any) -> None:
        for child in children if isinstance(children, list) else []:
            excluded.add(child.get("id"))
            exclude(child.get("children"))
    for item in nodes:
        if item.get("componentName") == "CustomSubForm":
            exclude(item.get("children"))
    return [item for item in nodes if item.get("id") not in excluded and "children" not in item and item.get("componentCategory") not in ("container", "layout")]


def _field(name: str, node: Mapping[str, Any], nodes: list[dict[str, Any]], allowed: set[str] | None = None) -> dict[str, Any]:
    if not isinstance(name, str) or not name.strip():
        reject("INVALID_SERIAL_REFERENCE", "编号来源必须选择真实非空业务字段名。")
    found = [item for item in nodes if item.get("props", {}).get("name") == name]
    if len(found) != 1 or found[0].get("id") == node.get("id") or allowed is not None and found[0].get("componentName") not in allowed:
        reject("INVALID_SERIAL_REFERENCE", "编号来源必须唯一指向当前主表真实且类型匹配的其他字段，不能猜ID、引用自身或子表。")
    return found[0]


def _label(value: Any) -> str:
    if isinstance(value, str) or type(value) in (int, float):
        return str(value).strip()
    if isinstance(value, Mapping):
        for key in ("zh_CN", "zh", "label", "name", "title", "text"):
            result = value.get(key)
            if result is not None and str(result).strip():
                return str(result).strip()
    return ""


def validate_compound(node: dict[str, Any], prop: str, value: Any, original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
    if prop not in _REFERENCE_PROPERTIES:
        return
    nodes = _main_nodes(candidate)
    props = node.get("props", {})
    if props.get("numberingOptionType", "serialNo") == "option":
        _field(props.get("numberingOptionComponent", ""), node, nodes, {"SelectSingle", "Radio.Group"})
    if props.get("dateOptionComponent", "systemDate") == "dateComponent":
        _field(props.get("dateOptionType", ""), node, nodes, {"DatePicker"})
    for key, allowed in (("numberingOptionComponent", {"SelectSingle", "Radio.Group"}), ("dateOptionType", {"DatePicker"})):
        if prop == key and value:
            _field(value, node, nodes, allowed)
    for key in ("prefixConditions", "suffixConditions"):
        for item in _conditions(props.get(key, EMPTY_CONDITIONS)):
            if item["type"] in ("", "constant"):
                continue
            source = _field(item["type"], node, nodes)
            label = _label(source.get("props", {}).get("label")) or _label(source.get("title")) or source["props"]["name"]
            previous = next((item for item in original if item.get("id") == source.get("id")), None)
            if previous is not None:
                previous_label = _label(previous.get("props", {}).get("label")) or _label(previous.get("title")) or previous.get("props", {}).get("name")
                if previous_label != label:
                    reject("SERIAL_REFERENCE_BATCH_CONFLICT", "编号条件来源标题不能在同批修改；当前无法表达跨节点选择依赖，请先完成来源标题修改。", True)
            if item.get("label") != label:
                reject("INVALID_SERIAL_REFERENCE", "字段条件须使用当前来源字段真实标题，不能伪造显示标签。")
    visiting, finished = set(), set()
    def visit(current: Mapping[str, Any]) -> None:
        key = current.get("id")
        if key in visiting:
            reject("INVALID_SERIAL_REFERENCE", "编号条件存在循环字段引用。")
        if key in finished:
            return
        visiting.add(key)
        for condition in ("prefixConditions", "suffixConditions"):
            for item in _conditions(current.get("props", {}).get(condition, EMPTY_CONDITIONS)):
                if item["type"] in ("", "constant"):
                    continue
                source = _field(item["type"], current, nodes)
                if source.get("componentName") == "SerialNo":
                    visit(source)
        visiting.remove(key)
        finished.add(key)
    visit(node)


def validate_candidate(node: Mapping[str, Any], prop: str) -> None:
    props = node.get("props", {})
    if prop in {"startingNumber", "numberOfDigits"}:
        digits = props.get("numberOfDigits", "1")
        validate_schema(digits, PROPERTIES["numberOfDigits"].schema)
        validate_schema(props.get("startingNumber", 1), {"type": "number", "minimum": 1, "maximum": 10 ** int(digits) - 1})
    if prop == "repeatCycle" and props.get("repeatCycle"):
        allowed = {"year"} if props.get("dateRuleType") == "year" else {"year", "month"} if props.get("dateRuleType") == "yearMonth" else {"year", "month", "day"}
        if props.get("dateOptionComponent", "systemDate") != "systemDate" or props.get("repeatCycle") not in allowed:
            reject("INVALID_SERIAL_CYCLE", "重复周期须符合最终系统日期选项和日期规则。", True)


def dependencies(prop: str) -> tuple[str, ...]:
    if prop == "startingNumber":
        return ("numberOfDigits",)
    if prop == "repeatCycle":
        return ("dateRuleType", "dateOptionComponent")
    if prop == "numberingOptionType":
        return ("numberingOptionComponent",)
    if prop == "dateOptionComponent":
        return ("dateOptionType",)
    return ()
