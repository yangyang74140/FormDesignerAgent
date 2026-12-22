"""Business-facing questions and deterministic answers for frozen field drafts."""

import json

from .components import COMPONENT_LABELS
from .creation import property_label
from .field_clarification import _parse

MAX_ANSWER_ATTEMPTS = 3
CLARIFICATION_ROUNDS = 128


def describe_options(options):
    if not isinstance(options, list):
        return "选项格式尚未确认"
    descriptions = []
    for option in options:
        if not isinstance(option, dict):
            descriptions.append("有一项需要补充名称和保存值")
            continue
        label, value = option.get("label"), option.get("value")
        label = label if isinstance(label, str) and label.strip() else "名称待补充"
        value = value if isinstance(value, str) and value.strip() else "待补充"
        descriptions.append(f"{label}（保存值：{value}）")
    return "、".join(descriptions) or "尚未填写"


def describe_option_issue(options, limit):
    if not isinstance(options, list) or not options:
        return "请至少提供一个选项。"
    if len(options) > limit:
        return f"当前选项数量超过限制，最多允许{limit}项。"
    values = set()
    for option in options:
        if (not isinstance(option, dict) or any(not isinstance(option.get(key), str) or not option[key].strip()
                                               for key in ("label", "value"))):
            return "每个选项都需要明确的名称和文字形式的实际保存值。"
        value = option["value"].strip()
        if value in values:
            return "选项的保存值重复，请使用业务中真实约定的不同保存值。"
        values.add(value)
    return "请补齐或纠正当前选项。"


def group_question(group, number, multiple, *, field_label=None, component=None):
    if group.get("property"):
        subject = f"“{field_label}”" if field_label else f"第{number}个字段" if multiple else "字段"
        return f'{subject}的{property_label(component, group["property"])}？'
    if group["slot"] == "control" and field_label:
        return f"{field_label}用什么类型？"
    subject = f"第{number}个字段" if multiple else "字段"
    return {
        "semantics": f"{subject}选什么？" if multiple else "新增什么字段？",
        "control": f"{subject}类型？",
        "validation": f"{subject}必填吗？",
        "data_source": f"{subject}有哪些选项？",
        "properties": f"{subject}的填写提示？",
    }[group["slot"]]


def _value(answer, key):
    return answer.get(key) if isinstance(answer, dict) else getattr(answer, key, None)


def _parse_answer(slot, text, components, *, field=None):
    if not isinstance(text, str):
        raise ValueError("请填写本题的具体内容。")
    text = text.strip()
    if slot == "placeholder" and text in {"不显示占位提示", "清除占位提示", "不需要占位提示", "清除占位符"}:
        return None
    if slot in {"label", "placeholder"} and text.startswith(("{", "[")):
        raise ValueError("请直接填写字段标题或填写提示。")
    if slot == "label" and (any(char in text for char in "\n，,；;：:={}[]")
                            or text.startswith(("改为", "修改", "新增", "添加"))
                            or any(word in text for word in ("并设置", "并校验", "并设为", "并且"))):
        raise ValueError("请只填写字段名称，例如“家属联系人”；其他设置会单独确认。")
    return _parse(slot, text, components, field=field)


def inline_field_options(question_id, components):
    # The chat renderer treats leaf IDs as opaque and only accepts identifier-safe tokens.
    return [{"id": f"{question_id}:custom:component:{component.replace('_', '__').replace('.', '_d')}",
             "label": COMPONENT_LABELS[component], "selectable": True}
            for component in components]


def parse_inline_field_answer(text, question_id, components):
    if not text.lstrip().startswith("{"):
        return None
    try:
        value = json.loads(text)
    except ValueError as error:
        raise ValueError("自定义字段回答不完整，请填写字段标题并选择字段类型。") from error
    if (not isinstance(value, dict) or set(value) != {"schema", "title", "typeOptionId"}
            or value["schema"] != "form_field.custom.v1" or not isinstance(value["title"], str)):
        raise ValueError("自定义字段回答不完整，请填写字段标题并选择字段类型。")
    types = {option["id"]: component for option, component in zip(
        inline_field_options(question_id, components), components)}
    selected = value["typeOptionId"]
    if not isinstance(selected, str) or selected not in types:
        raise ValueError("请选择本题当前提供的字段类型。")
    return {"label": value["title"], "component_name": types[selected]}
