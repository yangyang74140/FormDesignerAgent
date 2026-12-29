"""Resolve existing-field bindings from frozen canvas sources and real API evidence."""
from collections.abc import Mapping
from copy import deepcopy
from urllib.parse import urlsplit
import hashlib

from .components.validation import reject, validate_schema

RELATED_FIELD_PATH = "/api/intellidraw/v1/form/designer/get/getType"
SOURCE_TYPES = {
    "AssociateForm": "form", "AssociateDocument": "document", "AssociateProcess": "process",
    "PersonSelect": "person", "DepartmentSelect": "department",
}
SOURCE_LABELS = {"form": "关联表单", "document": "关联文档", "process": "关联流程",
                 "person": "人员选择", "department": "部门选择"}
VALUE_SCHEMA = {"type": "object", "additionalProperties": False,
    "required": ["sourceNodeId", "relatedType", "componentName", "relatedFieldId"],
    "properties": {
        "sourceNodeId": {"type": "string", "minLength": 1, "maxLength": 200},
        "relatedType": {"enum": list(SOURCE_LABELS)},
        "relatedFieldId": {"type": "string", "minLength": 1, "maxLength": 200},
        "relatedFormId": {"type": "string", "minLength": 1, "maxLength": 200},
        "label": {"type": "string", "minLength": 1, "maxLength": 1000},
    }}


def value_schema(component):
    schema = deepcopy(VALUE_SCHEMA)
    schema["properties"]["componentName"] = {"const": component}
    return schema


def supports_component(component):
    from .components import PROPERTY_COMPONENTS, get_component_rules
    return component in PROPERTY_COMPONENTS and get_component_rules(component).related_field_enabled


def _identifier(value):
    if isinstance(value, str) and value.strip():
        return value
    if type(value) in (int, float):
        from math import isfinite
        if abs(value) <= 9007199254740991 and isfinite(value) and int(value) == value:
            return str(int(value))
    return ""


def _nodes(schema):
    result, ids, names = [], set(), set()

    def walk(fields, excluded=False):
        if not isinstance(fields, list):
            reject("INVALID_SNAPSHOT", "关联来源画布节点列表无效。")
        for node in fields:
            if (not isinstance(node, Mapping) or not isinstance(node.get("props", {}), Mapping)
                    or not isinstance(node.get("id"), str) or not node["id"].strip() or node["id"].strip() in ids):
                reject("INVALID_SNAPSHOT", "关联来源画布节点无效或身份重复。")
            ids.add(node["id"].strip())
            name = node.get("props", {}).get("name")
            if isinstance(name, str) and name.strip():
                if name.strip() in names:
                    reject("RELATED_SOURCE_AMBIGUOUS", "画布数据库字段名称重复，不能猜测关联身份。")
                names.add(name.strip())
            skip = excluded or node.get("componentName") == "CustomSubForm"
            if not skip:
                result.append(node)
            walk(node.get("children", []), skip)
    walk(schema.get("fields", []))
    return result


def _form_id(props):
    associated = props.get("associateForm")
    associated = associated if isinstance(associated, Mapping) else {}
    value = next((value for value in (associated.get("formId"), associated.get("id"),
        props.get("formId"), props.get("id"), props.get("dataFormId"), props.get("bindFormId"))
        if value is not None), None)
    identifier = _identifier(value).strip()
    return identifier if len(identifier) <= 200 else ""


def _node_name(node, nodes):
    name = node.get("props", {}).get("name")
    if (not isinstance(name, str) or not name.strip()
            or sum(isinstance(other.get("props", {}).get("name"), str)
                   and other["props"]["name"].strip() == name.strip() for other in nodes) != 1):
        reject("RELATED_SOURCE_AMBIGUOUS", "关联节点或目标的数据库字段名称缺失或不唯一，不能猜测绑定。")
    return name.strip()


def sources(schema, target_id):
    result, nodes = [], _nodes(schema)
    target = next((node for node in nodes if node["id"] == target_id), None)
    if target is None:
        reject("RELATED_TARGET_UNSUPPORTED", "关联目标不在本轮真实画布中。")
    component = target.get("componentName")
    for node in nodes:
        if node.get("componentName") not in SOURCE_TYPES or node["id"] == target_id:
            continue
        props, kind = node.get("props", {}), SOURCE_TYPES[node["componentName"]]
        if props.get("isSystem") is True or node.get("componentCategory") == "system" or node.get("semanticType") == "system":
            continue
        name = _node_name(node, nodes)
        if len(node["id"]) > 200:
            reject("RELATED_SOURCE_AMBIGUOUS", "关联来源身份超出已登记范围。")
        form_id = _form_id(props) if kind == "form" else ""
        if kind == "form" and not form_id:
            continue
        title = (props.get("customTitle") if props.get("enableCustomTitle") is True
                 and isinstance(props.get("customTitle"), str) and props["customTitle"].strip()
                 else props.get("label"))
        result.append({"sourceNodeId": node["id"], "sourceName": name, "relatedType": kind,
            "componentName": component, "label": title if isinstance(title, str) and title.strip() else SOURCE_LABELS[kind],
            **({"relatedFormId": form_id} if form_id else {})})
    return result


def _source_identity(source):
    return {key: source[key] for key in ("sourceNodeId", "relatedType", "componentName", "relatedFormId")
            if key in source}


def validate_binding(node, value, schema, metadata=None):
    component = node.get("componentName")
    if not supports_component(component):
        reject("UNSUPPORTED_PROPERTY", "当前组件未开放关联字段配置。")
    validate_schema(value, value_schema(component))
    source = next((item for item in sources(schema, node["id"])
                   if item["sourceNodeId"] == value["sourceNodeId"]), None)
    if source is None or _source_identity(source) != _source_identity(value):
        reject("RELATED_SOURCE_STALE", "关联来源不存在、类型不符或关联表单已经变化。")
    evidence = metadata.get(node["id"]) if isinstance(metadata, Mapping) else None
    if not isinstance(evidence, Mapping) or _source_identity(evidence) != _source_identity(source):
        reject("MISSING_REMOTE_METADATA", "缺少本轮所选来源的真实字段目录。")
    fields = evidence.get("fields")
    if (not isinstance(fields, list) or not fields or any(not isinstance(field, Mapping)
            or not {"id", "label"} <= set(field) or set(field) - {"id", "label", "fieldType", "dataFormId"}
            or "fieldType" in field and not isinstance(field["fieldType"], str)
            or "dataFormId" in field and (not isinstance(field["dataFormId"], str)
                or not field["dataFormId"].strip() or len(field["dataFormId"]) > 200)
            or not isinstance(field["id"], str)
            or not field["id"].strip() or len(field["id"]) > 200
            or not isinstance(field["label"], str) or not field["label"].strip()
            or len(field["label"]) > 1000 for field in fields)
            or len({field["id"] for field in fields}) != len(fields)):
        reject("INVALID_REMOTE_METADATA", "关联字段目录无效或存在重复字段标识。")
    field = next((item for item in fields if item["id"] == value["relatedFieldId"]), None)
    if field is None or "label" in value and value["label"] != field["label"]:
        reject("RELATED_FIELD_STALE", "所选关联字段不在本轮真实目录中，或字段名称已变化。")
    return source


def _root_mapping(schema):
    props = schema.get("props", {})
    if not isinstance(props, Mapping):
        reject("INVALID_SNAPSHOT", "表单属性快照无效。")
    root = props.get("relatedFields", {})
    if not isinstance(root, Mapping):
        reject("RELATED_MAPPING_INVALID", "原表单关联映射结构无效，未改写绑定。")
    return root


def _legacy_text(value):
    if isinstance(value, str):
        return value
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Mapping):
        return "[object Object]"
    if isinstance(value, list):
        return ",".join("" if child is None else _legacy_text(child) for child in value)
    return _identifier(value)


def _target_matches(entry, name):
    return (isinstance(entry, Mapping) and "relatedComponentName" in entry
            and _legacy_text(entry["relatedComponentName"]).strip() == name)


def _target_entries(root, name):
    matches = [(source_name, entry) for source_name, raw in root.items()
               for entry in (raw if isinstance(raw, list) else [raw]) if _target_matches(entry, name)]
    if len(matches) > 1:
        reject("RELATED_MAPPING_AMBIGUOUS", "目标字段存在多条关联映射，不能自动去重或猜测旧来源。")
    return matches


def _resolve_source(node, value, schema):
    nodes = _nodes(schema)
    name = _node_name(node, nodes)
    matches = _target_entries(_root_mapping(schema), name)
    available = sources(schema, node["id"])
    if "sourceNodeId" in value:
        candidates = [source for source in available if source["sourceNodeId"] == value["sourceNodeId"]
                      and source["relatedType"] == value.get("relatedType")]
        if value.get("relatedType") == "form" and _identifier(value.get("relatedFormId")).strip():
            candidates = [source for source in candidates
                          if source.get("relatedFormId") == _identifier(value["relatedFormId"]).strip()]
    elif matches:
        source_name, entry = matches[0]
        if (entry.get("relatedType") != value.get("relatedType")
                or not _identifier(value.get("relatedFieldId"))
                or _identifier(entry.get("relatedFieldId")) != _identifier(value.get("relatedFieldId"))):
            reject("RELATED_MAPPING_AMBIGUOUS", "节点绑定与根关联映射不一致，不能猜测旧来源。")
        candidates = [source for source in available if source["sourceName"] == source_name
                      and source["relatedType"] == value.get("relatedType")]
    else:
        candidates = [source for source in available if source["relatedType"] == value.get("relatedType")]
        if value.get("relatedType") == "form" and _identifier(value.get("relatedFormId")).strip():
            candidates = [source for source in candidates
                          if source.get("relatedFormId") == _identifier(value["relatedFormId"]).strip()]
    if len(candidates) != 1:
        reject("RELATED_SOURCE_AMBIGUOUS", "原有关联来源无法唯一确定，请先在设计器核对绑定。")
    return candidates[0]


def validate_previous(node, schema):
    nodes = _nodes(schema)
    if not any(item.get("id") == node["id"] for item in schema.get("fields", [])):
        reject("RELATED_TARGET_UNSUPPORTED", "关联字段配置仅支持真实顶层字段。")
    _target_entries(_root_mapping(schema), _node_name(node, nodes))
    previous = node.get("props", {}).get("relatedField")
    if isinstance(previous, Mapping):
        _resolve_source(node, previous, schema)


def _bind_form_id(node, field):
    if node.get("componentName") == "AssociateForm":
        props = node.get("props", {})
        config = {**(props.get("associateForm") if isinstance(props.get("associateForm"), Mapping) else {}),
                  **(props.get("associateProcess") if isinstance(props.get("associateProcess"), Mapping) else {}),
                  **props}
        raw = next((config[key] for key in ("formId", "id", "dataFormId", "bindFormId")
                    if config.get(key) is not None), None)
        if raw is not None:
            identifier = _identifier(raw)
            if not identifier and not isinstance(raw, str):
                reject("RELATED_MAPPING_INVALID", "目标关联表单的绑定身份无效，不能猜测或字符串化对象。")
            if identifier.strip():
                return identifier.strip()
    if field.get("fieldType") == "AssociateForm" and field.get("dataFormId"):
        return field["dataFormId"]
    return None


def simulate_binding(node, after, context, candidate_schema):
    original_schema = context["currentSchema"]
    previous = next((item for item in _nodes(original_schema) if item["id"] == node["id"]), None)
    if previous is None:
        reject("RELATED_TARGET_UNSUPPORTED", "关联字段配置仅支持真实顶层字段。")
    validate_previous(previous, original_schema)
    name = _node_name(previous, _nodes(original_schema))
    root = _root_mapping(candidate_schema)
    updated = deepcopy(dict(root))
    for source_name, raw in root.items():
        if isinstance(raw, list):
            remaining = [entry for entry in raw if not _target_matches(entry, name)]
            if remaining != raw:
                if remaining:
                    updated[source_name] = remaining
                else:
                    updated.pop(source_name)
        elif _target_matches(raw, name):
            updated.pop(source_name)
    if after["exists"]:
        value = after["value"]
        source = _resolve_source(node, value, candidate_schema)
        source_name = source["sourceName"]
        title = next((value for value in (node.get("props", {}).get("label"), node.get("title"), name)
                      if value is not None), name)
        entry = {"relatedComponentName": name, "componentType": node["componentName"], "label": str(title),
                 "relatedType": value["relatedType"], "relatedFieldId": value["relatedFieldId"]}
        target = context.get("target", {})
        form_id = target.get("formId") if target.get("formId") is not None else target.get("schemaId")
        if form_id:
            entry["formId"] = form_id
        evidence = getattr(context, "related_metadata", {}).get(node["id"], {})
        field = next((field for field in evidence.get("fields", []) if field.get("id") == value["relatedFieldId"]), {})
        bind_form_id = _bind_form_id(node, field)
        if bind_form_id is not None:
            entry["bindFormId"] = bind_form_id
        raw = updated.get(source_name, [])
        if (not isinstance(raw, (list, Mapping))
                or isinstance(raw, list) and any(not isinstance(item, Mapping) for item in raw)):
            reject("RELATED_MAPPING_INVALID", "所选来源含无法安全合并的关联映射，未覆盖原数据。")
        updated[source_name] = [*(raw if isinstance(raw, list) else [raw]), entry]
    if updated != root:
        candidate_schema.setdefault("props", {})["relatedFields"] = updated
    if after["exists"]:
        current, visited = node, set()
        while isinstance(current.get("props", {}).get("relatedField"), Mapping):
            if current["id"] in visited:
                reject("RELATED_BINDING_CYCLE", "关联来源存在循环绑定，不能应用。")
            visited.add(current["id"])
            source = _resolve_source(current, current["props"]["relatedField"], candidate_schema)
            current = next(item for item in _nodes(candidate_schema) if item["id"] == source["sourceNodeId"])


def _field_label(value):
    if isinstance(value, str):
        return value
    if type(value) in (int, float):
        from math import isfinite
        if abs(value) <= 9007199254740991 and isfinite(value):
            return str(int(value)) if int(value) == value else str(value)
    if isinstance(value, Mapping):
        for key in ("zh_CN", "zh", "label", "name", "title", "text"):
            child = value.get(key)
            if isinstance(child, (str, int, float)) and not isinstance(child, bool):
                label = _field_label(child)
                if label.strip():
                    return label
    return ""


def normalize_fields(payload):
    data = payload.get("data") if isinstance(payload, Mapping) else None
    data = payload if data is None else data
    wrapper = data if isinstance(data, Mapping) else {}
    nested = wrapper.get("data")
    nested = nested if isinstance(nested, Mapping) else {}
    current = next((value for value in (data, wrapper.get("list"), wrapper.get("records"),
        wrapper.get("items"), wrapper.get("data"), nested.get("list"), nested.get("records"))
        if isinstance(value, list)), None)
    if current is None:
        reject("INVALID_REMOTE_METADATA", "关联字段接口的目录结构无法识别。")
    totals = []
    for envelope in (payload, data, nested):
        if not isinstance(envelope, Mapping):
            continue
        if "code" in envelope and (type(envelope["code"]) not in (str, int, float)
                                    or envelope["code"] not in (0, 200, "0", "200")):
            reject("RELATED_METADATA_UNAVAILABLE", "关联字段接口未成功返回，请检查当前业务登录与访问权限。")
        if envelope.get("success") is False:
            reject("RELATED_METADATA_UNAVAILABLE", "关联字段接口读取失败，未生成绑定建议。")
        cursor = envelope.get("nextCursor")
        if (envelope.get("complete") is False or cursor is not None and cursor != ""
                or any(envelope.get(key) is True for key in ("hasMore", "hasNext", "truncated"))):
            reject("RELATED_METADATA_INCOMPLETE", "字段目录尚未完整返回，不能用部分候选代替完整目录。")
        if "total" in envelope:
            total = envelope["total"]
            if type(total) not in (int, float) or not _identifier(total) or total < 0:
                reject("INVALID_REMOTE_METADATA", "字段目录的总数标记无效。")
            totals.append(total)
    result, seen = [], set()

    def visit(items, path=()):
        for item in items:
            if not isinstance(item, Mapping):
                reject("INVALID_REMOTE_METADATA", "关联字段目录条目不是有效对象。")
            raw_key = next((item[name] for name in
                            ("fieldKey", "fieldName", "dbName", "dataKey", "dataIndex", "id", "key", "value")
                            if item.get(name) is not None), None)
            key = _identifier(raw_key)
            if raw_key is not None and not key:
                reject("INVALID_REMOTE_METADATA", "关联字段目录身份类型无效，不能改用其他标识。")
            title = next((label for name in ("label", "title", "name", "fieldTitle")
                          if (label := _field_label(item.get(name)))), key)
            children = item.get("children")
            if "children" in item and not isinstance(children, list):
                reject("INVALID_REMOTE_METADATA", "关联字段目录的分组结构无效。")
            if key:
                label = " / ".join((*path, title or key))
                if key in seen or len(key) > 200 or not label.strip() or len(label) > 1000:
                    reject("RELATED_FIELD_AMBIGUOUS", "关联字段标识重复或超出已登记范围，不能截断或猜测。")
                seen.add(key)
                field = {"id": key, "label": label}
                field_type = item.get("fieldType")
                field_type = item.get("type") if field_type is None else field_type
                if isinstance(field_type, str):
                    if field_type:
                        field["fieldType"] = field_type
                elif type(field_type) in (int, float):
                    from math import isfinite
                    if isfinite(field_type):
                        field["fieldType"] = str(int(field_type)) if int(field_type) == field_type else str(field_type)
                if item.get("dataFormId") is not None:
                    data_form_id = _identifier(item["dataFormId"])
                    if not data_form_id or len(data_form_id) > 200:
                        reject("INVALID_REMOTE_METADATA", "关联字段目录的绑定表单身份无效。")
                    field["dataFormId"] = data_form_id
                result.append(field)
            if children:
                visit(children, (*path, title) if title else path)
            elif not key:
                reject("INVALID_REMOTE_METADATA", "关联字段目录条目缺少真实字段标识。")
    visit(current)
    if any(total != len(current) for total in totals):
        reject("RELATED_METADATA_INCOMPLETE", "字段目录总数与返回条目不一致，不能用不完整候选继续绑定。")
    return result


def _connection(context):
    from .proposal import _host_context_source
    source = _host_context_source(context)
    config = source.get("service_config") if isinstance(source, Mapping) else None
    base = config.get("base_url") if isinstance(config, Mapping) else None
    token = source.get("request_token") if isinstance(source, Mapping) else None
    try:
        parsed = urlsplit(base if isinstance(base, str) else "")
        port = parsed.port
    except ValueError:
        reject("RELATED_API_UNAVAILABLE", "业务接口地址无效，未读取关联字段。")
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in {"", "/"}
            or port is not None and not 1 <= port <= 65535):
        reject("RELATED_API_UNAVAILABLE", "缺少合法业务服务根地址，请检查宿主地址适配。")
    if not isinstance(token, str) or not token.strip() or "\r" in token or "\n" in token:
        reject("RELATED_AUTH_UNAVAILABLE", "当前业务登录信息不可用，无法读取关联字段。")
    return base.rstrip("/") + RELATED_FIELD_PATH, token


async def read_fields(context, source):
    url, token = _connection(context)
    post = getattr(getattr(context, "http", None), "post", None)
    if not callable(post):
        reject("RELATED_API_UNAVAILABLE", "当前平台未装配公开 HTTP 读取能力，未编造字段候选。")
    if not supports_component(source.get("componentName")):
        reject("RELATED_TARGET_UNSUPPORTED", "当前组件未开放关联字段目录读取。")
    params = {"type": source["componentName"], "relatedType": source["relatedType"]}
    if "relatedFormId" in source:
        params["formId"] = source["relatedFormId"]
    try:
        response = await post(url, json=params, headers={"Authorization": token}, timeout_ms=15000,
                              follow_redirects=False)
        if not 200 <= response.status_code < 300:
            reject("RELATED_METADATA_UNAVAILABLE", "关联字段接口未成功返回，请检查业务访问权限或服务状态。")
        fields = normalize_fields(response.json())
    except Exception as error:
        from .components.validation import Rejected
        if isinstance(error, Rejected):
            raise
        reject("RELATED_METADATA_UNAVAILABLE", "关联字段读取失败；未生成候选或变更，请检查业务服务与登录状态。")
    if not fields:
        reject("RELATED_FIELDS_EMPTY", "所选来源没有可关联到当前组件的字段，未生成绑定建议。")
    return {**_source_identity(source), "fields": fields}


def _option_id(prefix, value):
    return prefix + hashlib.sha256(value.encode()).hexdigest()[:24]


async def complete_plan(context, data, host, item, questions):
    if (item["operation"] != "property_changes" or not supports_component(item["component_name"])
            or "relatedField" not in item["properties"] or item.get("relatedFieldComplete")):
        return False
    from .host import node_index
    from .guidance import _value
    node = node_index(host["currentSchema"])[item["node_id"]]
    validate_previous(node, host["currentSchema"])
    frozen = next((op for op in item.get("frozenOperations", []) if op["property"] == "relatedField"), None)
    if frozen and frozen["operation"] == "clear":
        item["relatedFieldComplete"] = True
        item["resolvedPlanProperties"] = list(dict.fromkeys([*item.get("resolvedPlanProperties", []), "relatedField"]))
        return True
    if frozen and frozen["operation"] != "set":
        reject("OPERATION_UNSUPPORTED", "关联字段首期仅支持设置、改绑与解除关联。")
    phase = item.setdefault("relatedFieldSelection", {})
    explicit = next((entry["value"] for entry in item.get("confirmed", [])
                     if entry["property"] == "relatedField"), None)
    if explicit is not None:
        validate_schema(explicit, value_schema(node["componentName"]))
    available = sources(host["currentSchema"], node["id"])
    if not available:
        reject("RELATED_SOURCES_EMPTY", "当前画布没有可用的关联表单、文档、流程、人员或部门来源。")
    if "sourceNodeId" not in phase:
        positions = {node["id"]: index for index, node in enumerate(_nodes(host["currentSchema"]), 1)}
        options = [{"id": _option_id("source:", source["sourceNodeId"]), "label": source["label"],
                    "description": SOURCE_LABELS[source["relatedType"]] + (
                        f'；画布第{positions[source["sourceNodeId"]]}项'
                        if sum(other["label"] == source["label"] for other in available) > 1 else "")}
                   for source in available]
        answer = await questions.request(key=f"{item['itemId']}:related-source",
            question=f'“{item["label"] or "当前字段"}”要关联哪个来源？', options=options,
            allow_free_text=False, max_rounds=128)
        selected = next((source for source, option in zip(available, options)
                         if option["id"] == _value(answer, "selected_option_id")), None)
        if selected is None:
            reject("RELATED_SOURCE_INVALID", "请选择本轮问题中提供的关联来源。")
        phase["sourceNodeId"] = selected["sourceNodeId"]
        return True
    source = next((source for source in available if source["sourceNodeId"] == phase["sourceNodeId"]), None)
    if source is None:
        reject("RELATED_SOURCE_STALE", "所选关联来源已变化，请基于最新画布重新发起。")
    if "evidence" not in phase:
        phase["evidence"] = await read_fields(context, source)
        return True
    evidence = phase["evidence"]
    options = [{"id": _option_id("field:", field["id"]), "label": field["label"]}
               for field in evidence["fields"]]
    answer = await questions.request(key=f"{item['itemId']}:related-field",
        question=f'从“{source["label"]}”中选择要关联到“{item["label"] or "当前字段"}”的字段。',
        options=options, allow_free_text=False, max_rounds=128)
    field = next((field for field, option in zip(evidence["fields"], options)
                  if option["id"] == _value(answer, "selected_option_id")), None)
    if field is None:
        reject("RELATED_FIELD_INVALID", "请选择本轮真实目录中的关联字段。")
    value = {**_source_identity(source), "relatedFieldId": field["id"], "label": field["label"]}
    validate_binding(node, value, host["currentSchema"], {node["id"]: evidence})
    if explicit is not None and any(value.get(key) != expected for key, expected in explicit.items()):
        reject("RELATED_SELECTION_CONFLICT", "本轮选择与已经明确的关联要求不一致，未覆盖原要求或生成部分变更。")
    item["confirmed"] = [entry for entry in item.get("confirmed", []) if entry["property"] != "relatedField"]
    item["confirmed"].append({"property": "relatedField", "value": value})
    item["frozenOperations"] = [op for op in item.get("frozenOperations", []) if op["property"] != "relatedField"]
    item["frozenOperations"].append({"node_id": node["id"], "property": "relatedField", "operation": "set", "value": value})
    item["resolvedPlanProperties"] = list(dict.fromkeys([*item.get("resolvedPlanProperties", []), "relatedField"]))
    item["relatedFieldComplete"] = True
    return True


def metadata(data):
    if not isinstance(data, Mapping):
        return {}
    return {item["node_id"]: deepcopy(item["relatedFieldSelection"]["evidence"])
            for item in data.get("items", []) if item.get("relatedFieldComplete")
            and item.get("relatedFieldSelection", {}).get("evidence")}
