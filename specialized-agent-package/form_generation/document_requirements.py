"""Turn platform-parsed document evidence into validated field requirements."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import re

from .components.validation import validate_schema

_DOCUMENT_EXTENSIONS = re.compile(
    r"\.(?:docx?|pdf|png|jpe?g|gif|webp|bmp|tiff?|heic)(?![A-Za-z0-9_.])",
    re.IGNORECASE,
)
_DOCUMENT_REFERENCE = re.compile(
    r"(?:根据|依据|按照|基于|参考|读取|解析|识别|提取).{0,16}"
    r"(?:文档|文件|附件|图片|照片|截图|扫描件|扫描文件)|"
    r"(?:文档|文件|附件|图片|照片|截图|扫描件).{0,16}"
    r"(?:内容|表单|生成|创建|整理|转换|提取|识别|需求)|"
    r"(?:把|将).{0,12}(?:转成|转为|整理成|生成).{0,8}(?:表单|字段)",
)
_EXPLICIT_DOCUMENT_FORMAT = re.compile(
    r"\.(?:docx?|pdf|png|jpe?g|gif|webp|bmp|tiff?|heic)(?![A-Za-z0-9_.])|"
    r"(?:word文档|文档|图片|照片|截图|扫描件|扫描文件)",
    re.IGNORECASE,
)
_FORM_TASK = re.compile(r"(?:表单|字段|申请单|需求|生成|创建|新增|整理|转换|提取|识别|转成|转为)")
_INCOMPLETE_STATES = {
    "partial", "incomplete", "truncated", "unavailable", "failed", "error",
    "not_complete", "not_ready", "missing", "denied",
}


def requests_document_evidence(value) -> bool:
    """Detect an explicit request to derive form work from a parsed document."""
    strings = []

    def collect(item):
        if isinstance(item, str):
            strings.append(item)
        elif isinstance(item, Mapping):
            for child_key, child in item.items():
                if child_key not in {"document_evidence", "documentEvidence", "resume_component_workflow",
                                     "previous_plan"}:
                    collect(child)
        elif isinstance(item, list):
            for child in item:
                collect(child)

    collect(value)
    text = "\n".join(strings)
    return bool(_FORM_TASK.search(text) and (
        _DOCUMENT_EXTENSIONS.search(text) or _DOCUMENT_REFERENCE.search(text)
        or re.search(r"(?:这个|这份|上面的).{0,10}(?:生成|整理|转换|提取|识别)", text)
    ))


def explicitly_references_document_or_image(value) -> bool:
    strings = []

    def collect(item):
        if isinstance(item, str):
            strings.append(item)
        elif isinstance(item, Mapping):
            for child_key, child in item.items():
                if child_key not in {"excel_source", "json_source", "document_evidence",
                                     "documentEvidence", "resume_component_workflow", "previous_plan"}:
                    collect(child)
        elif isinstance(item, list):
            for child in item:
                collect(child)

    collect(value)
    return bool(_EXPLICIT_DOCUMENT_FORMAT.search("\n".join(strings)))


def document_source_schema(host):
    from .field_clarification import requirements_schema

    field_schema = deepcopy(requirements_schema(host)["properties"]["fields"]["items"])
    field_schema["properties"].pop("props", None)
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["status", "coverage_assessment", "fields", "unsupported_requirements"],
        "properties": {
            "status": {"type": "string", "enum": ["ready", "needs_clarification", "unsupported", "unavailable"]},
            "coverage_assessment": {"type": "string", "enum": ["complete", "incomplete", "uncertain", "unavailable"]},
            "fields": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["field", "source_text"],
                "properties": {
                    "field": field_schema,
                    "source_text": {"type": "string", "minLength": 1, "maxLength": 3000},
                    "location": {"type": "string", "maxLength": 500},
                },
            }},
            "unsupported_requirements": {"type": "array", "items": {"type": "string", "minLength": 1}},
            "question": {"type": "string", "minLength": 1, "maxLength": 4000},
            "reason": {"type": "string", "minLength": 1, "maxLength": 4000},
            "form_title": {"type": "string", "minLength": 1, "maxLength": 4000},
        },
    }


def validate_document_source(value, host):
    schema = document_source_schema(host)
    validate_schema(value, schema)
    source = deepcopy(value)
    if source["status"] == "ready":
        if source["coverage_assessment"] != "complete":
            raise ValueError("文档材料未被确认完整，不能生成可交付字段。")
        if not source["fields"]:
            raise ValueError("文档材料没有提取到可核验的字段来源。")
    elif source["status"] == "needs_clarification":
        if not source.get("question"):
            raise ValueError("文档需求存在歧义时必须给出业务澄清问题。")
    elif source["status"] in {"unsupported", "unavailable"}:
        if not source.get("reason") and not source["unsupported_requirements"]:
            raise ValueError("文档需求无法支持时必须说明具体原因。")
    from .field_clarification import validate_field_shape

    for index, item in enumerate(source["fields"]):
        validate_field_shape(item["field"], index=index, complete=False)
    return source


def evidence_has_explicit_gap(evidence):
    """Recognize explicit provider gap markers without interpreting unknown enums."""
    for key in ("status", "reason_code"):
        value = evidence.get(key)
        if isinstance(value, str) and _has_incomplete_state(value):
            return True
    coverage = evidence.get("coverage")
    if isinstance(coverage, str) and _has_incomplete_state(coverage):
        return True

    def inspect(value):
        if isinstance(value, Mapping):
            for key, child in value.items():
                normalized = str(key).strip().lower().replace("-", "_")
                if normalized in {"complete", "is_complete", "fully_covered"} and child is False:
                    return True
                if normalized in {"truncated", "is_truncated", "partial", "is_partial"} and child is True:
                    return True
                if normalized in {"status", "state", "coverage_status", "reason_code"}:
                    if isinstance(child, str) and _has_incomplete_state(child):
                        return True
                if inspect(child):
                    return True
        elif isinstance(value, list):
            return any(inspect(child) for child in value)
        return False

    return inspect(evidence.get("coverage"))


def _has_incomplete_state(value):
    state = value.strip().lower().replace("-", "_").replace(" ", "_")
    return state in _INCOMPLETE_STATES or any(
        token in state for token in ("partial", "incomplete", "truncated", "unavailable", "failed",
                                     "not_complete", "not_ready")
    )


def evidence_has_messages(evidence):
    messages = evidence.get("messages")
    return bool(messages) and (isinstance(messages, (str, list, Mapping)))


def document_evidence_packet(value):
    if isinstance(value, Mapping):
        read = value.get
    else:
        read = lambda key, default=None: getattr(value, key, default)
    packet = {
        "status": read("status"),
        "reason_code": read("reason_code"),
        "coverage": read("coverage"),
        "messages": read("messages"),
    }
    return _json_value(packet)


def _json_value(value):
    if hasattr(value, "model_dump") and callable(value.model_dump):
        return _json_value(value.model_dump(mode="json"))
    if hasattr(value, "dict") and callable(value.dict):
        return _json_value(value.dict())
    if isinstance(value, Mapping):
        return {str(key): _json_value(child) for key, child in value.items()}
    if isinstance(value, list):
        return [_json_value(child) for child in value]
    if isinstance(value, tuple):
        return [_json_value(child) for child in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError("平台文档证据包含无法序列化的状态；未截断或改写原始材料。")
