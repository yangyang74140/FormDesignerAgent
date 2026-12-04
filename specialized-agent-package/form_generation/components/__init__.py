"""Generation component catalog and registered intrinsic property rules."""
from .registry import PROPERTY_COMPONENTS, get_component_rules, property_names

LIFECYCLE_COMPONENTS = (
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
FLOW_COMPONENTS = LIFECYCLE_COMPONENTS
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
    "PersonSelect": "人员选择",
    "DepartmentSelect": "部门选择",
    "CorrespondenceUnit": "收发文单位",
    "AreaCascader": "国家地区",
    "CustomProgress": "进度条",
    "PowerPoint": "幻灯片",
    "CustomDatasourceCascader": "数据级联",
    "RepeatCycle": "重复周期",
    "MessageRemind": "消息提醒",
    "RichText": "富文本",
    "SerialNo": "编号",
    "Calculate": "运算组件",
    "AssociateProcess": "关联流程",
    "AssociateForm": "关联表单",
    "AssociateDocument": "关联文档",
    "AssociateData": "关联数据",
    "ProjectId": "项目ID",
}
COMPONENT_ALIASES = {
    **{name: name for name in COMPONENT_LABELS},
    **{label: name for name, label in COMPONENT_LABELS.items()},
    "单行输入框": "Input", "输入框": "Input", "文本框": "Input",
    "多行输入框": "Input.TextArea",
    "下拉多选": "SelectMulti", "复选框组": "CheckboxGroup",
    "人员类型": "PersonSelect", "部门类型": "DepartmentSelect",
    "上传": "Upload", "上传组件": "Upload", "文件上传": "Upload",
    "图片": "ImageUpload", "运算": "Calculate",
}
FIELD_COMPONENTS = FLOW_COMPONENTS + tuple(
    name for name in COMPONENT_LABELS
    if name not in FLOW_COMPONENTS and name in PROPERTY_COMPONENTS
    and get_component_rules(name).raw_property_names(creation=True)
)

CREATION_COMPONENTS = tuple(COMPONENT_LABELS)

__all__ = [
    "CREATION_COMPONENTS", "LIFECYCLE_COMPONENTS", "FLOW_COMPONENTS", "FIELD_COMPONENTS",
    "OPTION_COMPONENTS", "COMPONENT_LABELS", "COMPONENT_ALIASES", "PROPERTY_COMPONENTS",
    "get_component_rules", "property_names",
]
