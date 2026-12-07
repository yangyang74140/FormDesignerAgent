"""Business-facing questions and deterministic answers for frozen field drafts."""

from copy import deepcopy
import json

from .components import COMPONENT_LABELS, OPTION_COMPONENTS
from .creation import property_label, requires_name
from .field_clarification import _parse, _question, available_components
from .field_names import generate_field_name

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


def describe_field(field):
    parts = [f'“{field["label"]}”（{COMPONENT_LABELS[field["component_name"]]}）']
    if "required" in field:
        parts.append("必填" if field["required"] else "非必填")
    if "placeholder" in field:
        parts.append(f'占位符：{field["placeholder"]}')
    if "options" in field:
        parts.append("选项：" + describe_options(field["options"]))
    from .field_property_questions import describe_property
    for prop, value in field.get("properties", {}).items():
        parts.append(f'{property_label(field["component_name"], prop)}：{describe_property(field["component_name"], prop, value)}')
    return "；".join(parts)


def group_title(groups):
    return "选择字段类型" if all(group["slot"] == "control" for group in groups) else "选择字段"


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


def review_question(fields):
    lines = ["请确认本次要新增的字段："]
    lines.extend(f"{index}. {describe_field(field)}" for index, field in enumerate(fields, 1))
    lines.append("是否按以上内容生成提案？生成后还需要你确认应用到表单。")
    return "\n".join(lines)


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


async def _ask_values(facade, prefix, entries, components):
    pending, values, errors = dict(entries), {}, {}
    for attempt in range(1, MAX_ANSWER_ATTEMPTS + 1):
        questions, mappings = [], {}
        for index, (field, slot) in pending.items():
            question_id = f"{prefix}:g{index}"
            question, choices = _question(field, slot, components)
            mapping = {}
            options = []
            for choice in choices:
                option_id = question_id + ":" + choice["id"]
                label = COMPONENT_LABELS[choice["id"].removeprefix("component:")] if slot == "component_name" else choice["label"]
                options.append({"id": option_id, "label": label})
                mapping[option_id] = choice["id"].removeprefix("component:") if slot == "component_name" else {
                    "required:yes": "必填", "required:no": "非必填"}[choice["id"]]
            if slot == "placeholder":
                option_id = question_id + ":clear"
                options.append({"id": option_id, "label": "不显示占位提示"})
                mapping[option_id] = "不显示占位提示"
            questions.append({"id": question_id, "question": (errors.get(index, "") + "\n" if index in errors else "") + question,
                              "options": options, "allow_free_text": True})
            mappings[question_id] = (index, slot, mapping)
        answer = await facade.request_group(key=f"{prefix}:r{attempt}", questions=questions,
                                            max_rounds=CLARIFICATION_ROUNDS)
        if _value(answer, "kind") == "cancelled":
            return None
        answers = _value(answer, "answers")
        if _value(answer, "kind") != "group" or not isinstance(answers, dict) or set(answers) != set(mappings):
            raise ValueError("请回答当前待补充的全部问题。")
        for question_id, item in answers.items():
            index, slot, mapping = mappings[question_id]
            kind, selected = _value(item, "kind"), _value(item, "selected_option_id")
            if kind == "selected" and selected in mapping:
                text = mapping[selected]
            elif kind == "text":
                text = _value(item, "text")
            else:
                raise ValueError("回答不属于当前问题，请使用本题选项或填写文字。")
            try:
                values[index] = _parse_answer(slot, text, components, field=pending[index][0])
            except ValueError as error:
                errors[index] = str(error)
            else:
                pending.pop(index)
                errors.pop(index, None)
        if not pending:
            return values
    raise ValueError("仍未收到明确回答，请重新发起需求；尚未生成或应用变更。")


async def collect_custom_values(facade, prefix, groups, fields, custom, host, *, form_values=None):
    """Ask only for supported business values; never interpret arbitrary rule text."""
    components = available_components(host)
    form_values = deepcopy(form_values) if form_values is not None else {}
    values, entries = {}, {}
    slot_keys = {"semantics": "label", "control": "component_name", "validation": "required",
                 "data_source": "options", "properties": "placeholder"}
    for index, text in custom.items():
        group = groups[index]
        field, slot = fields[group["field"]], slot_keys[group["slot"]]
        if group.get("property"):
            from .field_property_questions import collect_property
            result = await collect_property(facade, prefix + f":g{index}", field, group["property"], host, text)
            if result is None:
                return None
            values[index] = result["value"]
            continue
        if index in form_values:
            try:
                values[index] = _parse_answer("label", form_values[index]["label"], components)
            except ValueError:
                entries[index] = (field, "label")
            continue
        if text is not None:
            try:
                values[index] = _parse_answer(slot, text, components, field=field)
                continue
            except ValueError:
                pass
        entries[index] = (field, slot)
    if entries:
        answers = await _ask_values(facade, prefix + ":value", entries, components)
        if answers is None:
            return None
        values.update(answers)
    patches = {index: ({"unset": [slot_keys[groups[index]["slot"]]]} if value is None else
                       {slot_keys[groups[index]["slot"]]: value}) for index, value in values.items()}
    for index, value in values.items():
        if groups[index].get("property"):
            patches[index] = {"properties": {groups[index]["property"]: value}}
    complete = {index for index, field in form_values.items()
                if field["component_name"] != fields[groups[index]["field"]]["component_name"]}
    complete.update(index for index in custom if groups[index]["slot"] == "semantics" and (
        not groups[index]["options"] or any(set(option["patch"]) - {"label", "name"} for option in groups[index]["options"])))
    for index in sorted(complete & form_values.keys()):
        patches[index]["component_name"] = form_values[index]["component_name"]
    if complete - form_values.keys():
        entries = {index: (dict(fields[groups[index]["field"]], label=values[index]), "component_name")
                   for index in sorted(complete - form_values.keys())}
        answers = await _ask_values(facade, prefix + ":component", entries, components)
        if answers is None:
            return None
        for index, component in answers.items():
            patches[index].update(name=fields[groups[index]["field"]]["name"], component_name=component)
    candidate_fields = deepcopy(fields)
    for index, patch in patches.items():
        field = candidate_fields[groups[index]["field"]]
        for key in patch.get("unset", []):
            field.pop(key, None)
        for key, value in patch.items():
            if key == "properties":
                field.setdefault(key, {}).update(deepcopy(value))
            elif key != "unset":
                field[key] = value
    option_groups = {group["field"] for group in groups if group["slot"] == "data_source"}
    option_entries = {}
    for index, patch in patches.items():
        group = groups[index]
        if "component_name" not in patch:
            continue
        field = candidate_fields[group["field"]]
        if field["component_name"] in OPTION_COMPONENTS:
            if index in complete and not field.get("options") and group["field"] not in option_groups:
                option_entries[index] = (field, "options")
            elif not field.get("options"):
                raise ValueError("新组件还需要选项，请通过字段名称自定义入口一并确认组件和选项。")
        elif "options" in field:
            question_id = f"{prefix}:g{index}:remove-options"
            answer = await facade.request(
                key=question_id,
                question=f'“{field["label"]}”改用{COMPONENT_LABELS[field["component_name"]]}后不能保留原选项，是否移除这些选项？',
                options=[{"id": question_id + ":remove", "label": "移除原选项，使用新组件"},
                         {"id": question_id + ":keep", "label": "保留原选项和原组件"}],
                allow_free_text=False, max_rounds=CLARIFICATION_ROUNDS)
            if _value(answer, "kind") == "cancelled":
                return None
            selected = _value(answer, "selected_option_id")
            if _value(answer, "kind") != "selected" or selected not in {question_id + ":remove", question_id + ":keep"}:
                raise ValueError("请确认是否保留原组件和选项。")
            if selected == question_id + ":remove":
                patch.setdefault("unset", []).append("options")
            else:
                patch["component_name"] = fields[group["field"]]["component_name"]
    if option_entries:
        answers = await _ask_values(facade, prefix + ":options", option_entries, components)
        if answers is None:
            return None
        for index, options in answers.items():
            patches[index]["options"] = options
    if form_values:
        from .proposal import _existing_field_names

        used_names = _existing_field_names(host) | {field["name"] for field in fields if field.get("name")}
        for index in sorted(form_values):
            field = fields[groups[index]["field"]]
            patch = patches[index]
            component = patch.get("component_name", field["component_name"])
            if requires_name(component):
                patch["name"] = generate_field_name(
                    patch["label"], component, host, used_names, answer_key=f"{prefix}:g{index}")
            elif "name" in field:
                patch.setdefault("unset", []).append("name")
    return patches
