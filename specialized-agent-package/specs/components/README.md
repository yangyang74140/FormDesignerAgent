# 组件目录与扩展方式

生成与属性修改是不同的登记范围。下表保留截至2026-12-01的属性登记及新增基线；**当前新增扩展见下节，不是设计器真实组件全集，也不代表宿主已支持全部属性操作**。2026-11-30 按指定设计器源码复核并补齐多行文本、数字、时间的全量属性映射；来源、暂缓、身份保护及本地／外部差异见[三组件核验](../../../doc/component-property-inventory.md#2026-11-30-三组件全量转换复核)。

七类组件的历史宿主资料见仓库属性核验清单；后续全量复核见各族规范。2026-11-30 本地补齐单选框、复选框、下拉单选、下拉复选，随后补入日期区间、级联选择、附件属性规则，随后全量转换文本、按钮、分割线、图片上传、开关、描述文本、轮播图、评分，2026-12-01 再补入17种组件，共三十七种组件、十种基础字段、三十七类属性规则。真实宿主的七类属性处理器范围未因此扩大，操作仍以本轮 capabilities 和对应源码为准。

| componentName | 新增登记历史基线（12-01） | Agent 已登记属性修改 | 属性定义文件 | 已有规则说明 |
| --- | --- | --- | --- | --- |
| Input | 支持 | 支持 | [Input.py](../../form_generation/components/definitions/Input.py) | [文本](./text.md) |
| Input.TextArea | 支持 | 支持 | [InputTextArea.py](../../form_generation/components/definitions/InputTextArea.py) | [文本](./text.md) |
| NumberPicker | 支持 | 支持 | [NumberPicker.py](../../form_generation/components/definitions/NumberPicker.py) | [数字](./number.md) |
| DatePicker | 支持 | 支持 | [DatePicker.py](../../form_generation/components/definitions/DatePicker.py) | [日期时间](./temporal.md) |
| TimePicker | 支持 | 支持 | [TimePicker.py](../../form_generation/components/definitions/TimePicker.py) | [日期时间](./temporal.md) |
| SelectSingle | 支持 | 支持 | [SelectSingle.py](../../form_generation/components/definitions/SelectSingle.py) | [选项](./choice.md)／[下拉](./dropdown.md) |
| SelectMulti | 支持 | 支持 | [SelectMulti.py](../../form_generation/components/definitions/SelectMulti.py) | [选项](./choice.md)／[下拉](./dropdown.md) |
| Radio.Group | 已登记（真实 create 白名单未接入） | 支持（真实宿主属性目录未接入） | [RadioGroup.py](../../form_generation/components/definitions/RadioGroup.py) | [单／复选框](./choice-groups.md) |
| CheckboxGroup | 已登记（真实 create 白名单未接入） | 支持（真实宿主属性目录未接入） | [CheckboxGroup.py](../../form_generation/components/definitions/CheckboxGroup.py) | [单／复选框](./choice-groups.md) |
| RangePicker | 未登记 | 支持（真实宿主属性目录未接入） | [RangePicker.py](../../form_generation/components/definitions/RangePicker.py) | [日期区间](./date-range.md) |
| CascaderSelect | 未登记 | 支持（真实宿主属性目录未接入） | [CascaderSelect.py](../../form_generation/components/definitions/CascaderSelect.py) | [级联选择](./cascader.md) |
| Upload | 未登记 | 支持（真实宿主属性目录未接入） | [Upload.py](../../form_generation/components/definitions/Upload.py) | [附件](./attachment.md) |
| Switch | 支持 | 支持（真实宿主属性目录未接入） | [Switch.py](../../form_generation/components/definitions/Switch.py) | [开关／评分](./switch-rating.md) |
| Rating | 未登记 | 支持（真实宿主属性目录未接入） | [Rating.py](../../form_generation/components/definitions/Rating.py) | [开关／评分](./switch-rating.md) |
| CustomText | 未登记 | 支持（真实宿主属性目录未接入） | [CustomText.py](../../form_generation/components/definitions/CustomText.py) | [静态内容](./static-content.md) |
| CustomButton | 未登记 | 支持（真实宿主属性目录未接入） | [CustomButton.py](../../form_generation/components/definitions/CustomButton.py) | [按钮](./button.md) |
| Divider | 未登记 | 支持（真实宿主属性目录未接入） | [Divider.py](../../form_generation/components/definitions/Divider.py) | [静态内容](./static-content.md) |
| ImageUpload | 未登记 | 支持（真实宿主属性目录未接入） | [ImageUpload.py](../../form_generation/components/definitions/ImageUpload.py) | [图片／轮播图](./media.md) |
| CustomParagraph | 未登记 | 支持（真实宿主属性目录未接入） | [CustomParagraph.py](../../form_generation/components/definitions/CustomParagraph.py) | [静态内容](./static-content.md) |
| CustomSlider | 未登记 | 支持（真实宿主属性目录未接入） | [CustomSlider.py](../../form_generation/components/definitions/CustomSlider.py) | [图片／轮播图](./media.md) |
| PersonSelect | 未登记 | 本地规则（真实宿主未接入；目录配置暂缓） | [PersonSelect.py](../../form_generation/components/definitions/PersonSelect.py) | [组织选择](./organization.md) |
| DepartmentSelect | 未登记 | 本地规则（真实宿主未接入；目录配置暂缓） | [DepartmentSelect.py](../../form_generation/components/definitions/DepartmentSelect.py) | [组织选择](./organization.md) |
| CorrespondenceUnit | 未登记 | 本地规则（真实宿主未接入；目录配置暂缓） | [CorrespondenceUnit.py](../../form_generation/components/definitions/CorrespondenceUnit.py) | [组织选择](./organization.md) |
| AreaCascader | 未登记 | 本地规则（真实宿主未接入） | [AreaCascader.py](../../form_generation/components/definitions/AreaCascader.py) | [国家地区／进度条／幻灯片](./region-progress-presentation.md) |
| CustomProgress | 未登记 | 本地规则（真实宿主未接入） | [CustomProgress.py](../../form_generation/components/definitions/CustomProgress.py) | [国家地区／进度条／幻灯片](./region-progress-presentation.md) |
| PowerPoint | 未登记 | 本地规则（真实宿主未接入；文件来源暂缓） | [PowerPoint.py](../../form_generation/components/definitions/PowerPoint.py) | [国家地区／进度条／幻灯片](./region-progress-presentation.md) |
| CustomDatasourceCascader | 未登记 | 本地规则（真实宿主未接入；远程来源暂缓） | [CustomDatasourceCascader.py](../../form_generation/components/definitions/CustomDatasourceCascader.py) | [数据级联／重复周期／消息提醒](./cascade-cycle-reminder.md) |
| RepeatCycle | 未登记 | 本地规则（真实宿主未接入） | [RepeatCycle.py](../../form_generation/components/definitions/RepeatCycle.py) | [数据级联／重复周期／消息提醒](./cascade-cycle-reminder.md) |
| MessageRemind | 未登记 | 本地规则（真实宿主未接入） | [MessageRemind.py](../../form_generation/components/definitions/MessageRemind.py) | [数据级联／重复周期／消息提醒](./cascade-cycle-reminder.md) |
| RichText | 未登记 | 本地规则（真实宿主未接入） | [RichText.py](../../form_generation/components/definitions/RichText.py) | [富文本／编号／运算](./rich-number-calculation.md) |
| SerialNo | 未登记 | 本地规则（真实宿主未接入） | [SerialNo.py](../../form_generation/components/definitions/SerialNo.py) | [富文本／编号／运算](./rich-number-calculation.md) |
| Calculate | 未登记 | 本地规则（公式／监控暂缓，真实宿主未接入） | [Calculate.py](../../form_generation/components/definitions/Calculate.py) | [富文本／编号／运算](./rich-number-calculation.md) |
| AssociateProcess | 未登记 | 本地规则（真实宿主未接入；远程来源暂缓） | [AssociateProcess.py](../../form_generation/components/definitions/AssociateProcess.py) | [关联与项目](./associations.md) |
| AssociateForm | 未登记 | 本地规则（真实宿主未接入；远程来源暂缓） | [AssociateForm.py](../../form_generation/components/definitions/AssociateForm.py) | [关联与项目](./associations.md) |
| AssociateDocument | 未登记 | 本地规则（真实宿主未接入；远程来源暂缓） | [AssociateDocument.py](../../form_generation/components/definitions/AssociateDocument.py) | [关联与项目](./associations.md) |
| AssociateData | 未登记 | 本地规则（真实宿主未接入；远程来源暂缓） | [AssociateData.py](../../form_generation/components/definitions/AssociateData.py) | [关联与项目](./associations.md) |
| ProjectId | 未登记 | 本地规则（真实宿主未接入） | [ProjectId.py](../../form_generation/components/definitions/ProjectId.py) | [关联与项目](./associations.md) |

## 基础新增范围（2026-12-02）

`FIELD_COMPONENTS` 现包含上表除 `CascaderSelect` 外的36类；原始新增和字段 IR 共用该目录。额外26类在各自定义文件以 `RAW_CREATE_PROPERTY_NAMES` 显式登记基础键，三类组织选择复用族定义；后续只新增属性注册不会自动得到新增授权。`FLOW_COMPONENTS` 保留旧十类，用于原始更新和转换的独立门禁，不随创建扩展。未登记原始更新的组件须使用 `form.property.change`，新增能力不授予平面 options 或复杂配置透传。

| 基础创建键 | 组件 |
| --- | --- |
| label/name/required/placeholder | PersonSelect、DepartmentSelect、CorrespondenceUnit、RichText、AssociateData |
| label/name/required | RangePicker、Upload、Rating、ImageUpload、AreaCascader、CustomProgress、CustomDatasourceCascader、RepeatCycle、MessageRemind、SerialNo、AssociateProcess、AssociateForm、AssociateDocument |
| label/name | CustomText、CustomButton、Divider、CustomParagraph、CustomSlider、PowerPoint、Calculate、ProjectId |

以上仍取真实 `create.writableProps`、属性关闭、端与布局的交集；没有授权不输出 ready。人员类型／人员选择归一为 PersonSelect，部门类型归一为 DepartmentSelect。辅助组件保留 `helper` 类别、不计业务字段数量，不统一写 required；Calculate 和 ProjectId 同样无本地必填键。宿主工厂补真实默认模板，不把整份 defaultProps 放进 actions。未配来源或内容时仅生成真实空态组件，业务服务和高级配置分别处理。

`CascaderSelect` 的模板含示例省市树，不能当真实业务选项；现有 options 七槽位只表达四类平面选项，静态树创建暂未接入，已有树仍可依语义属性修改。CustomButton 的真实移动 Flow 未注册，宿主不可开放其移动创建。Grid 和容器仍未开放。

当前 `form.field.define` 只接收 client_ref、component_name、label、name、required、placeholder、options。属性模块支持 precision 等配置，不代表字段定义 IR 已支持一次性生成所有这些属性。完整字段生成支持单层 Flow；不因属性注册表扩展而自动开放容器或 Grid。

## 如何维护

- `components/common.py` 定义公共语义和可复用类型，例如描述、标题、权限。`components/definitions/` 每个组件一个同名属性文件，专有属性和处理就近维护，例如 DatePicker 可选星期、TimePicker 秒步长。`definitions/_shared/` 只提取多个组件实际共享的定义和处理，例如日期时间默认值与范围。
- 同名属性允许有不同定义：Input 的 format 是文本格式校验，DatePicker 的 format 是日期格式；SelectMulti 的 defaultValue 是数组，NumberPicker 的默认值内容是有限数值；Switch／Rating的defaultValue直接存布尔／数值，CustomText的textAlign为内容对齐。
- `COMMON_PROPERTY_NAMES` 可按真实来源选择公共子集；缺省保持已有公共组合。组件 `canonical_property` 可在公共别名前处理同名不同义配置；`property_storage` 与专用 snapshot/simulate 共同说明真实存储，`resolve` 可根据已核验的组件回退读取有效值（真实宿主resolvedProperties优先），不自动放开写入。CustomText 的 textAlign 为内容对齐（含center），不能映为普通字段标题对齐。
- 新增组件时在 `definitions/` 新增同名文件并在 `registry.py` 显式注册；`Input.TextArea` 的文件名为 `InputTextArea.py`、`Radio.Group` 的文件名为 `RadioGroup.py`，注册名保留 Schema 原名。复用公共与已有共享定义，避免复制整份公共属性；不为未实现的组件创建空定义。只有属性名没有类型、清空和默认值语义的定义不算完成。
- 新增复杂属性时补专用校验与副本预览行为，同时要求宿主真实 handlerId；不要把复杂属性直接 spread 到 props。接口暂缓属性保留可解释知识并拒绝写操作，同名定义 `DEFERRED_EXTENSION_ACTIONS` 限制对应目标的通用公式／关联入口；无已实现处理器的独立扩展用 `UNSUPPORTED_EXTENSION_ACTIONS` 明确拒绝，不能把未实现冒充接口依赖。`LOCAL_REFERENCE_PROPERTIES` 仅用于经组件自身有界schema及专用校验的本地业务引用，例如关联流程固定列的fieldId；其他语义仍校验画布节点引用。
- 用编译入口验证用户行为、宿主授权与错误结果；注册表测试验证返回值隔离及具体组件覆盖，不让测试依赖集中私有字典。

现有宿主七类组件的全量属性、默认模板与核验记录见[属性清单](../../../doc/component-property-inventory.md)。该清单是资料来源，其中标为建议或待接入的部分仍需结合宿主实现核实；以下各族规范只说明 Agent 当前语义和限制。
