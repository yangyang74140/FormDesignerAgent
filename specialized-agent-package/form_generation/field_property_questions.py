"""Natural-language answers for a frozen, explicitly authorized creation property."""

from copy import deepcopy
import math

from .components import get_component_rules
from .components.validation import Rejected, validate_schema
from .creation import FieldConfigurationError, creation_definitions, property_label, validate_creation_definition

_MEMBERS = {
    "min": "最小值", "max": "最大值", "value": "具体内容", "message": "提示内容",
    "mode": "默认值方式", "enabled": "是否启用", "source": "取值方式",
    "fixedValue": "固定时间", "dynamicMode": "时间计算方式", "dynamicAnchor": "基准时间",
    "dynamicUnit": "时间单位", "offsetValue": "偏移数量", "count": "数量",
    "maxLength": "最大长度", "minLength": "最小长度", "pattern": "校验格式",
    "minCount": "最少数量", "maxCount": "最多数量", "maxSize": "最大大小",
    "days": "可选星期",
    "hiddenActions": "隐藏操作", "visibleFields": "显示信息", "showAttachmentTip": "显示附件提示",
    "width": "宽度", "widthUnit": "宽度单位", "height": "高度", "heightUnit": "高度单位",
    "title": "标题", "level": "展开层级", "dataSource": "数据项", "label": "名称",
    "disabled": "禁用此选项", "children": "下级选项", "url": "地址", "name": "名称",
    "executeEvent": "触发时机", "id": "标识", "type": "类型", "actionType": "操作类型",
    "entity": "目标", "isOpen": "是否开启", "linkType": "链接类型", "openMode": "打开方式",
    "external": "外部页面", "params": "参数", "valueType": "取值类型",
    "customizeField": "自定义字段", "customizeData": "自定义内容",
    "interval": "间隔", "endType": "结束方式", "until": "截止日期", "weekdays": "星期",
    "monthDay": "日期", "month": "月份", "roles": "提醒对象", "beforeStart": "开始前提醒",
    "minutes": "提前分钟数", "beforeEnd": "结束前提醒",
}
_VALUES = {
    "undefined": "无", "custom": "自定义", "systemDate": "当前日期", "systemTime": "当前时间",
    "fixed": "固定时间", "dynamic": "动态时间", "current": "当前", "before": "之前", "after": "之后",
    "today": "今天", "currentWeek": "本周", "currentMonth": "本月", "nextMonth": "下月",
    "currentQuarter": "本季度", "currentYear": "今年", "day": "天", "week": "周",
    "month": "月", "quarter": "季度", "year": "年",
    "daily": "每天", "weekly": "每周", "monthly": "每月", "yearly": "每年",
    "weekdays": "工作日", "none": "无", "until": "指定日期", "count": "指定次数",
    "creator": "创建人", "convener": "召集人", "participant": "参与人",
    "download": "下载", "preview": "预览", "rename": "重命名", "delete": "删除",
    "batchDownload": "批量下载", "fileSize": "文件大小", "uploadTime": "上传时间", "uploader": "上传人",
    "local": "本地", "system": "系统", "customize": "自定义", "external": "外部页面",
    "modal": "弹窗", "drawer": "抽屉", "new": "新窗口", "openPage": "打开页面",
    "button": "按钮", "click": "点击", "idcard": "身份证", "phone": "手机号码",
    "tel": "电话号码", "email": "电子邮箱", "postcode": "邮政编码",
    "letter": "字母", "letter_num": "字母和数字", "chinese": "中文", "number": "数字",
}


def _display(value):
    if type(value) is bool:
        return "是" if value else "否"
    if value is None:
        return "不启用"
    return _VALUES.get(value, str(value)) if isinstance(value, str) else str(value)


def describe_property(component, prop, value, *, member=None):
    metadata = get_component_rules(component).property_metadata(prop) if member is None else {}
    for option in metadata.get("options", []):
        if type(option["value"]) is type(value) and option["value"] == value:
            return option["label"]
    if prop == "defaultValue" and isinstance(value, dict):
        if value.get("mode") == "undefined":
            return "无"
        if value.get("mode") == "custom" and "value" in value:
            return describe_property(component, prop, value["value"], member="value")
        if "mode" in value:
            return _display(value["mode"])
    if isinstance(value, dict):
        return "；".join(f'{_MEMBERS.get(key, "配置项")}：{describe_property(component, prop, child, member=key)}'
                        for key, child in value.items()) or "不限制"
    if isinstance(value, list):
        return "、".join(describe_property(component, prop, child, member=member) for child in value) or "无"
    if member == "days" and isinstance(value, str) and value in "0123456" and len(value) == 1:
        return ("星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六")[int(value)]
    if isinstance(value, str) and member not in {
        "mode", "source", "dynamicMode", "dynamicAnchor", "dynamicUnit", "endType", "roles",
        "hiddenActions", "visibleFields", "executeEvent", "actionType", "linkType", "openMode", "valueType",
    }:
        return value
    return _display(value)


def _parse(text, schema, options):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("请填写明确内容。")
    text = text.strip()
    for value, label in options:
        if text in (label, str(value)):
            validate_schema(value, schema)
            return deepcopy(value)
    kind = schema.get("type")
    if kind == "boolean":
        if text in ("是", "开启", "启用", "true"):
            value = True
        elif text in ("否", "关闭", "不启用", "false"):
            value = False
        else:
            raise ValueError("请选择是或否。")
    elif kind in ("number", "integer"):
        try:
            value = float(text)
        except ValueError as error:
            raise ValueError("请填写数字。") from error
        if not math.isfinite(value):
            raise ValueError("请填写有限数字。")
        if value.is_integer():
            value = int(value)
    elif kind == "string" and not text.startswith(("{", "[")):
        value = text
    else:
        raise ValueError("请使用本题选项确认此配置。")
    validate_schema(value, schema)
    return value


async def _ask(facade, prefix, question, schema, options, text=None):
    from .field_questions import CLARIFICATION_ROUNDS, MAX_ANSWER_ATTEMPTS, _value
    error = ""
    for attempt in range(MAX_ANSWER_ATTEMPTS):
        if text is not None:
            try:
                return True, _parse(text, schema, options)
            except (ValueError, Rejected) as failure:
                error = str(failure) if isinstance(failure, ValueError) else failure.message
        ids = {f"{prefix}:o{index}": value for index, (value, _) in enumerate(options)}
        answer = await facade.request(key=f"{prefix}:r{attempt + 1}",
            question=(error + "\n" if error else "") + question,
            options=[{"id": key, "label": label} for key, (_, label) in zip(ids, options)],
            allow_free_text=True, max_rounds=CLARIFICATION_ROUNDS)
        if _value(answer, "kind") == "cancelled":
            return False, None
        if _value(answer, "kind") == "selected" and _value(answer, "selected_option_id") in ids:
            value = ids[_value(answer, "selected_option_id")]
            validate_schema(value, schema)
            return True, deepcopy(value)
        if _value(answer, "kind") != "text":
            raise ValueError("请选择当前问题中的配置或填写具体内容。")
        text = _value(answer, "text")
    try:
        return True, _parse(text, schema, options)
    except (ValueError, Rejected) as failure:
        raise ValueError("仍需明确此项配置，尚未生成变更。") from failure


async def _collect(facade, prefix, question, schema, options=(), text=None, *, depth=0):
    if depth > 5:
        raise ValueError("此配置结构超出当前业务问答范围，请使用已提供的业务候选。")
    choices = schema.get("enum", [schema["const"]] if "const" in schema else None)
    if choices is not None:
        labels = options or [(choice, _display(choice)) for choice in choices]
        return await _ask(facade, prefix, question, schema, labels, text)
    branches = schema.get("oneOf", schema.get("anyOf"))
    if branches:
        variants = []
        for index, branch in enumerate(branches):
            tags = []
            for key in ("mode", "source", "dynamicMode", "type"):
                discriminator = branch.get("properties", {}).get(key, {})
                tag = discriminator.get("const", discriminator["enum"][0] if len(discriminator.get("enum", [])) == 1 else None)
                if tag is not None:
                    tags.append(_display(tag))
            label = branch.get("title") or ("／".join(tags) if tags else {
                "null": "不启用", "string": "文字", "number": "数字", "integer": "整数",
                "boolean": "是或否", "array": "多项内容", "object": "详细配置",
            }.get(branch.get("type"), f"方式{index + 1}"))
            variants.append((index, label))
        answered, index = await _ask(facade, prefix + ":mode", question + "请选择方式。",
                                     {"type": "integer", "enum": list(range(len(branches)))}, variants)
        if not answered:
            return False, None
        return await _collect(facade, prefix + f":b{index}", question, branches[index], depth=depth + 1)
    kind = schema.get("type")
    if isinstance(kind, list):
        return await _collect(facade, prefix, question,
            {"oneOf": [{**schema, "type": item} for item in kind]}, options, text, depth=depth + 1)
    if kind == "object":
        value = {}
        if schema.get("additionalProperties") is not False:
            raise ValueError("此配置缺少明确的业务子项约束。")
        for index, (key, child) in enumerate(schema.get("properties", {}).items()):
            label = child.get("title") or _MEMBERS.get(key)
            if not label:
                raise ValueError("此配置尚未接入业务子项问答，请选择已提供的完整配置。")
            if key not in schema.get("required", []):
                answered, include = await _ask(facade, prefix + f":include{index}",
                    f"{question}需要设置{label}吗？", {"type": "boolean"}, [(True, "设置"), (False, "不设置")])
                if not answered:
                    return False, None
                if not include:
                    continue
            singleton = child.get("enum", [child["const"]] if "const" in child else [])
            if len(singleton) == 1:
                answered, result = True, deepcopy(singleton[0])
            else:
                answered, result = await _collect(facade, prefix + f":item{index}",
                    f"{question}{label}是什么？", child, depth=depth + 1)
            if not answered:
                return False, None
            value[key] = result
        validate_schema(value, schema)
        return True, value
    if kind == "null":
        return await _ask(facade, prefix, question, schema, [(None, "不启用")])
    if kind == "array":
        answered, count = await _ask(facade, prefix + ":count", question + "需要几项？",
            {"type": "integer", "minimum": schema.get("minItems", 0), "maximum": schema.get("maxItems", 1000)}, [])
        if not answered:
            return False, None
        result = []
        for index in range(count):
            answered, value = await _collect(facade, prefix + f":item{index}",
                question + f"第{index + 1}项：", schema["items"], depth=depth + 1)
            if not answered:
                return False, None
            result.append(value)
        validate_schema(result, schema)
        return True, result
    if kind == "boolean" and not options:
        options = [(True, "是"), (False, "否")]
    return await _ask(facade, prefix, question, schema, options, text)


async def collect_property(facade, prefix, field, prop, host, text):
    component = field["component_name"]
    definition = creation_definitions(component, host).get(prop)
    rules = get_component_rules(component)
    if not isinstance(definition, dict) or prop not in rules.properties or "set" not in definition.get("operations", []):
        raise FieldConfigurationError("UNSUPPORTED_CREATION_PROPERTY", field, prop, "本轮宿主未授权新增时设置此配置。")
    schema = validate_creation_definition(component, prop, definition, host)
    options = []
    for option in rules.property_metadata(prop).get("options", []):
        try:
            validate_schema(option["value"], schema)
        except Rejected:
            continue
        options.append((option["value"], option["label"]))
    question = f'“{field["label"]}”的{property_label(component, prop)}：'
    answered, value = await _collect(facade, prefix, question, schema, options, text)
    return {"value": value} if answered else None
