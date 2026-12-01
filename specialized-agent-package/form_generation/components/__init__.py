"""Generation component catalog and registered intrinsic property rules."""
from .registry import PROPERTY_COMPONENTS, get_component_rules, property_names

FLOW_COMPONENTS = (
    "Input",
    "Input.TextArea",
    "DatePicker",
    "TimePicker",
    "NumberPicker",
    "Radio.Group",
    "SelectSingle",
    "SelectMulti",
    "CheckboxGroup",
    "Switch",
)
OPTION_COMPONENTS = frozenset({"Radio.Group", "SelectSingle", "SelectMulti", "CheckboxGroup"})
COMPONENT_LABELS = {
    "Input": "单行文本",
    "Input.TextArea": "多行文本",
    "DatePicker": "日期",
    "RangePicker": "日期区间",
    "CascaderSelect": "级联选择",
    "Upload": "附件",
    "TimePicker": "时间",
    "NumberPicker": "数字",
    "Radio.Group": "单选框",
    "SelectSingle": "下拉单选",
    "SelectMulti": "下拉复选",
    "CheckboxGroup": "复选框",
    "Switch": "开关",
    "Rating": "评分",
    "CustomText": "文本",
    "CustomButton": "按钮",
    "Divider": "分割线",
    "ImageUpload": "图片上传",
    "CustomParagraph": "描述文本",
    "CustomSlider": "轮播图",
}

__all__ = [
    "FLOW_COMPONENTS", "OPTION_COMPONENTS", "COMPONENT_LABELS", "PROPERTY_COMPONENTS",
    "get_component_rules", "property_names",
]
