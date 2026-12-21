"""Extract bounded field requirements from a JSON attachment."""

from copy import deepcopy
import json

from .components import COMPONENT_ALIASES, FIELD_COMPONENTS
from .components.validation import validate_schema
from .excel_requirements import SOURCE_SCHEMA, excel_proposal_ir


JSON_SOURCE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["status", "request_intent"],
    "properties": {
        "status": {"type": "string", "enum": ["ready", "needs_clarification", "unsupported", "unavailable"]},
        "request_intent": {"type": "string", "enum": ["form_creation", "field_change"]},
        "question": {"type": "string", "minLength": 1, "maxLength": 4000},
        "file_name": {"type": "string", "minLength": 1, "maxLength": 255},
        "content": {"type": "string", "minLength": 1, "maxLength": 100000},
        "complete": {"type": "boolean"},
        "flatten_nested": {"type": "boolean"},
        "target": deepcopy(SOURCE_SCHEMA["properties"]["target"]),
    },
}

_NODE_METADATA = {"id", "componentName", "componentType", "componentCategory", "title",
                  "fieldTitle", "props", "children", "label", "name", "required", "placeholder", "options"}
_PROP_METADATA = {"sourceFieldId", "subFormId", "subFormName", "subFormDbName",
                  "disabledName", "serviceDisabled", "fieldIndex", "componentName"}
_FIELD_KEYS = {"label", "name", "required", "placeholder", "options"}


def _duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 包含重复键“{key}”。")
        result[key] = value
    return result


def extract_json_requirements(source, *, defer_component_resolution=False):
    validate_schema(source, JSON_SOURCE_SCHEMA)
    result = {"source": deepcopy(source), "status": source["status"], "fields": [], "locations": []}
    if source["status"] != "ready":
        if not source.get("question"):
            raise ValueError("JSON 材料未就绪时必须说明原因。")
        result["question"] = source["question"]
        return result
    if not {"file_name", "content", "complete"} <= source.keys():
        raise ValueError("JSON 材料必须包含文件名、完整内容及完整性。")
    if not source["file_name"].lower().endswith(".json"):
        raise ValueError("JSON 材料的文件名必须以 .json 结尾。")
    if not source["complete"]:
        result.update(status="unavailable", code="JSON_CONTENT_INCOMPLETE",
                      question="平台未提供完整 JSON 内容，不能生成部分提案；请由接入端补齐材料。")
        return result
    try:
        data = json.loads(source["content"], object_pairs_hook=_duplicates,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"非法数字 {value}")))
    except (ValueError, RecursionError) as error:
        result.update(status="unsupported", code="JSON_INVALID",
                      question=f"材料不是完整的有效 JSON（{error}）；没有生成部分提案。")
        return result
    if not isinstance(data, dict) or not isinstance(data.get("fields"), list):
        result.update(status="unsupported", question="目前仅支持包含 fields 数组的 JSON；没有生成部分提案。")
        return result
    unknown_root = set(data) - {"fields", "id", "schemaVersion", "layoutMode", "props"}
    if unknown_root or data.get("props") or data.get("layoutMode", "flow") != "flow":
        result.update(status="unsupported", question="JSON 包含尚不能完整转换的表单配置或布局；没有生成部分提案。")
        return result

    def visit(nodes, path):
        for index, node in enumerate(nodes):
            location = f"{path}[{index}]"
            if not isinstance(node, dict):
                raise ValueError(f"{location} 不是字段对象。")
            if set(node) - _NODE_METADATA:
                raise ValueError(f"{location} 包含尚不能转换的节点配置：{', '.join(sorted(set(node) - _NODE_METADATA))}。")
            children = node.get("children")
            if children is not None:
                if not isinstance(children, list):
                    raise ValueError(f"{location} 的 children 不是数组。")
                if not source.get("flatten_nested"):
                    raise LookupError("JSON 包含嵌套布局或子表单，请确认是否仅提取其中字段作为平级组件。")
                if node.get("componentCategory") not in {"container", "layout"}:
                    raise ValueError(f"{location} 的容器类型尚不能安全展平。")
                if node.get("props"):
                    raise ValueError(f"{location} 含有无法迁移的容器配置。")
                visit(children, location + ".children")
                continue
            if node.get("componentCategory") in {"container", "layout"}:
                raise ValueError(f"{location} 的容器结构不完整。")
            props = node.get("props", {})
            if not isinstance(props, dict):
                raise ValueError(f"{location} 的 props 不是对象。")
            unknown = set(props) - _FIELD_KEYS - _PROP_METADATA
            if unknown:
                raise ValueError(f"{location} 包含尚不能完整转换的配置：{', '.join(sorted(unknown))}。")
            component = node.get("componentName", node.get("componentType"))
            if "componentName" in node and "componentType" in node and node["componentName"] != node["componentType"]:
                raise ValueError(f"{location} 的组件类型存在冲突。")
            field = {key: deepcopy(props[key]) for key in _FIELD_KEYS if key in props}
            for key in _FIELD_KEYS:
                if key in node:
                    if key in field and field[key] != node[key]:
                        raise ValueError(f"{location} 的 {key} 存在冲突。")
                    field[key] = deepcopy(node[key])
            if "options" in field and not isinstance(field["options"], list):
                raise ValueError(f"{location} 的选项不是受控的显示名和值列表。")
            if "label" not in field and "fieldTitle" in node:
                field["label"] = node["fieldTitle"]
            if component is not None:
                if not isinstance(component, str) or component not in COMPONENT_ALIASES or COMPONENT_ALIASES[component] not in FIELD_COMPONENTS:
                    if not defer_component_resolution or not isinstance(component, str) or not component.strip():
                        raise ValueError(f"{location} 的组件类型“{component}”尚不支持。")
                    result.setdefault("component_issues", []).append({
                        "component_index": len(result["fields"]) + 1, "independent": True,
                        "reason": f"来源类型“{component}”尚未登记，不能换成其他组件。",
                    })
                else:
                    field["component_name"] = COMPONENT_ALIASES[component]
            if any(key in props for key in ("subFormId", "subFormName", "subFormDbName")) and not source.get("flatten_nested"):
                raise LookupError("字段带有子表单来源，请确认是否仅提取为平级组件。")
            result["fields"].append(field)
            result["locations"].append(location)

    try:
        visit(data["fields"], "fields")
    except LookupError as error:
        result.update(status="needs_clarification", question=str(error))
    except (ValueError, RecursionError) as error:
        result.update(status="unsupported", question=f"{error} 未生成部分提案。")
    if result["status"] == "ready" and not result["fields"]:
        result.update(status="unsupported", code="JSON_FIELDS_EMPTY",
                      question="JSON 没有可提取的字段；没有生成部分提案。")
    return result


def json_proposal_ir(requirements, host):
    """Reuse the existing field compiler without exposing attachment identities."""
    converted = deepcopy(requirements)
    if converted["status"] != "ready":
        status = converted["status"]
        question = converted["question"]
        unsupported = status in {"unsupported", "unavailable"}
        slots = {"summary": question, "request_intent": converted["source"]["request_intent"],
                 "code": converted.get("code", "JSON_SOURCE_UNAVAILABLE" if status == "unavailable"
                                       else "JSON_REQUIREMENT_UNSUPPORTED" if unsupported
                                       else "JSON_INFORMATION_REQUIRED")}
        if not unsupported:
            slots.update(question=question, clarification_kind="other")
        return {"plan_items": [{"capability": "proposal.unsupported" if unsupported
                                else "proposal.needs_clarification", "slots": slots}]}
    source = converted["source"]
    source["sheet_name"] = "JSON 字段"
    source["file_name"] = source.get("file_name", "JSON")
    return excel_proposal_ir(converted, host)
