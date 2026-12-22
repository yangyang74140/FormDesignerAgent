"""Shared field requirement schemas, authorized types and business answers."""

import json
import re

from .components import COMPONENT_ALIASES, COMPONENT_LABELS as STANDARD_COMPONENT_LABELS, FIELD_COMPONENTS, OPTION_COMPONENTS
from .creation import requires_name
from .host import CapabilityUnavailable, component_names, writable_props
from .creation import FIELD_KEYS, field_properties_schema, validate_field_shape
COMPONENT_LABELS = {
    **STANDARD_COMPONENT_LABELS,
    "Input": "单行输入框", "Input.TextArea": "多行输入框", "DatePicker": "日期",
    "TimePicker": "时间", "NumberPicker": "数字", "Radio.Group": "单选框", "SelectSingle": "下拉单选",
    "SelectMulti": "下拉复选", "CheckboxGroup": "复选框", "Switch": "开关",
}
ALIASES = COMPONENT_ALIASES
VAGUE = {"随便", "随便一个框", "普通的", "就普通的", "都行", "不知道", "字段", "一个字段", "生成一个字段", "新增一个字段"}


def requirements_schema(context=None, *, components=None, properties=None):
    return {"type": "object", "additionalProperties": False, "required": ["fields"], "properties": {
        "fields": {"type": "array", "minItems": 1, "items": {
            "type": "object", "additionalProperties": False, "properties": {
                **{k: {"type": "string"} for k in FIELD_KEYS - {"required", "options", "properties", "props"}},
                "props": {"type": "object"},
                "properties": field_properties_schema(context, components=components, properties=properties),
                "required": {"type": "boolean"},
                "options": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["label", "value"], "properties": {"label": {"type": "string"}, "value": {"type": "string"}}}},
            },
        }},
        "unsupported_reason": {"type": "string"},
    }}


def validate_fields(fields):
    if not isinstance(fields, list) or not fields:
        raise ValueError("待澄清字段至少需要一个部分字段对象")
    for index, field in enumerate(fields):
        validate_field_shape(field, index=index)


def available_components(host):
    from .modes import require_flow

    try:
        require_flow(host)
    except CapabilityUnavailable:
        return []
    result = []
    for component in FIELD_COMPONENTS:
        if component not in component_names(host.get("capabilities")):
            continue
        try:
            writable = writable_props(component, host.get("capabilities"), creation=True, context=host)
        except CapabilityUnavailable:
            continue
        minimum = ({"name", "label"} if requires_name(component) else {"label"}) | ({"options"} if component in OPTION_COMPONENTS else set())
        if minimum <= writable:
            result.append(component)
    return result


def _binary_gender(field):
    return (field is not None and field.get("label") == "性别"
            and field.get("component_name") in {"SelectSingle", "Radio.Group"} and not field.get("options"))


def _question(field, slot, components):
    label = field.get("label", "待新增字段")
    if slot == "label":
        return "这个字段的展示名称是什么？请只填写名称，例如“姓名”。", []
    if slot == "component_name":
        return f'“{label}”使用哪种组件类型？请选择具体类型。', [
            {"id": "component:" + c, "label": COMPONENT_LABELS[c]} for c in components]
    if slot == "options":
        if _binary_gender(field):
            return '“性别”有哪些选项？只有男、女时可直接填写“男、女”。保存值自动使用不重复的数字编码；已有数字编码可按“选项名称=数字编码”填写。', []
        return f'“{label}”有哪些选项？请填写真实选项名称，例如“在职、离职”。保存值自动使用不重复的数字编码；已有数字编码可按“选项名称=数字编码”填写。', []
    if slot == "required":
        return f'“{label}”是否必填？', [{"id": "required:yes", "label": "必填"}, {"id": "required:no", "label": "非必填"}]
    return f'“{label}”的占位提示文字是什么？请直接填写，例如“请输入联系人姓名”。', []


def _parse(slot, text, components, *, field=None):
    if text in VAGUE or not text:
        raise ValueError("还不能确定具体值，请填写明确内容或选择候选。")
    if slot == "component_name":
        if text in {"单选", "多选"}:
            raise ValueError("请明确选择单选框／下拉单选，或复选框／下拉复选。")
        if text in {"日期时间", "日期时间选择器", "DateTimePicker"}:
            raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", "当前新增字段契约暂不支持该组件：" + text)
        component = ALIASES.get(text)
        if component is None:
            raise ValueError("请选择本题列出的具体组件；未开放的组件不能用输入框替代。")
        if component not in components:
            raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"宿主未授权新增组件 {component}。")
        return component
    if slot == "required":
        if text in {"是", "必填", "true"}:
            return True
        if text in {"否", "非必填", "false", "不必填"}:
            return False
        raise ValueError("请明确选择必填或非必填，也可以稍后编辑。")
    if slot == "options":
        if text.startswith("["):
            options = json.loads(text)
        elif "=" not in text:
            labels = [part.strip() for part in re.split(r"[、,，\n;；]", text) if part.strip()]
            if not labels or any(label in VAGUE or label in {"不确定", "不知道"} for label in labels) or len(set(labels)) != len(labels):
                raise ValueError("请填写明确且不重复的选项名称。")
            options = [{"label": label, "value": str(index)} for index, label in enumerate(labels, 1)]
        else:
            pairs = [part.strip().split("=", 1) for part in re.split(r"[\n;；]", text) if part.strip()]
            if not pairs or any(len(pair) != 2 for pair in pairs):
                raise ValueError("请填写每个选项名称，或每行填写“选项名称=数字编码”。")
            options = [{"label": label.strip(), "value": value.strip()} for label, value in pairs]
        validate_fields([{"options": options}])
        if not options or len({o["value"] for o in options}) != len(options):
            raise ValueError("选项不能为空且业务值不能重复。")
        return options
    return text
