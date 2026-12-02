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
