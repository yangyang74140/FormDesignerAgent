"""Compose common and named component property rules."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from types import ModuleType
from typing import Any, Mapping

from .common import ACCESS, ACCESS_DEFAULTS, ALIASES, COMMON_PROPERTIES, STORAGE, PropertyRule
from .definitions import (
    CascaderSelect, CheckboxGroup, CustomButton, CustomParagraph, CustomSlider, CustomText,
    AreaCascader, AssociateData, AssociateDocument, AssociateForm, AssociateProcess, Calculate,
    CorrespondenceUnit, CustomDatasourceCascader, CustomProgress, ProjectId,
    DatePicker, DepartmentSelect, Divider, ImageUpload, Input, InputTextArea, MessageRemind,
    PowerPoint, RepeatCycle, RichText, SerialNo,
    NumberPicker, PersonSelect, RadioGroup, RangePicker, Rating, SelectMulti, SelectSingle, Switch,
    TimePicker, Upload,
)
from .validation import Rejected, reject, validate_schema
from .definitions._shared import related_field


@dataclass(frozen=True)
class ComponentRules:
    """Intrinsic rules only; host catalog authorization stays in the compiler.

    Snapshots and metadata returned by this module are detached. Simulation
    mutates only the caller's private candidate node, never a host snapshot.
    """

    _properties: Mapping[str, PropertyRule]
    _definition: ModuleType

    @property
    def properties(self) -> dict[str, PropertyRule]:
        return deepcopy(dict(self._properties))

    @property
    def related_field_enabled(self) -> bool:
        return bool(getattr(self._definition, "RELATED_FIELD_COMPONENT", None))

    def raw_property_names(self, *, creation: bool = False) -> frozenset[str] | None:
        names = getattr(self._definition, "RAW_CREATE_PROPERTY_NAMES" if creation else "RAW_PROPERTY_NAMES", None)
        return frozenset(names) if names is not None else None

    @property
    def creation_category(self) -> str:
        return getattr(self._definition, "CREATION_CATEGORY", "field")

    def canonical_property(self, prop: str) -> str:
        normalize = getattr(self._definition, "canonical_property", None)
        specialized = normalize(prop) if normalize else None
        if specialized is not None:
            return specialized
        canonical = ALIASES.get(prop, prop)
        if canonical != prop or prop in self._properties:
            return canonical
        matches = [name for name, rule in self._properties.items() if prop == rule.label or prop in rule.aliases]
        if len(matches) > 1:
            reject("AMBIGUOUS_PROPERTY", "属性名称对应多个语义，请明确所需配置。", True)
        return matches[0] if matches else prop

    def execution_property(self, prop: str) -> str:
        canonical = self.canonical_property(prop)
        return getattr(self._definition, "EXECUTION_PROPERTIES", {}).get(canonical, canonical)

    def _behavior(self, prop: str) -> ModuleType:
        if prop == "relatedField" and self.related_field_enabled:
            return related_field
        return self._definition

    def prepare_property_plan(self, item: dict[str, Any], node: Mapping[str, Any] | None) -> None:
        prepare = getattr(self._definition, "prepare_property_plan", None)
        if prepare:
            prepare(item, node)
        if self.related_field_enabled:
            related_field.prepare_property_plan(item)

    async def complete_property_plan(self, item, host, questions) -> bool:
        complete = getattr(self._definition, "complete_property_plan", None)
        return await complete(item, host, questions) if complete else False

    def prepare_property_fragment(self, entries, item, group, node) -> dict[str, Any]:
        prepare = getattr(self._definition, "prepare_property_fragment", None)
        if prepare:
            return prepare(entries, item, group, node) or {}
        return {}

    def property_fragment_schema(self, prop, node, host) -> dict[str, Any] | None:
        schema = getattr(self._definition, "property_fragment_schema", None)
        return schema(prop, node, host) if schema else None

    def protect_property_repairs(self, ir, baseline, item, group) -> None:
        protect = getattr(self._definition, "protect_property_repairs", None)
        if protect:
            protect(ir, baseline, item, group)

    def uses_canvas_references(self, prop: str) -> bool:
        return self._behavior(prop) is not related_field and prop not in getattr(self._definition, "LOCAL_REFERENCE_PROPERTIES", ())

    def property_name_index(self, *, executable: bool = False) -> dict[str, list[str]]:
        """Return panel labels and aliases; storage knowledge is not an execution target."""
        return {prop: [rule.label, *rule.aliases]
                for prop, rule in self._properties.items() if rule.label
                and (not executable or self.execution_property(prop) == prop)}

    def property_metadata(self, prop: str) -> dict[str, Any]:
        rule = self._properties.get(self.canonical_property(prop))
        if not rule or not rule.label:
            return {}
        metadata = {"label": rule.label, "aliases": [rule.label, *rule.aliases]}
        if rule.options:
            metadata["options"] = [{"value": deepcopy(value), "label": label} for value, label in rule.options]
        return metadata

    def display_metadata(self, prop: str) -> dict[str, Any]:
        canonical = self.canonical_property(prop)
        rule = self._properties.get(canonical)
        if not rule or not rule.label:
            return {}
        metadata = {"version": "1.0", "label": rule.label}
        options = [{"value": deepcopy(value), "label": label}
                   for value, label in (rule.display_options or rule.options) if label.strip()]
        if options:
            metadata["options"] = options
        if rule.value_format:
            metadata["valueFormat"] = deepcopy(dict(rule.value_format))
        return metadata

    def intrinsic_schema(self, prop: str) -> dict[str, Any] | None:
        rule = self._properties.get(prop)
        return deepcopy(rule.schema) if rule else None

    def default_content_schema(self) -> dict[str, Any] | None:
        rule = self._properties.get("defaultValue")
        return deepcopy(rule.default_content_schema) if rule else None

    def normalize_requirement_value(self, prop: str, value: Any) -> Any:
        """Normalize internal requirement content, never broaden executable value schemas."""
        prop = self.canonical_property(prop)
        normalize = getattr(self._definition, "normalize_requirement_value", None)
        if normalize:
            return deepcopy(normalize(prop, value))
        rule = self._properties.get(prop)
        if rule and prop == "defaultValue" and rule.default_content_schema:
            try:
                validate_schema(value, rule.default_content_schema)
            except Rejected as error:
                if error.code != "INVALID_VALUE":
                    raise
            else:
                return {"mode": "custom", "value": deepcopy(value)}
        return deepcopy(value)

    def property_storage(self, prop: str) -> str:
        storage = getattr(self._definition, "property_storage", None)
        specialized = storage(prop) if storage else None
        return specialized if specialized is not None else (f"access.{ACCESS[prop]}" if prop in ACCESS else STORAGE.get(prop, prop))

    def snapshot(self, node: Mapping[str, Any], prop: str) -> dict[str, Any]:
        props = node.get("props", {})
        snapshot = getattr(self._definition, "snapshot", None)
        specialized = snapshot(node, prop) if snapshot else None
        if specialized is not None:
            return specialized
        if prop in ACCESS:
            access = props.get("access", {})
            if not isinstance(access, dict):
                reject("INVALID_SNAPSHOT", "access 快照无效。")
            key = ACCESS[prop]
            return {"exists": key in access, **({"value": deepcopy(access[key])} if key in access else {})}
        key = STORAGE.get(prop, prop)
        return {"exists": key in props, **({"value": deepcopy(props[key])} if key in props else {})}

    def resolve(self, node: Mapping[str, Any], prop: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
        resolve = getattr(self._definition, "resolve", None)
        resolved = resolve(node, prop, context) if resolve else None
        return deepcopy(resolved) if resolved is not None else None

    def default(self, prop: str) -> tuple[bool, Any]:
        rule = self._properties.get(prop)
        return (True, deepcopy(rule.default)) if rule and rule.has_default else (False, None)

    def after(self, node: dict[str, Any], prop: str, op: str, slots: Mapping[str, Any], definition: Mapping[str, Any]) -> dict[str, Any]:
        rule = self._properties.get(prop)
        if op == "set":
            if "value" not in slots:
                reject("VALUE_REQUIRED", "set 必须有 value。", True)
            value = deepcopy(slots["value"])
            prepare = getattr(self._behavior(prop), "prepare_set", None)
            if prepare:
                value = prepare(node, prop, value, definition)
            normalize = getattr(self._behavior(prop), "normalize_set", None)
            return {"exists": True, "value": normalize(node, prop, value) if normalize else value}
        if "value" in slots:
            reject("UNEXPECTED_VALUE", "clear/unset/reset 不携带 value。")
        if op == "unset":
            if self.property_storage(prop).startswith("access.") or prop in ("defaultValue", "textLengthLimit", "formatValidation", "numericRange", "selectionLimit", "relatedParentField", "label"):
                reject("UNSET_UNSUPPORTED", "此语义属性不能用通用删除代替专用清空。")
            if prop not in ("titleAlign", "titlePosition") and not definition.get("allowUnset"):
                reject("UNSET_UNSUPPORTED", "该属性不支持删除局部覆盖。")
            return {"exists": False}
        if op == "reset":
            reset = definition.get("reset")
            if prop in ("titleAlign", "titlePosition") or isinstance(reset, dict) and reset.get("source") == "inherited":
                return {"exists": False}
            if "default" in definition:
                value = deepcopy(definition["default"])
            elif rule and rule.has_default:
                value = deepcopy(rule.default)
            elif rule and rule.has_reset:
                value = deepcopy(rule.reset)
            elif prop in ("defaultValue", "formatValidation"):
                return self.after(node, prop, "clear", {}, definition)
            elif prop in ACCESS:
                value = ACCESS_DEFAULTS[ACCESS[prop]]
            elif rule and rule.schema and rule.schema.get("type") == "boolean":
                value = False
            else:
                reject("MISSING_RESET_DEFAULT", "宿主未声明重置值。")
            return {"exists": True, "value": value}
        if op == "clear":
            if prop == "label":
                reject("TITLE_REQUIRED", "标题不能清空。")
            clear = self._behavior(prop).clear
            if prop in ("defaultValue", "textLengthLimit", "formatValidation"):
                specialized = clear(node, prop)
                if specialized is not None:
                    return specialized
            if "clearValue" in definition:
                return {"exists": True, "value": deepcopy(definition["clearValue"])}
            specialized = clear(node, prop)
            if specialized is not None:
                return specialized
            intrinsic = self.intrinsic_schema(prop)
            if intrinsic and intrinsic.get("type") == "boolean":
                return {"exists": True, "value": False}
            if intrinsic and intrinsic.get("type") == "string" and "enum" not in intrinsic:
                return {"exists": True, "value": ""}
            reject("CLEAR_UNSUPPORTED", "该属性没有已注册的清空语义。")
        reject("UNSUPPORTED_OPERATION", "不支持此操作。")

    def validate(self, node: dict[str, Any], prop: str, value: Any, definition: Mapping[str, Any]) -> None:
        intrinsic = self.intrinsic_schema(prop)
        schema = definition.get("valueSchema", definition.get("schema"))
        if schema is None and "type" in definition:
            schema = {k: v for k, v in definition.items() if k in ("type", "enum", "minimum", "maximum", "minLength", "maxLength", "pattern", "items", "properties", "required", "additionalProperties")}
        if schema:
            validate_schema(value, schema)
        if prop == "label" and isinstance(value, str) and not value.strip():
            reject("INVALID_VALUE", "字段标题不能仅含空白。")
        specialized = self._behavior(prop).validate(node, prop, value)
        if not specialized:
            if intrinsic:
                validate_schema(value, intrinsic)
            elif not schema or not definition.get("handlerId"):
                reject("MISSING_COMPOUND_HANDLER", "未知或复合属性必须有结构化 schema 和专用宿主处理器。")
        if isinstance(value, (dict, list)) and not specialized and (not schema or not definition.get("handlerId")):
            reject("MISSING_COMPOUND_HANDLER", "复合属性必须声明结构化 schema 和处理器。")
        self.validate_handler(prop, definition)

    def validate_handler(self, prop: str, definition: Mapping[str, Any]) -> None:
        validate = getattr(self._behavior(prop), "validate_handler", None)
        if validate:
            validate(prop, definition)
        rule = self._properties.get(prop)
        if rule and rule.handler_required:
            schema = definition.get("valueSchema", definition.get("schema"))
            if schema is None and "type" in definition:
                schema = definition
            if not definition.get("handlerId") or not schema:
                reject("MISSING_COMPOUND_HANDLER", f"{rule.label or '此属性'}依赖专用宿主校验与处理器。")

    def validate_compound(self, node: dict[str, Any], prop: str, value: Any, definition: Mapping[str, Any], original: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> None:
        validate = getattr(self._behavior(prop), "validate_compound", None)
        if validate:
            validate(node, prop, value, original, candidate)

    def simulate(self, node: dict[str, Any], prop: str, after: Mapping[str, Any]) -> list[str]:
        props = node.setdefault("props", {})
        value = after.get("value")
        specialized = self._behavior(prop).simulate(node, prop, after)
        if specialized is not None:
            return specialized
        if prop in ACCESS:
            access = props.setdefault("access", {})
            for key, default in ACCESS_DEFAULTS.items():
                access.setdefault(key, default)
            access[ACCESS[prop]] = value
            if prop == "display" and not value:
                access.update(editable=False, required=False, forbidManualInput=False)
            elif prop == "edit":
                if value:
                    access.update(visible=True)
                else:
                    access.update(required=False, forbidManualInput=False)
            elif prop in ("required", "disableManualEdit") and value:
                access.update(visible=True, editable=True)
            props["required"] = access["required"]
            return ["通过 access helper 同步权限及兼容 required；开启编辑会开启显示；开启必填/禁止手工编辑会开启显示和编辑；关闭显示/编辑会关闭依赖权限"]
        key = STORAGE.get(prop, prop)
        previous = props.get(key)
        if after["exists"]:
            props[key] = deepcopy(value)
        else:
            props.pop(key, None)
        effects = getattr(self._definition, "effects", None)
        specialized = effects(node, prop, value, previous) if effects else None
        if specialized is not None:
            return specialized
        if prop in ("titleAlign", "titlePosition") and not after["exists"]:
            return ["删除局部覆盖，有效值由表单布局继承决定"]
        return []

    def validate_candidate(self, node: Mapping[str, Any], prop: str) -> None:
        validate = getattr(self._behavior(prop), "validate_candidate", None)
        if validate:
            validate(node, prop)
        props = node.get("props", {})
        if props.get("minEnable") and props.get("maxEnable") and (type(props.get("min")) not in (int, float) or type(props.get("max")) not in (int, float) or props["min"] > props["max"]):
            reject("INVALID_RANGE", "最小值与最大值配置矛盾。")

    def simulate_transaction(self, node, prop, after, definition, original, candidate, context, candidate_schema):
        simulate = getattr(self._behavior(prop), "simulate_transaction", None)
        if simulate:
            simulate(node, prop, after, definition, original, candidate, context, candidate_schema)

    def validate_transaction(self, node, prop, changes, original, context, candidate_schema):
        validate = getattr(self._behavior(prop), "validate_transaction", None)
        if validate:
            validate(node, prop, changes, original, context, candidate_schema)

    def dependencies(self, prop: str) -> tuple[str, ...]:
        dependencies = getattr(self._definition, "dependencies", None)
        return dependencies(prop) if dependencies else ()

    def normalize_copy(self, prop: str, value: Any) -> Any:
        normalize = getattr(self._behavior(prop), "normalize_copy", None)
        return normalize(prop, value) if normalize else value

    def matches(self, prop: str, actual: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
        matches = getattr(self._definition, "matches", None)
        return matches(prop, actual, after) if matches else actual == after


def _compose(definition: ModuleType) -> ComponentRules:
    names = getattr(definition, "COMMON_PROPERTY_NAMES", COMMON_PROPERTIES)
    common = {name: COMMON_PROPERTIES[name] for name in names}
    properties = {**common, **definition.PROPERTIES}
    component = getattr(definition, "RELATED_FIELD_COMPONENT", None)
    if component:
        properties["relatedField"] = related_field.property_rule(component)
    return ComponentRules(deepcopy(properties), definition)


_RULES = {
    "Input": _compose(Input),
    "Input.TextArea": _compose(InputTextArea),
    "NumberPicker": _compose(NumberPicker),
    "DatePicker": _compose(DatePicker),
    "RangePicker": _compose(RangePicker),
    "CascaderSelect": _compose(CascaderSelect),
    "Upload": _compose(Upload),
    "Switch": _compose(Switch),
    "Rating": _compose(Rating),
    "CustomText": _compose(CustomText),
    "CustomButton": _compose(CustomButton),
    "Divider": _compose(Divider),
    "ImageUpload": _compose(ImageUpload),
    "CustomParagraph": _compose(CustomParagraph),
    "CustomSlider": _compose(CustomSlider),
    "TimePicker": _compose(TimePicker),
    "Radio.Group": _compose(RadioGroup),
    "CheckboxGroup": _compose(CheckboxGroup),
    "SelectSingle": _compose(SelectSingle),
    "SelectMulti": _compose(SelectMulti),
    "PersonSelect": _compose(PersonSelect),
    "DepartmentSelect": _compose(DepartmentSelect),
    "CorrespondenceUnit": _compose(CorrespondenceUnit),
    "AreaCascader": _compose(AreaCascader),
    "CustomProgress": _compose(CustomProgress),
    "PowerPoint": _compose(PowerPoint),
    "CustomDatasourceCascader": _compose(CustomDatasourceCascader),
    "RepeatCycle": _compose(RepeatCycle),
    "MessageRemind": _compose(MessageRemind),
    "RichText": _compose(RichText),
    "SerialNo": _compose(SerialNo),
    "Calculate": _compose(Calculate),
    "AssociateProcess": _compose(AssociateProcess),
    "AssociateForm": _compose(AssociateForm),
    "AssociateDocument": _compose(AssociateDocument),
    "AssociateData": _compose(AssociateData),
    "ProjectId": _compose(ProjectId),
}
PROPERTY_COMPONENTS = frozenset(_RULES)


def get_component_rules(component: str) -> ComponentRules:
    """Return intrinsic rules with detached metadata; unsupported names raise KeyError."""
    return _RULES[component]


def property_names(component: str) -> frozenset[str]:
    return frozenset(_RULES[component]._properties)
