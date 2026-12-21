"""Component-aware configuration for explicitly negotiated semantic creation."""

from copy import deepcopy
from typing import Mapping

from .components import PROPERTY_COMPONENTS, get_component_rules
from .components.validation import Rejected, validate_schema
from .host import CapabilityUnavailable, require_component, validate_writable_props, writable_props
from .modes import require_flow, validate_scope

CREATION_CONTRACT = "component_creation_properties.v1"
CREATION_VERSIONS = {"append": "form_change_actions.v2", "replace_empty_form": "1.1"}
BASIC_PROPERTIES = {"label", "name", "required", "placeholder", "options"}
FIELD_KEYS = {"client_ref", "component_name", *BASIC_PROPERTIES, "properties", "props"}
FIELD_LABELS = {
    "client_ref": "字段引用", "component_name": "字段类型", "label": "字段标题",
    "name": "数据库字段名称", "required": "必填", "placeholder": "占位提示",
    "options": "选项", "properties": "属性配置",
}
_DEFERRED = {"relatedField", "monitorField", "formula", "dataSource"}
_RANGE_LEAVES = {"minEnable", "min", "minMessage", "maxEnable", "max", "maxMessage"}
_HANDLERS = {
    "access.v1": {"edit", "display", "disableManualEdit"},
    "text-length.v1": {"textLengthLimit"}, "modeled-default.v1": {"defaultValue"},
    "format-validation.v1": {"formatValidation"}, "numeric-range.v1": {"numericRange"},
    "temporal-format.v1": {"format"}, "temporal-bound.v1": {"minTimeCondition", "maxTimeCondition"},
    "range-format.v1": {"dateFormat"}, "select-default.v1": {"defaultValue"},
    "choice-color.v1": {"enableColor"}, "selection-limit.v1": {"selectionLimit"},
    "area-cascader-default.v1": {"defaultValue"}, "rich-text-static.v1": {"defaultValue"},
    "upload-extensions.v1": {"customAllowedTypes"}, "upload-display.v1": {"displaySettings"},
    "association-modal.v1": {"modalProps"}, "organization-tree-level.v1": {"treeExpandLevelMode"},
    "serial-digits.v1": {"numberOfDigits"}, "custom-slider-images.v1": {"images"},
    "paragraph-theme.v1": {"paragraphType"}, "plain-text-content.v1": {"content"},
    "power-point-images.v1": {"images"}, "button-static-events.v1": {"onClick"},
    "repeat-cycle-static.v1": {"defaultValue"}, "message-remind-static.v1": {"defaultValue"},
    **{f"structured-{prop}.v1": {prop} for prop in (
        "defaultValue", "minTimeCondition", "maxTimeCondition", "disabledDays", "customOption")},
    **{f"serial-reference-{prop}.v1": {prop} for prop in ("dateOptionComponent", "dateRuleType", "repeatCycle")},
}


def creation_availability(component, context):
    """Describe the same core creation grant used by the field capability menu."""
    diagnostic = getattr(context.get("capabilities"), "diagnostic", None)
    if diagnostic:
        return {"supported": False, "code": diagnostic[0], "reason": diagnostic[1]}
    try:
        require_flow(context)
        writable = writable_props(component, context.get("capabilities"), creation=True, context=context)
        minimum = {"label", "name"} if requires_name(component) else {"label"}
        if not minimum <= writable:
            raise CapabilityUnavailable("MISSING_CREATION_CORE_PROPS", "本轮宿主未授权新增所需的字段标题或数据库字段名称。")
        validate_writable_props(component, {key: "" for key in minimum}, context.get("capabilities"),
                                creation=True, context=context)
    except CapabilityUnavailable as error:
        return {"supported": False, "code": error.code, "reason": str(error)}
    return {"supported": True}


def validate_creation_definition(component, prop, definition, context):
    if not isinstance(definition, Mapping) or definition.get("supported") is False or definition.get("writable") is False:
        raise CapabilityUnavailable("UNSUPPORTED_CREATION_PROPERTY", "本轮宿主未授权新增时配置此项属性。")
    operations = definition.get("operations")
    if not isinstance(operations, list) or "set" not in operations:
        raise CapabilityUnavailable("OPERATION_UNSUPPORTED", "本轮宿主未授权设置此项属性。")
    schema = definition.get("valueSchema", definition.get("schema"))
    handler = definition.get("handlerId")
    scalar = handler == "scalar.v1" and isinstance(schema, Mapping) and schema.get("type") in ("string", "number", "integer", "boolean")
    if not scalar and (not isinstance(handler, str) or prop not in _HANDLERS.get(handler, set())):
        raise CapabilityUnavailable("MISSING_COMPOUND_HANDLER", "缺少已登记且匹配此项配置的真实宿主处理器。")
    if not isinstance(schema, Mapping) or not schema:
        raise CapabilityUnavailable("MISSING_VALUE_SCHEMA", "宿主未提供该配置的值约束。")
    validate_scope(definition, context, f"{component}.{prop}")
    get_component_rules(component).validate_handler(prop, definition)
    return schema


def locally_creatable(component, prop):
    return (component in PROPERTY_COMPONENTS
            and prop in get_component_rules(component).properties
            and prop not in BASIC_PROPERTIES | _DEFERRED
            and not (component == "NumberPicker" and prop in _RANGE_LEAVES))


class FieldConfigurationError(CapabilityUnavailable):
    def __init__(self, code, field, prop, reason, *, index=None):
        component = field.get("component_name", field.get("componentName", ""))
        component = component if isinstance(component, str) else ""
        props = field.get("props")
        label = field.get("label") or (props.get("label") if isinstance(props, Mapping) else None)
        label = label if isinstance(label, str) and label.strip() else None
        subject = f'字段“{label}”' if label else f"第{index + 1}个字段" if index is not None else "待新增字段"
        display = property_label(component, prop)
        message = f"{subject}的“{display}”未通过：{reason}"
        super().__init__(code, message)
        self.diagnostic = {"code": code, "message": message, "property": prop,
                           "propertyLabel": display}
        if component:
            self.diagnostic["componentName"] = component
        if label:
            self.diagnostic["fieldLabel"] = label
        if index is not None:
            self.diagnostic["fieldIndex"] = index


def property_label(component, prop):
    if isinstance(component, str) and component in PROPERTY_COMPONENTS:
        try:
            label = get_component_rules(component).property_metadata(prop).get("label")
        except Rejected:
            return prop
        if label:
            return label
    labels = set()
    for name in PROPERTY_COMPONENTS:
        try:
            labels.add(get_component_rules(name).property_metadata(prop).get("label"))
        except Rejected:
            continue
    labels.discard(None)
    if len(labels) == 1:
        return labels.pop()
    return FIELD_LABELS.get(prop, prop)


def field_value_error(field, prop, reason, *, index=None):
    return ValueError(str(FieldConfigurationError("INVALID_FIELD_VALUE", field, prop, reason, index=index)))


def creation_enabled(context):
    value = context.get("capabilities", {}).get("componentCreation", {})
    return (isinstance(value, Mapping) and value.get("contractVersion") == CREATION_CONTRACT
            and value.get("atomic") is True and value.get("actionVersions") == CREATION_VERSIONS)


def creation_version(context, mode):
    version = CREATION_VERSIONS[mode]
    caps = context.get("capabilities", {})
    if not creation_enabled(context):
        raise CapabilityUnavailable("CREATION_PROPERTIES_UNSUPPORTED", "宿主未声明组件属性的原子新增能力。")
    versions = caps.get("supportedActionVersions", context.get("supportedActionVersions"))
    from .contracts import declared
    declaration = versions.get("form.add_component") if isinstance(versions, Mapping) and "form.add_component" in versions else versions
    if not declared(declaration, version):
        raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", f"宿主未授权扩展属性新增动作版本 {version}。")
    actions = caps.get("actions")
    if isinstance(actions, Mapping):
        action = actions.get("form.add_component")
        if isinstance(action, Mapping) and ("versions" in action or "schemaVersions" in action) and not declared(action, version):
            raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", f"新增动作未授权扩展属性版本 {version}。")
    if not isinstance(caps.get("catalogVersion"), str) or not caps["catalogVersion"].strip():
        raise CapabilityUnavailable("MISSING_CATALOG_VERSION", "扩展属性新增缺少真实属性目录版本。")
    return version


def semantic_creation_in(items, context):
    if not creation_enabled(context):
        return False
    return any(item.get("capability") == "form.add_component"
               and isinstance(item.get("slots", {}).get("payload", {}).get("props"), Mapping)
               and set(item["slots"]["payload"]["props"]) - set(creation_schemas(
                   item["slots"]["payload"].get("componentName")))
               for item in items)


def validate_creation_action_versions(actions, context, mode):
    from .contracts import declared
    caps = context.get("capabilities", {})
    version = creation_version(context, mode)
    for action in actions:
        name = action["action"]
        for source in (caps.get("supportedActionVersions"), context.get("supportedActionVersions")):
            if isinstance(source, Mapping) and name in source and not declared(source[name], version):
                raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", f"宿主未授权 {name} 的 {version} 版本。")
        source = caps.get("actions")
        declaration = source.get(name) if isinstance(source, Mapping) else None
        if (isinstance(declaration, Mapping)
                and ("versions" in declaration or "schemaVersions" in declaration)
                and not declared(declaration, version)):
            raise CapabilityUnavailable("ACTION_VERSION_UNSUPPORTED", f"宿主未授权 {name} 的 {version} 版本。")


def creation_definitions(component, context):
    """Only the independent creation directory authorizes semantic properties."""
    require_flow(context, properties=True)
    if not creation_enabled(context):
        raise CapabilityUnavailable("CREATION_PROPERTIES_UNSUPPORTED", "宿主未声明组件属性的原子新增能力。")
    metadata = require_component(component, context.get("capabilities"), context=context, creation=True)
    create = metadata.get("create")
    definitions = create.get("properties") if isinstance(create, Mapping) else None
    if not isinstance(definitions, Mapping):
        raise CapabilityUnavailable("MISSING_CREATION_PROPERTY_CATALOG", "宿主未提供该组件独立的新增属性授权。")
    return definitions


def field_properties_schema(context=None, *, components=None, properties=None):
    """Narrow model suggestions; the compiler still validates each component."""
    from .host import component_catalog
    schemas = {}
    requested = None if properties is None else {
        (item["component_name"], item["property"]) for item in properties
    }
    if context is None:
        return {"type": "object", "properties": {}, "additionalProperties": False}
    for component in component_catalog(context.get("capabilities")):
        if component not in PROPERTY_COMPONENTS or components is not None and component not in components:
            continue
        rules = get_component_rules(component)
        try:
            definitions = creation_definitions(component, context)
        except CapabilityUnavailable:
            continue
        for prop, definition in definitions.items():
            if requested is not None and (component, prop) not in requested:
                continue
            if not locally_creatable(component, prop) or not isinstance(definition, Mapping):
                continue
            try:
                schema = validate_creation_definition(component, prop, definition, context)
            except (CapabilityUnavailable, Rejected):
                continue
            choices = schemas.setdefault(prop, [])
            if schema not in choices:
                choices.append(deepcopy(schema))
    return {"type": "object", "additionalProperties": False, "properties": {
        prop: choices[0] if len(choices) == 1 else {"anyOf": choices}
        for prop, choices in schemas.items()}}


def validate_creation_properties(component, basic, values, context, *, field=None):
    """Validate the final candidate while keeping semantic values in the action."""
    from .properties import _json_safe, _references

    field = field or {"component_name": component, **basic}
    if not isinstance(values, Mapping) or not _json_safe(values):
        raise FieldConfigurationError("INVALID_FIELD_PROPERTIES", field, "properties", "请提供有限、结构完整的组件属性配置。")
    if not values:
        return {}
    prop = next(iter(values))
    try:
        definitions = creation_definitions(component, context)
        rules = get_component_rules(component)
        canonical = {}
        for key, value in values.items():
            prop = key
            if not isinstance(key, str) or not key or "." in key or "[" in key or key in {"__proto__", "constructor", "prototype"}:
                raise CapabilityUnavailable("FORBIDDEN_PROPERTY", "不允许身份、任意路径或内部配置。")
            prop = rules.canonical_property(key)
            if prop in BASIC_PROPERTIES or prop in {"id", "clientRef", "client_ref", "componentName", "component_name", "identifiers", "sourceFieldId", "disabledName"}:
                raise CapabilityUnavailable("FORBIDDEN_PROPERTY", "基础字段和身份不能在扩展属性中重复或改写。")
            if prop in _DEFERRED:
                raise CapabilityUnavailable("CONFIGURATION_DEFERRED", "此配置依赖接口资料，当前暂缓通过 Agent 配置。")
            if not locally_creatable(component, prop):
                raise CapabilityUnavailable("UNSUPPORTED_PROPERTY", "该组件没有已登记的此项属性规则。")
            if prop in canonical:
                raise CapabilityUnavailable("PROPERTY_CONFLICT", "同一属性不能通过不同名称重复配置。")
            definition = definitions.get(prop)
            schema = validate_creation_definition(component, prop, definition, context)
            validate_schema(value, schema)
            intrinsic = rules.intrinsic_schema(prop)
            if intrinsic:
                validate_schema(value, intrinsic)
            canonical[prop] = deepcopy(value)
        candidate = {"id": "__new_component__", "componentName": component,
                     "props": {"name": basic.get("name")}}
        expected = {}
        for prop, value in basic.items():
            if prop in ("name", "options"):
                if prop == "options":
                    candidate["props"]["options"] = {"dataSource": [
                        {**option, "primaryKey": str(index), "activeKey": False, "disabled": False, "color": None}
                        for index, option in enumerate(value, 1)], "isColor": False, "nextValueSeed": len(value) + 1}
                continue
            if prop in rules.properties:
                rules.validate(candidate, prop, value, {})
                rules.simulate(candidate, prop, {"exists": True, "value": value})
                expected[prop] = rules.snapshot(candidate, prop)
        original_candidate = deepcopy(candidate)
        for prop, value in canonical.items():
            definition = definitions[prop]
            if not rules.dependencies(prop):
                rules.validate(candidate, prop, value, definition)
            after = rules.after(candidate, prop, "set", {"value": value}, definition)
            rules.simulate(candidate, prop, after)
            canonical[prop] = deepcopy(after["value"])
            expected[prop] = after
        nodes = deepcopy(context.get("currentSchema", {}).get("fields", []))
        candidates = [*nodes, candidate]
        for prop, value in canonical.items():
            definition = definitions[prop]
            rules.validate(candidate, prop, value, definition)
            rules.validate_compound(candidate, prop, value, definition, [*nodes, original_candidate], candidates)
            if rules.uses_canvas_references(prop):
                _references(value, nodes, definition)
            prerequisite = rules.properties[prop].prerequisite
            declared_conditions = definition.get("conditions", {})
            if isinstance(declared_conditions, Mapping):
                conditions = dict(declared_conditions)
            elif isinstance(declared_conditions, list) and all(isinstance(item, str) for item in declared_conditions):
                conditions = {}
            else:
                raise CapabilityUnavailable("INVALID_PROPERTY_CONDITIONS", "宿主属性条件声明无效。")
            if prerequisite and not (prop == "requiredMessage" and not value):
                conditions.setdefault(prerequisite, True)
            for dependency, required in conditions.items():
                state = rules.snapshot(candidate, rules.canonical_property(dependency))
                if not state["exists"] or state.get("value") != required:
                    raise CapabilityUnavailable("PROPERTY_CONDITION_UNMET", f"请先满足“{property_label(component, dependency)}”的配置条件。")
            rules.validate_candidate(candidate, prop)
        for prop, after in expected.items():
            if not rules.matches(prop, rules.snapshot(candidate, prop), after):
                raise CapabilityUnavailable("SEMANTIC_CONFLICT", "与同字段其他配置的联动效果冲突，无法同时满足。")
            rules.validate_candidate(candidate, prop)
        return canonical
    except FieldConfigurationError:
        raise
    except (CapabilityUnavailable, Rejected) as error:
        raise FieldConfigurationError(error.code, field, prop, str(error) if isinstance(error, CapabilityUnavailable) else error.message) from error


def validate_field_shape(field, *, index=None, complete=False):
    from .completion import FormInformationRequired
    if not isinstance(field, dict):
        raise ValueError(f"第{index + 1}个字段必须为对象。" if index is not None else "字段必须为对象。")
    unknown = set(field) - FIELD_KEYS
    if unknown:
        prop = sorted(unknown)[0]
        raise field_value_error(field, prop, "字段结构未支持此配置；组件属性请放在属性配置中。", index=index)
    component = field.get("component_name")
    if component is not None and (not isinstance(component, str) or not component.strip()):
        raise field_value_error(field, "component_name", "字段类型必须为明确的组件名称。", index=index)
    if complete:
        required = ("label", "component_name", "client_ref")
        if requires_name(component):
            required += ("name",)
        for prop in required:
            if prop not in field:
                if prop in ("label", "component_name"):
                    raise FormInformationRequired(field, prop, str(field_value_error(field, prop, "缺少必需信息。", index=index)))
                raise field_value_error(field, prop, "缺少必需信息。", index=index)
    for prop, value in field.items():
        if prop in {"properties", "props"}:
            from .properties import _json_safe
            valid = isinstance(value, dict) and _json_safe(value)
        elif prop == "required":
            valid = type(value) is bool
        elif prop == "options":
            valid = isinstance(value, list) and all(
                isinstance(option, dict) and set(option) == {"label", "value"}
                and all(isinstance(v, str) and v.strip() for v in option.values()) for option in value)
        else:
            valid = isinstance(value, str) and bool(value.strip())
        if not valid:
            raise field_value_error(field, prop, "配置值的类型或内容不合法。", index=index)
"""Audited static Flow creation keys, independent of legacy lifecycle rights.

Source: host component-creation-catalog.ts (2026-12-02). Complex defaults
remain the host meta's responsibility; they are never model-supplied patches.
"""
from copy import deepcopy
from collections.abc import Mapping

from .components import CREATION_COMPONENTS, OPTION_COMPONENTS
from .components.validation import Rejected, validate_schema
from .modes import CapabilityUnavailable

RESTRICTED_COMPONENTS = frozenset({"Input", "Input.TextArea", "NumberPicker", "TimePicker"})
AUXILIARY_COMPONENTS = frozenset({"CustomText", "CustomButton", "Divider", "CustomParagraph", "CustomSlider", "PowerPoint", "ProjectId"})
TEXT = {"type": "string", "maxLength": 4000}
BOOL = {"type": "boolean"}


def choice(*values):
    return {"type": "string", "enum": list(values)}


def number(minimum, maximum):
    return {"type": "number", "minimum": minimum, "maximum": maximum}


STATIC_PROPERTIES = {
    "Radio.Group": {}, "CheckboxGroup": {"direction": choice("horizontal", "vertical"), "supportReverseSelect": BOOL},
    "SelectSingle": {"placeholder": TEXT}, "SelectMulti": {"placeholder": TEXT}, "DatePicker": {"placeholder": TEXT},
    "RangePicker": {"dateFormat": choice("YYYY", "YYYY-MM", "YYYY-MM-DD", "YYYY-MM-DD HH", "YYYY-MM-DD HH:mm", "YYYY-MM-DD HH:mm:ss"), "allowClear": BOOL},
    "CascaderSelect": {"placeholder": TEXT, "multiple": BOOL, "showSearch": BOOL, "allowClear": BOOL, "changeOnSelect": BOOL},
    "Upload": {"buttonText": TEXT, "singleFileUpload": BOOL, "showUploadButton": BOOL, "uploadFileLimit": number(1, 100)},
    "CustomText": {"textAlign": choice("left", "center", "right")}, "CustomButton": {"buttonText": TEXT}, "Divider": {},
    "ImageUpload": {"singleImageUpload": BOOL, "uploadQuantityLimit": number(1, 100), "hideImageTitle": BOOL},
    "Switch": {"type": choice("button", "checkbox"), "checkedChildren": TEXT, "unCheckedChildren": TEXT, "defaultValue": BOOL},
    "CustomParagraph": {}, "CustomSlider": {"speed": number(1, 60)},
    "Rating": {"count": number(1, 10), "allowHalf": BOOL, "size": choice("small", "medium", "large"), "character": choice("star", "like", "thumbsUp", "trophy", "lotus")},
    "AssociateProcess": {"multiple": BOOL, "enableDataHyperlink": BOOL},
    "PersonSelect": {"placeholder": TEXT, "multiple": BOOL, "allowClear": BOOL},
    "DepartmentSelect": {"placeholder": TEXT, "multiple": BOOL, "allowClear": BOOL},
    "AssociateForm": {"multiple": BOOL, "enableDataHyperlink": BOOL},
    "AssociateDocument": {"single": BOOL, "enableDataHyperlink": BOOL},
    "RichText": {"placeholder": TEXT, "contentHeight": number(100, 2000), "autoHeight": BOOL},
    "SerialNo": {}, "Calculate": {"precision": number(0, 10), "thousandsSeparator": BOOL},
    "AreaCascader": {"allowClear": BOOL, "showSearch": BOOL, "showCountry": BOOL},
    "CustomProgress": {"defaultValue": number(0, 100)},
    "PowerPoint": {"customInterval": {**number(1, 60), "description": "仅预置隐藏的自定义间隔；不会开启轮播。创建不开放autoplayMode，宿主meta默认none仍为不轮播。"}, "lazyLoad": BOOL},
    "CustomDatasourceCascader": {"placeholder": TEXT, "showSearch": BOOL, "hasClear": BOOL},
    "ProjectId": {}, "AssociateData": {"placeholder": TEXT, "multiple": BOOL},
    "CorrespondenceUnit": {"placeholder": TEXT, "multiple": BOOL}, "RepeatCycle": {}, "MessageRemind": {},
}


def requires_name(component):
    return component not in AUXILIARY_COMPONENTS


def creation_schemas(component):
    if component not in CREATION_COMPONENTS:
        return {}
    result = {"label": {"type": "string", "minLength": 1, "maxLength": 50}}
    if requires_name(component):
        result["name"] = {"type": "string", "minLength": 1, "maxLength": 50}
        if component != "Calculate":
            result["required"] = {"type": "boolean", "const": False} if component == "Switch" else deepcopy(BOOL)
    if component in RESTRICTED_COMPONENTS:
        result["placeholder"] = deepcopy(TEXT)
    else:
        result.update(deepcopy(STATIC_PROPERTIES[component]))
    if component in OPTION_COMPONENTS:
        result["options"] = {"type": "array", "minItems": 1, "maxItems": 1000, "items": {
            "type": "object", "additionalProperties": False, "required": ["label", "value"],
            "properties": {"label": {"type": "string", "minLength": 1}, "value": {"type": "string", "minLength": 1}}}}
    return result


def props_schema(component, writable=None):
    schemas = creation_schemas(component)
    if writable is not None:
        schemas = {key: value for key, value in schemas.items() if key in writable}
    return {"type": "object", "additionalProperties": False, "properties": schemas}


def validate_creation(component, props, context):
    if component not in CREATION_COMPONENTS:
        raise CapabilityUnavailable("UNSUPPORTED_COMPONENT", f"尚未登记组件新增: {component}。")
    if not isinstance(props, Mapping):
        raise ValueError("新增 props 必须是对象")
    try:
        if component not in RESTRICTED_COMPONENTS and ("label" not in props or not isinstance(props["label"], str) or not props["label"].strip()):
            from .completion import FormInformationRequired
            raise FormInformationRequired(props, "label", "需要明确新增组件的字段标题")
        if requires_name(component) and component not in RESTRICTED_COMPONENTS:
            if not props.get("name"):
                from .completion import FormInformationRequired
                raise FormInformationRequired(props, "name", "需要明确新增字段的数据库字段名称")
            from .proposal import _validate_field_name, _existing_field_names
            _validate_field_name(props.get("name", ""), context, _existing_field_names(context))
        validate_schema(dict(props), props_schema(component))
    except Rejected as error:
        raise CapabilityUnavailable(error.code, str(error)) from error
