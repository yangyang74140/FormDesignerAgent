"""Freeze native XLSX table material into additive field requirements."""

from collections.abc import Mapping
from copy import deepcopy
import re

from .components import COMPONENT_ALIASES, FIELD_COMPONENTS, get_component_rules
from .components.validation import validate_schema
from .creation import requires_name

EXCEL_MATERIAL_RULE = (
    "XLSX由平台原生解析，模型消费解析后的文本或表格，不要求取得原始XLSX二进制。"
    "原生解析文本只要保留真实文件名、工作表、行列对应关系及完整选定范围，就是可用材料；不能仅因是文本抽取结果要求重新上传。"
    "附件ID、文件卡片或摘要不等于完整表格。预览字符数及上限不等于文件总长度，也不能单凭该标记断言截断或完整；"
    "根据实际表头、选定字段行及范围覆盖判断，不能猜测未读内容。"
    "确有截断时，只能使用本轮已公开且获授权的平台读取能力补读；没有此能力或补读后仍缺内容，明确说明平台未提供完整解析内容及缺失范围，"
    "不虚构读取工具、SDK参数或已补读事实，不把系统材料缺口变成重复上传或业务澄清。"
    "完整材料先逐行转换成excel_source，再由Python提取字段并整批编译，最终交付form_proposal确认提案；不能只返回执行计划、操作教程或普通文本。"
    "字段说明表除按列排列的field_spec外，还支持vertical_field_spec：每行一项字段名称，columns为所选范围的真实Excel列字母，"
    "header_row为所选范围首行，rows保留该范围逐行单元格；字段名称列默认是首列，可用field_column_index明确指定。"
    "纵向清单标题和说明行须排除在所选字段范围之外；字段名称列外的非空内容不能忽略或猜义。"
    "必须保留选定范围内每一条非空数据行及其来源顺序；不能因为字段标题以“示例：”开头就自行删除、跳过或判为模板示例。"
    "只有原生解析结果明确标记该行非数据，或用户明确排除该行时才可不导入。字段长度是来源信息，不是必填配置，不得要求补长度才能生成。"
    "统计／概览工作表中的公式、汇总标签、统计结果和样本值不是字段选项来源；不得从SUMIF/COUNTIF等公式或统计分组反推静态选项。"
    "多工作表未明确范围时先询问要使用哪些工作表，不默认全选或将统计概览转成表单字段；数据表样本只辅助类型判断，不推导必填、选项或默认值。"
)

_EXCEL_REFERENCE = re.compile(
    r"(?:根据|依据|按照|基于|参考|读取|解析|提取|处理|导入|使用|只用|仅用).{0,40}"
    r"(?:\.xlsx(?![A-Za-z0-9_.])|(?:excel|xlsx)(?![A-Za-z0-9_])|工作表|主表)|"
    r"(?:\.xlsx(?![A-Za-z0-9_.])|(?:excel|xlsx)(?![A-Za-z0-9_])).{0,24}"
    r"(?:生成|创建|整理|转换|提取|导入)",
    re.IGNORECASE,
)
_GENERIC_FILE_REQUEST = re.compile(r"(?:解析|读取|提取|识别|整理|导入|根据|按照|使用|参考).{0,12}(?:这个|该|此|上传的)?(?:文件|附件)")


def has_xlsx_attachment(value):
    if isinstance(value, Mapping):
        for key in ("attachments", "attachment", "files", "file", "artifact_identities"):
            if key in value and has_xlsx_attachment(value[key]):
                return True
        for key in ("filename", "file_name", "name", "path"):
            name = value.get(key)
            if isinstance(name, str) and name.lower().split("?", 1)[0].endswith(".xlsx"):
                return True
        return False
    if isinstance(value, list):
        return any(has_xlsx_attachment(item) for item in value)
    return False


def requests_excel_material(value):
    """Recognize source requests, not an Upload field's allowed file formats."""
    if isinstance(value, str):
        return bool(re.search(r"表单|字段|导入|提取|生成|创建", value) and _EXCEL_REFERENCE.search(value))
    if isinstance(value, Mapping):
        request_text = " ".join(
            child for key in ("user_input", "original_request", "text", "content", "message")
            if isinstance((child := value.get(key)), str)
        )
        generic_xlsx_request = bool(_GENERIC_FILE_REQUEST.search(request_text) and has_xlsx_attachment(value))
        return "excel_source" in value or generic_xlsx_request or any(
            requests_excel_material(child) for key, child in value.items()
            if key not in {"json_source", "document_evidence", "documentEvidence", "task_plan",
                           "tool_requirement_summary", "resume_component_workflow", "previous_plan"}
        )
    if isinstance(value, list):
        return any(requests_excel_material(child) for child in value)
    return False


SOURCE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["status", "request_intent"],
    "properties": {
        "status": {"type": "string", "enum": ["ready", "needs_clarification", "unsupported", "unavailable"]},
        "request_intent": {"type": "string", "enum": ["form_creation", "field_change"]},
        "question": {"type": "string", "minLength": 1, "maxLength": 4000},
        "file_name": {"type": "string", "minLength": 1, "maxLength": 255},
        "sheet_name": {"type": "string", "minLength": 1, "maxLength": 100},
        "table_kind": {"type": "string", "enum": ["field_spec", "vertical_field_spec", "data_table"]},
        "header_row": {"type": "integer", "minimum": 1, "maximum": 1048576},
        "start_column": {"type": "integer", "minimum": 1, "maximum": 16384},
        "field_column_index": {"type": "integer", "minimum": 0, "maximum": 63},
        "complete": {"type": "boolean"},
        "columns": {"type": "array", "minItems": 1, "maxItems": 64,
                    "items": {"type": "string", "maxLength": 500}},
        "rows": {"type": "array", "maxItems": 64, "items": {
            "type": "array", "maxItems": 64,
            "items": {"type": ["string", "number", "boolean", "null"], "maxLength": 4000}}},
        "type_hints": {"type": "array", "maxItems": 64, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["column_index", "component_name", "reason"],
            "properties": {
                "column_index": {"type": "integer", "minimum": 0, "maximum": 63},
                "component_name": {"type": "string", "minLength": 1},
                "reason": {"type": "string", "minLength": 1, "maxLength": 500},
            }}},
        "target": {"type": "object", "additionalProperties": False, "required": ["kind"],
                   "properties": {
                       "kind": {"type": "string", "enum": ["root", "relative"]},
                       "index": {"type": "integer", "minimum": 0},
                       "anchorNodeId": {"type": "string", "minLength": 1},
                       "anchorName": {"type": "string", "minLength": 1},
                       "anchorLabel": {"type": "string", "minLength": 1},
                       "useSelection": {"type": "boolean"},
                       "position": {"type": "string", "enum": ["before", "after"]},
                   }},
        "flatten_subforms": {"type": "boolean"},
    },
}
_TABLE_KEYS = {"sheet_name", "table_kind", "header_row", "start_column", "field_column_index",
               "complete", "columns", "rows", "type_hints"}
SOURCE_SCHEMA["properties"]["tables"] = {
    "type": "array", "minItems": 1, "items": {
        "type": "object", "additionalProperties": False,
        "required": ["sheet_name", "table_kind", "header_row", "complete", "columns", "rows"],
        "properties": {key: deepcopy(SOURCE_SCHEMA["properties"][key]) for key in sorted(_TABLE_KEYS)},
    },
}

_HEADERS = {
    "label": {"字段名称", "字段标题", "字段名", "表单项", "名称", "标题", "label", "field label"},
    "component_name": {"类型", "字段类型", "组件类型", "控件类型", "type", "component"},
    "required": {"必填", "是否必填", "required"},
    "options": {"选项", "可选值", "选项值", "选项内容", "options"},
    "description": {"说明", "描述", "字段说明", "描述信息", "description"},
    "placeholder": {"占位提示", "占位符", "placeholder"},
    "name": {"数据库字段名称", "数据库字段名", "字段编码", "field name"},
    "sequence": {"序号", "序"},
    "table_name": {"数据库表名"},
    "field_length": {"字段长度"},
}
_IGNORED_COLUMNS = {"sequence", "table_name", "field_length"}
_BOOLEAN = {**{v: True for v in ("是", "必填", "true", "yes", "y", "1", "*")},
            **{v: False for v in ("否", "非必填", "不必填", "可选", "false", "no", "n", "0")}}
_AMBIGUOUS_TYPES = {"文本", "字符串", "string", "单选", "多选", "日期时间"}


def _text(value):
    return "" if value is None else str(value).strip()


def _column_name(index):
    result = ""
    while index >= 0:
        index, remainder = divmod(index, 26)
        result = chr(65 + remainder) + result
        index -= 1
    return result


def _options(text, label):
    parts = [part.strip() for part in re.split(r"[\n;；、,，]", text) if part.strip()]
    if (label == "性别" and len(parts) == 2 and set(parts) == {"男", "女"}):
        return [{"label": part, "value": part} for part in parts]
    options = []
    for part in parts:
        if re.search(r"[=＝]", part):
            pair = re.split(r"[=＝]", part, maxsplit=1)
        else:
            pair = list(reversed(re.split(r"[:：]", part, maxsplit=1)))
        if len(pair) != 2 or not all(value.strip() for value in pair):
            raise ValueError(f"“{label}”的选项是“{text}”，请补充每项的真实保存值，例如“在职=employee”或“employee:在职”。")
        options.append({"label": pair[0].strip(), "value": pair[1].strip()})
    if not options:
        raise ValueError(f"“{label}”缺少真实选项，请补充显示名和保存值。")
    return options


def _extract_tables(source, result, *, defer_component_resolution=False):
    if set(source) & (_TABLE_KEYS - {"complete"}):
        raise ValueError("Excel 多表材料不能同时声明单表范围，不能猜测使用哪份字段。")
    if len({(table["sheet_name"], table["header_row"], table.get("start_column", 1))
            for table in source["tables"]}) != len(source["tables"]):
        raise ValueError("Excel 多表材料包含重复的表格范围，不能重复导入。")
    problems = []
    for table in source["tables"]:
        extracted = extract_excel_requirements({
            "status": "ready", "request_intent": source["request_intent"],
            "file_name": source["file_name"], "flatten_subforms": source.get("flatten_subforms", False),
            **table,
        }, defer_component_resolution=defer_component_resolution)
        for issue in extracted.get("component_issues", []):
            result.setdefault("component_issues", []).append({
                **issue, "component_index": len(result["fields"]) + issue["component_index"],
            })
        result["fields"].extend(extracted["fields"])
        result["locations"].extend(extracted["locations"])
        result.setdefault("notes", []).extend(extracted.get("notes", []))
        if extracted["status"] != "ready":
            problems.append(extracted)
    if problems:
        result["status"] = next(status for status in ("unavailable", "unsupported", "needs_clarification")
                                if any(item["status"] == status for item in problems))
        if any(item.get("code") == "EXCEL_CONTENT_INCOMPLETE" for item in problems):
            result["code"] = "EXCEL_CONTENT_INCOMPLETE"
        result["question"] = "\n".join(
            f'“{item["source"]["sheet_name"]}”：{item["question"]}' for item in problems)
    return result


def extract_excel_requirements(source, *, defer_component_resolution=False):
    """Only native-extracted cells and separately marked type hints enter this seam."""
    validate_schema(source, SOURCE_SCHEMA)
    result = {"source": deepcopy(source), "status": source["status"], "fields": [], "locations": []}
    if source["status"] != "ready":
        if not source.get("question"):
            raise ValueError("Excel 未就绪时必须说明具体原因或待澄清问题。")
        result["question"] = source["question"]
        return result
    required = {"file_name", "complete"}
    if "tables" not in source:
        required.update({"sheet_name", "table_kind", "header_row", "columns", "rows"})
    if required - set(source):
        raise ValueError("Excel 材料必须包含文件、工作表、表格结构、完整性及原始单元格。")
    if not source["file_name"].lower().endswith(".xlsx"):
        raise ValueError("本入口仅支持 .xlsx 表单需求材料。")
    if not source["complete"]:
        result.update(status="unavailable", code="EXCEL_CONTENT_INCOMPLETE",
                      question="平台尚未提供所选范围的完整表头或全部字段定义，暂不能生成完整字段提案。"
                               "请由接入端补齐该范围的原生解析内容后重试；已上传文件无需仅因预览不完整而重复上传。")
        return result
    if "tables" in source:
        return _extract_tables(source, result, defer_component_resolution=defer_component_resolution)
    if source["sheet_name"].startswith("子表单-") and not source.get("flatten_subforms"):
        result.update(status="needs_clarification", question="此工作表属于子表单。当前不支持子表单容器，请确认是否仅提取其中的字段，作为平级组件新增。")
        return result
    columns = [column.strip() for column in source["columns"]]
    if any(len(row) != len(columns) for row in source["rows"]):
        raise ValueError("Excel 行列数量不一致，不能猜测单元格位置。")
    if (source.get("start_column", 1) + len(columns) - 1 > 16384
            or source["header_row"] + len(source["rows"]) > 1048576):
        raise ValueError("Excel 来源位置超出有效工作表范围。")
    if any(not column for column in columns) or len(set(columns)) != len(columns):
        result.update(status="needs_clarification", question="表格存在空白或重复表头，请明确各列的字段名称及使用范围。")
        return result
    if source["table_kind"] == "data_table":
        if len(source["rows"]) > 5:
            raise ValueError("数据表仅接收最多5条类型判断样本，不能传入整表业务记录。")
        hints = {}
        for hint in source.get("type_hints", []):
            index, component = hint["column_index"], hint["component_name"]
            if index >= len(columns) or index in hints:
                raise ValueError("Excel 类型建议未唯一对应真实表头列。")
            if component not in FIELD_COMPONENTS or get_component_rules(component).creation_category != "field":
                raise ValueError("数据表类型建议必须使用已登记的字段组件，不能以辅助组件替代。")
            hints[index] = component
        for index, label in enumerate(columns):
            field = {"label": label}
            if index in hints:
                field["component_name"] = hints[index]
            result["fields"].append(field)
            result["locations"].append(f'{source["sheet_name"]}!{_column_name(index + source.get("start_column", 1) - 1)}{source["header_row"]}')
        return result

    if source["table_kind"] == "vertical_field_spec":
        if source.get("type_hints"):
            raise ValueError("纵向字段说明表不能通过样本类型建议覆盖明确的字段要求。")
        first_column = source.get("start_column", 1)
        expected_columns = [_column_name(first_column + index - 1) for index in range(len(columns))]
        if [column.casefold() for column in columns] != [column.casefold() for column in expected_columns]:
            raise ValueError("纵向字段说明表的 columns 必须按顺序列出所选范围的 Excel 列字母。")
        field_column = source.get("field_column_index", 0)
        if field_column >= len(columns):
            raise ValueError("纵向字段说明表的字段名称列超出所选范围。")
        for offset, row in enumerate(source["rows"]):
            if not any(_text(cell) for cell in row):
                continue
            if any(_text(cell) for index, cell in enumerate(row) if index != field_column):
                result.update(
                    status="unsupported",
                    question="纵向字段说明表在字段名称列以外还有内容，当前无法确认这些单元格的业务含义，不能忽略后生成表单。",
                )
                return result
            label = _text(row[field_column])
            if not label:
                result.update(
                    status="unsupported",
                    question=f"纵向字段说明表第 {source['header_row'] + offset} 行在字段名称列为空，不能确定该行内容的含义。",
                )
                return result
            result["fields"].append({"label": label})
            result["locations"].append(
                f'{source["sheet_name"]}!{_column_name(first_column + field_column - 1)}{source["header_row"] + offset}'
            )
        if not result["fields"]:
            result.update(status="needs_clarification",
                          question="所选纵向字段说明范围没有字段名称，请选择包含字段名称的完整范围。")
        return result

    if source.get("type_hints"):
        raise ValueError("字段说明表不能通过样本类型建议覆盖明确的类型要求。")
    mapping = {}
    for index, column in enumerate(columns):
        key = next((key for key, aliases in _HEADERS.items() if column.casefold() in aliases), None)
        if key is None:
            if any(_text(row[index]) for row in source["rows"]):
                result.update(status="unsupported", question=f"字段说明表的“{column}”列尚未登记提取规则，不能忽略该要求生成提案。")
                return result
            continue
        if key in mapping:
            raise ValueError(f"字段说明表存在重复的“{column}”语义列，不能隐式覆盖。")
        mapping[key] = index
    if "label" not in mapping:
        raise ValueError("字段说明表必须包含可识别的字段名称列。")
    questions = []
    for offset, row in enumerate(source["rows"], 1):
        if not any(_text(cell) for cell in row):
            continue
        field = {}
        label = _text(row[mapping["label"]]) or f"第{offset}行字段"
        if any(_text(row[index]).startswith("=") for key, index in mapping.items() if key not in _IGNORED_COLUMNS):
            result.update(status="unsupported", question=f"字段“{label}”包含公式表达式，本期不能将公式转换为字段配置。")
            return result
        for key, index in mapping.items():
            value = _text(row[index])
            if not value or key in _IGNORED_COLUMNS:
                continue
            if key == "component_name":
                if value in _AMBIGUOUS_TYPES:
                    if defer_component_resolution:
                        result.setdefault("component_issues", []).append({
                            "component_index": len(result["fields"]) + 1, "independent": True,
                            "reason": f"来源类型“{value}”不能唯一确定具体组件。",
                        })
                    continue
                component = COMPONENT_ALIASES.get(value)
                if component is None:
                    if defer_component_resolution:
                        result.setdefault("component_issues", []).append({
                            "component_index": len(result["fields"]) + 1, "independent": True,
                            "reason": f"来源类型“{value}”尚未登记，不能换成其他组件。",
                        })
                        continue
                    result.update(status="unsupported", question=f"字段“{label}”的类型“{value}”尚未登记，不能换成其他组件。")
                    return result
                field[key] = component
            elif key == "required":
                boolean = _BOOLEAN.get(value.casefold())
                if boolean is None:
                    questions.append(f"“{label}”的必填要求是“{value}”，请明确是否必填。")
                else:
                    field[key] = boolean
            elif key == "options":
                try:
                    field[key] = _options(value, label)
                except ValueError as error:
                    questions.append(str(error))
            elif key == "description":
                field["properties"] = {"description": value}
            else:
                field[key] = value
        if field.get("component_name") == "CustomButton" and "name" in field:
            field.pop("name")
            result.setdefault("notes", []).append(f'按钮“{label}”的数据库字段名称仅保留在来源材料，不写入画布。')
        result["fields"].append(field)
        result["locations"].append(f'{source["sheet_name"]}!{_column_name(mapping["label"] + source.get("start_column", 1) - 1)}{source["header_row"] + offset}')
    if not result["fields"]:
        result.update(status="needs_clarification", question="字段说明表没有字段定义，请说明要新增的字段或选择包含字段定义的范围。")
    elif questions:
        result.update(status="needs_clarification", question="\n".join(questions))
    return result


def attachment_status_ir(requirements, *, code):
    """Project an attachment's non-ready state without exposing partial fields."""
    unsupported = requirements["status"] in {"unsupported", "unavailable"}
    question = requirements["question"]
    slots = {"summary": question, "request_intent": requirements["source"]["request_intent"], "code": code}
    if not unsupported:
        slots.update(question=question, clarification_kind="other")
    return {"plan_items": [{"capability": "proposal.unsupported" if unsupported else "proposal.needs_clarification",
                            "slots": slots}]}


def excel_proposal_ir(requirements, host):
    """Compile all extracted requirements; samples never become field properties."""
    from .guidance import is_empty_canvas
    from .host import node_index

    source, status = requirements["source"], requirements["status"]
    intent = source["request_intent"]
    if status != "ready":
        code = (requirements.get("code", "EXCEL_SOURCE_UNAVAILABLE") if status == "unavailable" else
                "EXCEL_REQUIREMENT_UNSUPPORTED" if status == "unsupported" else "EXCEL_INFORMATION_REQUIRED")
        return attachment_status_ir(requirements, code=code)
    fields = deepcopy(requirements["fields"])
    nodes = list(node_index(host.get("currentSchema", {})).values())
    names = {node.get("props", {}).get("name") for node in nodes}
    names.update(field["name"] for field in fields if "name" in field)
    refs = {node.get("clientRef") or node.get("id") for node in nodes}
    refs.update(node.get("id") for node in nodes)
    for index, field in enumerate(fields, 1):
        ref_number = index
        while f"excel_{ref_number}" in refs:
            ref_number += 1
        field["client_ref"] = f"excel_{ref_number}"
        refs.add(field["client_ref"])
        if "name" not in field and requires_name(field.get("component_name")):
            number = index
            while f"field_{number}" in names or f"field_{number}" in host.get("fieldNameRules", {}).get("reserved", []):
                number += 1
            field["name"] = f"field_{number}"
            names.add(field["name"])
    sheets = "、".join(table["sheet_name"] for table in source["tables"]) if "tables" in source else source["sheet_name"]
    summary = f'已根据“{source["file_name"]}”的“{sheets}”整理字段提案。'
    if source.get("flatten_subforms"):
        summary += "按已确认范围提取平级组件，不创建子表单容器。"
    if requirements.get("notes"):
        summary += "".join(requirements["notes"])
    begin = {"summary": summary,
             "request_intent": intent, "result_kind": "form_fields",
             "mode": "replace_empty_form" if intent == "form_creation" and is_empty_canvas(host) else "append"}
    if "target" in source:
        begin["target"] = deepcopy(source["target"])
    return {"plan_items": [{"capability": "proposal.begin", "slots": begin},
                           *({"capability": "form.field.define", "slots": field} for field in fields)]}
