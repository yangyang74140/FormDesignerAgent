"""Freeze JSON attachment material for the component workflow."""
from copy import deepcopy
import json
from collections.abc import Mapping

from .excel_requirements import extract_excel_requirements, excel_proposal_ir
from .json_requirements import extract_json_requirements, json_proposal_ir


def freeze_attachment_source(kind, source, host, *, defer_component_resolution=False):
    """Dispatch supported attachment material into its validated whole-batch IR."""
    parsers = {
        "excel": (extract_excel_requirements, excel_proposal_ir),
        "json": (extract_json_requirements, json_proposal_ir),
    }
    if kind not in parsers:
        raise ValueError("未知的附件需求来源类型。")
    extract, compile_ir = parsers[kind]
    requirements = extract(source, defer_component_resolution=defer_component_resolution)
    ir = compile_ir(requirements, host)
    seeds = [deepcopy(entry["slots"]) for entry in ir["plan_items"][1:]] if requirements["status"] == "ready" else []
    return {"kind": kind, "requirements": requirements, "ir": ir, "seeds": seeds}


def freeze_json_source(source, host):
    """Compatibility convenience for JSON-specific callers."""
    return freeze_attachment_source("json", source, host)


def frozen_json_source(value):
    """Find JSON material frozen in the original request envelope, if any."""
    seen = set()
    while isinstance(value, Mapping) and id(value) not in seen:
        seen.add(id(value))
        if "json_source" in value:
            return deepcopy(value["json_source"])
        if "original_request" in value:
            value = value["original_request"]
        elif "user_input" in value:
            value = value["user_input"]
        else:
            break
    return None


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _user_texts(value):
    if isinstance(value, str):
        return [value]
    if not isinstance(value, Mapping):
        return []
    texts = []
    for key in ("user_input", "original_request", "clarification_answer", "answer", "text"):
        if key in value:
            texts.extend(_user_texts(value[key]))
    return texts


def assert_frozen_json_source(original_input, planned_source, *, clarification_answer=None,
                              defer_component_resolution=False):
    """Reject rewrites except an explicitly confirmed flattening of frozen JSON."""
    frozen = frozen_json_source(original_input)
    if frozen is not None and _canonical(frozen) != _canonical(planned_source):
        try:
            answer = clarification_answer
            if answer is None:
                answer = " ".join(_user_texts(original_input))
            validate_json_scope_answer(frozen, planned_source, answer,
                                       defer_component_resolution=defer_component_resolution)
        except ValueError as error:
            raise ValueError("已冻结的JSON材料不能遗漏或改写；范围澄清只能沿用原始文件内容。") from error
    return frozen


def validate_planned_json_source(source, original_input, *, previous_source=None, clarification_answer=None,
                                 defer_component_resolution=False):
    """Validate initial JSON material or the narrow scope-answer transition."""
    if not isinstance(source, Mapping):
        raise ValueError("当前计划缺少 JSON 来源材料，不能生成部分字段提案。")
    if previous_source is not None:
        return validate_json_scope_answer(previous_source, source, clarification_answer,
                                          defer_component_resolution=defer_component_resolution)
    frozen = frozen_json_source(original_input)
    if frozen is not None and _canonical(frozen) != _canonical(source):
        answer = clarification_answer
        if answer is None:
            answer = " ".join(_user_texts(original_input))
        validate_json_scope_answer(frozen, source, answer, defer_component_resolution=defer_component_resolution)
    requirements = extract_json_requirements(source, defer_component_resolution=defer_component_resolution)
    if source.get("flatten_nested"):
        unflattened = deepcopy(source)
        unflattened["flatten_nested"] = False
        nested = extract_json_requirements(unflattened, defer_component_resolution=defer_component_resolution)
        texts = _user_texts(original_input)
        explicitly_confirmed = any(_explicit_flatten_confirmation(text) for text in texts)
        explicitly_confirmed |= _explicit_flatten_confirmation(clarification_answer)
        if (nested["status"] == "needs_clarification"
                and any(term in nested.get("question", "") for term in ("嵌套", "子表单"))
                and not explicitly_confirmed):
            raise ValueError("JSON嵌套字段不能由模型自行平级提取，必须先取得用户明确确认。")
    return requirements


def validate_json_source_transition(original, updated, answer):
    """Validate the sole source edit allowed after a native user clarification."""
    return validate_json_scope_answer(original, updated, answer)


def explicit_flatten_refusal(answer):
    if not isinstance(answer, str):
        return False
    text = answer.strip().casefold().strip("，。.!！?？ ")
    return text in {"不", "否", "no", "no thanks"} or any(phrase in text for phrase in (
        "不同意", "不允许", "不可以", "不需要", "不希望", "拒绝", "保留嵌套", "保留子表单",
        "保留容器", "保留原结构", "不接受", "不要", "别展平", "不展平", "不平级",
        "不做平级", "no flatten", "do not flatten", "don't flatten", "preserve nested", "keep nested"))


def _explicit_flatten_confirmation(answer):
    if not isinstance(answer, str):
        return False
    text = answer.strip().casefold()
    if not text or "是否" in text or "?" in text or "？" in text or explicit_flatten_refusal(text):
        return False
    affirmative = ("同意", "确认", "可以", "允许", "接受", "是的", "好的", "好", "行", "yes", "agree", "confirm", "allow")
    target = ("平级提取", "平级组件", "平级字段", "平铺提取", "展平为平级", "提取为平级", "展平", "平铺",
              "flatten", "flat-level")
    return any(phrase in text for phrase in affirmative) and any(phrase in text for phrase in target)


def validate_json_scope_answer(original, updated, answer, *, defer_component_resolution=False):
    """Allow only a confirmed false-to-true flatten_nested switch over frozen JSON."""
    if not isinstance(original, Mapping) or not isinstance(updated, Mapping):
        raise ValueError("JSON范围回答必须保留原始附件材料。")
    old, new = deepcopy(dict(original)), deepcopy(dict(updated))
    old_flatten = old.pop("flatten_nested", False)
    new_flatten = new.pop("flatten_nested", False)
    old_status, new_status = old.pop("status", None), new.pop("status", None)
    old_question, new_question = old.pop("question", None), new.pop("question", None)
    if _canonical(old) != _canonical(new) or old_status != new_status or old_question != new_question:
        raise ValueError("JSON范围回答只能确认是否将嵌套字段提取为平级组件，不能更换或改写来源材料。")
    if type(old_flatten) is not bool or type(new_flatten) is not bool:
        raise ValueError("JSON平级提取确认必须是布尔值。")
    if old_flatten == new_flatten:
        return extract_json_requirements(updated, defer_component_resolution=defer_component_resolution)
    if old_flatten or not new_flatten or not _explicit_flatten_confirmation(answer):
        raise ValueError("只有用户明确同意时才能启用JSON嵌套字段平级提取。")
    original_requirements = extract_json_requirements(original, defer_component_resolution=defer_component_resolution)
    if (original_requirements["status"] != "needs_clarification"
            or not any(term in original_requirements.get("question", "") for term in ("嵌套", "子表单"))):
        raise ValueError("当前JSON材料没有需要确认的嵌套结构，不能启用平级提取。")
    requirements = extract_json_requirements(updated, defer_component_resolution=defer_component_resolution)
    if requirements["status"] != "ready":
        raise ValueError("确认平级提取后，JSON仍不能完整转换；没有生成部分提案。")
    return requirements
