# 组件目录与扩展方式

生成与属性修改是不同的登记范围。下表保留截至2026-12-01的属性登记及新增基线；**当前新增扩展见下节，不是设计器真实组件全集，也不代表宿主已支持全部属性操作**。2026-11-30 按指定设计器源码复核并补齐多行文本、数字、时间的全量属性映射；来源、暂缓、身份保护及本地／外部差异见[三组件核验](../../../doc/component-property-inventory.md#2026-11-30-三组件全量转换复核)。

七类组件的历史宿主资料见仓库属性核验清单；后续全量复核见各族规范。2026-11-30至12-01的属性转换共登记37类，最初仅10类基础创建；该历史转换本身不授予宿主能力。**当前（2026-12-02批量接入后）**指定本地宿主已接入用户33类组件的创建及609条非暂缓属性语义，1312条实际存储操作逐项验证通过，非仅最初七类或单选接入后的八类。四选项组件的属性／操作数分别为 Radio.Group 20／47、CheckboxGroup 21／49、SelectSingle 23／54、SelectMulti 25／59。当前状态见[批量接入说明](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)；下面历史表不构成当前拒绝依据，每轮仍校验真实 capabilities、节点策略和操作前置条件。

### 选择关联表单字段的当前恢复范围

本轮用户要求参照 Input 继续接入所有真实有该面板属性的组件，并明确恢复多行文本此项。真实 meta 共22类，完整名单、目录类型和 AssociateForm 绑定ID差异见[公共关联规则](../properties.md#选择关联表单字段)。各同名定义显式登记并共享处理器，真实设计器正式导出后同步能力profile；仅 PC Flow 已有顶层字段 set／改绑／clear。新增、copy/reset/unset、无真实面板项的组件、公式／监控均不因此开放，源码与本地验证不代表部署。下表历史计数及各族旧审计按其日期理解，不作为当前拒绝依据。

### 历史属性转换登记表（截至2026-12-02批量接入前）

本表保留来源定义与此前接入事实；其中创建及宿主缺口已由下方当前创建矩阵、属性核验及三端接入记录更新，不能把历史“未登记／未接入”作为本轮拒绝依据。

| componentName | 历史创建登记 | 属性规则与历史接入 | 属性定义文件 | 已有规则说明 |
| --- | --- | --- | --- | --- |
| Input | 支持 | 支持 | [Input.py](../../form_generation/components/definitions/Input.py) | [文本](./text.md) |
| Input.TextArea | 支持 | 支持 | [InputTextArea.py](../../form_generation/components/definitions/InputTextArea.py) | [文本](./text.md) |
| NumberPicker | 支持 | 支持 | [NumberPicker.py](../../form_generation/components/definitions/NumberPicker.py) | [数字](./number.md) |
| DatePicker | 支持 | 支持 | [DatePicker.py](../../form_generation/components/definitions/DatePicker.py) | [日期时间](./temporal.md) |
| TimePicker | 支持 | 支持 | [TimePicker.py](../../form_generation/components/definitions/TimePicker.py) | [日期时间](./temporal.md) |
| SelectSingle | 支持 | 支持 | [SelectSingle.py](../../form_generation/components/definitions/SelectSingle.py) | [选项](./choice.md)／[下拉](./dropdown.md) |
| SelectMulti | 支持 | 支持 | [SelectMulti.py](../../form_generation/components/definitions/SelectMulti.py) | [选项](./choice.md)／[下拉](./dropdown.md) |
| Radio.Group | 支持（2026-12-02 指定本地宿主接入 Flow 创建） | 支持（指定本地宿主接入20条非暂缓 PC Flow 属性；未部署） | [RadioGroup.py](../../form_generation/components/definitions/RadioGroup.py) | [单／复选框](./choice-groups.md) |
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

2026-12-02 创建已独立扩展，逐类键见下方矩阵；属性登记本身仍不授予创建或转换能力。`FLOW_COMPONENTS` 旧十类原始更新／转换范围独立保留；人员类型／人员选择归一为 PersonSelect。CascaderSelect 不得将模板示例树当作真实选项，CustomButton 的移动 Flow 创建未注册。原始 `form.update_component` 不能绕过专用语义校验，新增扩展的27类已有配置必须使用 `form.property.change`。

当前 `form.field.define` 接收基础槽位及可选受控props，不表示可以一次性生成已有属性全部语义。完整生成仍支持单层Flow，不自动开放容器或Grid；原始转换保留原10类范围。

## 2026-12-02 受控创建矩阵

当前37类均有本地创建登记，不再仅原10类；上表的历史“未登记／未接入”描述按此前转换时点理解。本轮新增33类与指定宿主创建目录逐项对齐，真实context中33类静态props均编译ready；新增 `creation.py` 管受控schema，原始新增与字段IR复用。Calculate／Switch必填边界反例补齐后全套635项回归通过。**这只证明创建编译，不等于每项已有属性的真实存储／清空／重置均已验证，也不代表已部署。**

表中“字段”通常有label/name/required基础键；Calculate排除required，Switch仅允许required=false，不由创建绕过面板限制。“辅助／命名例外”仅label；附加键不是任意props入口。ProjectId真实类别仍field，仅命名例外，不改为helper或伪造system=false。所有未传配置使用宿主真实meta，不由Agent构造复杂默认。最终仍取每轮create授权交集。

| componentName | 创建身份 | 附加静态创建键 |
| --- | --- | --- |
| Radio.Group | 字段 | options |
| CheckboxGroup | 字段 | direction、supportReverseSelect、options |
| SelectSingle | 字段 | placeholder、options |
| SelectMulti | 字段 | placeholder、options |
| DatePicker | 字段 | placeholder |
| RangePicker | 字段 | dateFormat、allowClear |
| CascaderSelect | 字段 | placeholder、multiple、showSearch、allowClear、changeOnSelect |
| Upload | 字段 | buttonText、singleFileUpload、showUploadButton、uploadFileLimit |
| CustomText | 辅助 | textAlign（内容对齐） |
| CustomButton | 辅助 | buttonText |
| Divider | 辅助 | 无 |
| ImageUpload | 字段 | singleImageUpload、uploadQuantityLimit、hideImageTitle |
| Switch | 字段 | type、checkedChildren、unCheckedChildren、defaultValue（布尔） |
| CustomParagraph | 辅助 | 无 |
| CustomSlider | 辅助 | speed |
| Rating | 字段 | count、allowHalf、size、character |
| AssociateProcess | 字段 | multiple、enableDataHyperlink |
| PersonSelect | 字段 | placeholder、multiple、allowClear |
| DepartmentSelect | 字段 | placeholder、multiple、allowClear |
| AssociateForm | 字段 | multiple、enableDataHyperlink |
| AssociateDocument | 字段 | single、enableDataHyperlink |
| RichText | 字段 | placeholder、contentHeight、autoHeight |
| SerialNo | 字段 | 无 |
| Calculate | 字段 | precision、thousandsSeparator |
| AreaCascader | 字段 | allowClear、showSearch、showCountry |
| CustomProgress | 字段 | defaultValue（有限数字） |
| PowerPoint | 辅助 | customInterval、lazyLoad |
| CustomDatasourceCascader | 字段 | placeholder、showSearch、hasClear |
| ProjectId | 命名例外 | 无 |
| AssociateData | 字段 | placeholder、multiple |
| CorrespondenceUnit | 字段 | placeholder、multiple |
| RepeatCycle | 字段 | 无 |
| MessageRemind | 字段 | 无 |

创建props不包括已有属性全部语义。图集、富文本内容、级联树、周期／提醒复合默认、本表引用等创建时未开放；已有节点按相应语义和真实handler单独授权，不通过后补修改本批clientRef绕行。PowerPoint自定义间隔仅保存静态隐藏配置，不自动开启自定义轮播。接口暂缓项继续明确拒绝。原Input、Input.TextArea、NumberPicker、TimePicker基础创建范围保留；旧原始update/convert范围也保持10类独立登记。

## 如何维护

- `components/common.py` 定义公共语义和可复用类型，例如描述、标题、权限。`components/definitions/` 每个组件一个同名属性文件，专有属性和处理就近维护，例如 DatePicker 可选星期、TimePicker 秒步长。`definitions/_shared/` 只提取多个组件实际共享的定义和处理，例如日期时间默认值与范围。
- 同名属性允许有不同定义：Input 的 format 是文本格式校验，DatePicker 的 format 是日期格式；SelectMulti 的 defaultValue 是数组，NumberPicker 的默认值内容是有限数值；Switch／Rating的defaultValue直接存布尔／数值，CustomText的textAlign为内容对齐。
- `COMMON_PROPERTY_NAMES` 可按真实来源选择公共子集；缺省保持已有公共组合。组件 `canonical_property` 可在公共别名前处理同名不同义配置；`property_storage` 与专用 snapshot/simulate 共同说明真实存储，`resolve` 可根据已核验的组件回退读取有效值（真实宿主resolvedProperties优先），不自动放开写入。CustomText 的 textAlign 为内容对齐（含center），不能映为普通字段标题对齐。
- 新增组件时在 `definitions/` 新增同名文件并在 `registry.py` 显式注册；`Input.TextArea` 的文件名为 `InputTextArea.py`、`Radio.Group` 的文件名为 `RadioGroup.py`，注册名保留 Schema 原名。复用公共与已有共享定义，避免复制整份公共属性；不为未实现的组件创建空定义。只有属性名没有类型、清空和默认值语义的定义不算完成。
- 新增复杂属性时补专用校验与副本预览行为，同时要求宿主真实 handlerId；不要把复杂属性直接 spread 到 props。接口暂缓属性保留可解释知识并由属性规则拒绝写操作。当前未开放的通用规则／联动／公式预留动作不注册，未知能力明确未支持；未来新增须重新核验真实授权和处理器，不能把未实现冒充接口依赖。`LOCAL_REFERENCE_PROPERTIES` 仅用于经组件自身有界schema及专用校验的本地业务引用，例如关联流程固定列的fieldId；其他语义仍校验画布节点引用。
- 用编译入口验证用户行为、宿主授权与错误结果；注册表测试验证返回值隔离及具体组件覆盖，不让测试依赖集中私有字典。

现有宿主七类组件的全量属性、默认模板与核验记录见[属性清单](../../../doc/component-property-inventory.md)。该清单是资料来源，其中标为建议或待接入的部分仍需结合宿主实现核实；以下各族规范只说明 Agent 当前语义和限制。
