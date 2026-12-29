# 组件属性数据与 Agent 接入边界

## 本轮关联字段扩展核验

参照Input已跑通的选择关联表单字段，用户明确恢复其余真实有该属性的21类组件，包括Input.TextArea，当前共22类。名单、真实meta／setter来源、目标原始componentName、私有目录fieldType/dataFormId及AssociateForm根映射优先级见[公共关联规则](../specialized-agent-package/specs/properties.md#选择关联表单字段)。仅PC Flow已有顶层字段set／改绑／clear，其他原有收口保持；下方历次“关联字段暂缓／尚缺处理器／多行文本排除”保留为历史，不再作为此范围的当前结论。

正式设计器定义及四模式profile已同步，只新增21条relatedField，既有定义不变。真实Python→宿主22类联测均通过独立目录读取、设置／改绑／clear、原子双写、幂等、undo／redo和保存分离，详见[本轮接入](./ai-chat-property-edit-integration.md#单行文本关联字段两轮澄清接入)。新增关联、copy/reset/unset、公式／监控、无真实面板属性的组件和其他端／布局仍不开放；本地核验不表示真实平台模型、业务接口或部署已验收。

## 2026-12-02 批量双授权核验

本轮用户明确授权33类组件同时扩展创建与已有属性配置；不再沿用十种基础字段／七槽位作为永久创建范围。33类现有本地语义共673条，包含公共复用、专有复合规则和暂缓知识，不等于673项均可写。运行时能力必须分别取本地创建规则与真实 `create`、本地属性规则与真实 `properties`／handler／节点策略的交集。逐类现状见[组件目录](../specialized-agent-package/specs/components/README.md)，共同验收见[接入说明](./ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。

本轮Agent全套643项通过；创建33类静态props使用真实context编译ready。属性样本当前609条授权，33类共673条知识语义，差集主要为接口暂缓、移动专有、内部不消费项及复合语义替代的叶子；逐语义目录、handler合同、编译、实际应用与clear/reset存储证据分开记录。真实目录未开放query/readable，609条当前值查询均按预期QUERY_UNSUPPORTED；上下文resolvedProperties不是新查询卡授权。宿主完整操作报告1312条passed已按component/property/operation及storedBefore/After归入会话矩阵，与609目录全部advertised操作逐项对账：expected1312／verified1312／missing0；模型公共链路、原子批次及部署仍分别验收。安全静态HTML共享语料扩为73条，两端结果一致且Agent独立重验73/73通过；未修改Renderer、未打包部署。

下文七类资料及历次转换清单保留原核验日期、独立来源对账与历史缺口；旧“宿主未接入”不是当前目录的静态白名单，后续须以本轮真实源码、context及自动验证证据更新。矩阵统计不重新冒充一次全量设计器面板审计。接口依赖项、身份、内部状态、辅助类别不适用项及现有模式限制保持，不因创建扩展自动开放原始修改或转换。

整理日期：2026-11-18。范围：当前 ts-ui-ai-form-frontend-refactor 项目中的七类组件及 PC 属性面板。此次仅整理与核验，未修改业务源码、项目 docs、依赖或参考项目。

## 1. 文档范围与阅读说明

本文将属性数据、复杂结构、执行规则、完整 Schema 示例和核验结果合并在一份 Markdown 中，可独立阅读，无需配套 JSON 文件。

- 已从实际源码执行提取七类组件元数据，共 **188 个“组件 + 属性键”条目**；同一个 defaultValue 的自定义/公式 Setter 保留为独立行，共 193 行。它们不是 188 个全局不同属性，也不表示全部已经能由 Agent 正确修改。
- 第 2–5 节：组件标识、截图映射、公共与专有属性，包含中文含义、类型、初始值、枚举、范围和写入条件。
- 第 6–8 节：默认值、选项、日期时间范围、关联字段、清空方式、权限及布局联动。
- 第 9–10 节：当前 Agent 能力缺口与属性逐项勾选协议建议。
- 第 11 节：完整单行文本 FormSchema 示例。
- 第 12 节：十项源码行为核验结果与源码证据入口。

属性表和现状说明以整理时核验的源码为依据；文中标为“建议”“需要接入”的执行和清空规则不能视作宿主已部署。Agent 当前规则及实现分层见包内[属性规范](../specialized-agent-package/specs/properties.md)和[组件目录](../specialized-agent-package/specs/components/README.md)；后续实现进展以这些规范、源码与测试为准，不把本清单的历史缺口描述当作最新状态。声明 writableProps 本身不代表对应能力已实现。

2026-11-27 名称一致性补充：本次七项属性的面板标准中文名、内部映射与当前宿主限制统一维护在[属性规范](../specialized-agent-package/specs/properties.md#设计器标准中文名)，不以简称“尺寸／标题位置／标题对齐”替换正式面板名。本清单“中文含义”也含解释性名称，不能都视作面板原文：例如 `textMaxLength` 在当前面板 label 是空白，`uniqueMessage` 是“不允许重复值”下的“提示内容”；解释语义须附父级位置，不能虚构新面板名。后续转换按[转换规范](../component-conversion.md#53-属性中文名与设计器一致)核验。

## 2026-12-01 十七类组件属性转换

本轮依据指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 的当前磁盘源码，调查起始HEAD为 `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b`，起始工作区干净。按项目要求先用CodeGraph，再核验meta展开、setter、PC编辑／查看、移动Flow／独立Grid、共享运行时及AI属性目录。设计器保持只读。

| 范围 | 专有规则与来源处置 |
| --- | --- |
| 关联流程、关联表单、关联文档、关联数据、项目ID | [关联与项目](../specialized-agent-package/specs/components/associations.md)：187条来源、处理187、未处理0；115条本地语义 |
| 人员选择、部门选择、收发文单位 | [组织选择](../specialized-agent-package/specs/components/organization.md)：223条来源、处理223、未处理0；71条本地语义 |
| 富文本、编号、运算 | [富文本／编号／运算](../specialized-agent-package/specs/components/rich-number-calculation.md)：208条来源、处理208、未处理0；68条本地语义；标准组件名“运算组件”，“运算”为别名 |
| 国家地区、进度条、幻灯片 | [地区／进度／幻灯片](../specialized-agent-package/specs/components/region-progress-presentation.md)：131条来源、处理131、未处理0；58条本地语义 |
| 数据级联、重复周期、消息提醒 | [数据级联／周期／提醒](../specialized-agent-package/specs/components/cascade-cycle-reminder.md)：185条来源、处理185、未处理0；62条本地语义 |

五组共934条来源记录，已处理934、未处理0；登记374条本地组件语义（含公共复用及暂缓知识，不等于374项可通过真实宿主写入）。处置为本地完成／外部待接340、已有公共规则复核46、接口配置暂缓100、有意排除448；来源数含条件setter、复合子键及运行时／内部候选，各组计数单位在专属规范注明，不能当作独立面板项数。逐项清单位于本次会话的五份 `*-source-inventory.json`，稳定事实保留于上述规范。

公共定义复用 `common.py`，关联与组织选择在实际共享的 `_shared/association.py`、`_shared/organization.py` 中维护族行为，各组件使用同名定义；没有把专有属性集中到编译器。按真实面板子集登记名称、选项、类型与操作，复合属性保留专用handler和有界schema要求；字段身份、内部状态与仅运行时键有意排除。接口资料依赖项只登记知识与写入拒绝，详细条目见[待办](../component-property-backlog.md#34-新17类组件的接口配置2026-12-01)。

本地组件／属性索引扩至37类，基础字段仍10种，既有七槽位不扩。知识说明通过注册规则按需产生，可在无query授权或无当前表单时解释，不读取真实属性值。已有属性修改、当前值查询、复制、撤销及混合变更仍各自检查目录、处理器、节点策略、revision、before和PC Flow；原始props、平面options及新增／转换动作不能绕过仅属性登记范围。新组件的通用公式／关联扩展按局部声明拒绝，旧组件原入口未统一变更。

最终验证：`python3 -B -m unittest discover -s specialized-agent-package/tests -q` 共599项通过，包含本次专项、公开编译／模拟Pipeline、名称与权限隔离、四模式、原始动作／通用扩展绕行、单一动作协议、源码收集与包内相对导入检查。测试临时ZIP不作为交付产物；未替换已有上传ZIP。模拟生成器验证输入与编排，不代表真实模型识别已验收。

真实设计器尚未接入这些组件的属性目录／执行闭环；Agent模型副本的标准名补全不自动改变确认卡投影。测试fixture只证明本地规则和编排，不证明真实模型、宿主Apply、实际消费产物或部署。本轮不运行外部项目构建、不调用目录／上传／公式／排程服务，不打包或提升版本。

## 2026-11-30 八类组件全部属性转换复核

本次继续按同一指定设计器、HEAD和只读范围，核验文本、按钮、分割线、图片、开关、描述文本、轮播图、评分。真实“图片”身份为 `ImageUpload`，面板名“图片上传”；文本是辅助组件 `CustomText`，与单行文本 `Input` 分开。来源清单按meta公共筛选、setter与条件、隐藏运行时、PC／移动及独立Grid入口建立，不从Agent注册表反推全集。

| 本次范围 | 来源条目 | 本地语义条数 | 逐项说明 |
| --- | --- | --- | --- |
| 文本CustomText／分割线Divider／描述文本CustomParagraph | 103，处理103、未处理0 | 合计24 | [静态内容](../specialized-agent-package/specs/components/static-content.md)：真实公共子集、受控富文本、内容对齐、分割线类型／颜色与段落主题副作用 |
| 按钮CustomButton | 72，处理72、未处理0 | 11 | [按钮](../specialized-agent-package/specs/components/button.md)：外观、状态及静态HTTP(S)外链事件，四种打开方式、参数、尺寸、名称、启停和排序有界校验；接口配置暂缓，JS及未实现运行时分支明确拒绝 |
| 图片上传ImageUpload／轮播图CustomSlider | 66，处理66、未处理0 | 23／8 | [图片／轮播图](../specialized-agent-package/specs/components/media.md)：静态配置、图集身份与真实图片来源分别处理，不伪造上传或目录资料 |
| 开关Switch／评分Rating | 117，处理117、未处理0 | 18／20 | [开关／评分](../specialized-agent-package/specs/components/switch-rating.md)：开关排除必填，布尔默认；评分保留面板小数，由运行时夹紧取整，不重写业务值 |

八类来源合计358条、已处理358、未处理0；登记104条组件语义（含复用公共规则及明确暂缓说明），不等于104项都可通过真实宿主操作。每项详细处置在会话 `static-content/button/media/switch-rating-conversion-audit.json`；数字包含子项／条件记录而非全局唯一属性键。当前Agent知识／属性组件共20种、基础字段仍10种；PC Flow属性门禁、唯一actions、节点策略及协议不变。公共候选过滤前项也有记录，不能为追求相同条数给辅助组件补不适用属性。

宿主真实目录仍只有原七类；本次未修改外部项目或消费端，未提升版本或重新打包。知识说明不要求读取当前值；查询／复制／撤销及可执行修改分别要求真实授权。完整来源盘点、Agent本地规则与外部接入分别报告；当前接口配置暂缓项及不支持事件边界保留在[待办](../component-property-backlog.md)，不得从“已盘点”推断“全部可写”。

最终执行 `python3 -B -m unittest discover -s specialized-agent-package/tests -q`，509项全部通过，包含前一批日期／日期区间／级联／附件回归、本批八类专项、公开编译与模拟Pipeline、模式／权限／原始动作隔离、源码收集和相对导入完整性。按钮专项19项、静态内容15项、媒体12项、开关／评分10项；专项是全量的子集，不重复相加。评分历史缺失默认分数不从模板0推断，描述文本按主题与兼容颜色解析有效值，宿主resolvedProperties优先。模拟模型仅证明本地编排与元数据；未运行外部设计器构建、执行按钮事件、上传文件或验收真实部署。

## 2026-11-30 日期、日期区间、级联选择、附件转换复核

本次事实来源为用户指定的 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend`，HEAD `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`。按当前磁盘核验，外部仅 `packages/form-designer/package.json` 有既有改动，本次未修改外部项目。第2–12节继续保留2026-11-18历史资料，不将其旧缺口当作本次结论。

| 组件 | 本次转换与来源证据 | 当前层次 |
| --- | --- | --- |
| 日期 DatePicker | [完整日期核验](../specialized-agent-package/specs/components/temporal.md#datepicker-完整来源复核2026-11-30)：16个公共面板键＋9个组件唯一键，共25键／26条setter行；对应23条本地语义；41条来源记录均有处置，未处理0 | 中文名、枚举、默认、星期／范围、联动和知识说明已验证；自定义标题及只读显示真实目录待接，关联／公式／监控暂缓 |
| 日期区间 RangePicker | [日期区间来源与逐项对账](../specialized-agent-package/specs/components/date-range.md)：60条来源记录，24面板唯一键／25条setter行，22条语义；未处理0 | 新增本地属性及知识规则；当前真实宿主未有该组件属性目录，新增字段IR未扩展 |
| 级联选择 CascaderSelect | [级联选择来源与逐项对账](../specialized-agent-package/specs/components/cascader.md)：47条来源记录，23项合成面板，25条语义含隐藏知识；未处理0 | 按真实树结构处理，不能混同平面选项；本地属性及知识规则与真实目录授权独立 |
| 附件 Upload | [附件来源与逐项对账](../specialized-agent-package/specs/components/attachment.md)：60条来源记录，30项面板，29条语义；未处理0 | 静态配置与上传执行分别核验；本地规则不表示文件服务、真实应用或后端限制已生效 |

公共规则复用 `common.py`，具体组件的复合行为位于同名定义；date/range只复用实际一致的日期工具，级联和附件不继承无依据的平面选项／静态默认值协议。接口依赖配置的具体处置持续维护在[属性待办](../component-property-backlog.md)。字段生成仍为十种及既有七槽位，新增三类属性组件不得借原始props update绕行语义校验。属性修改、当前值读取、复制及撤销只限PC Flow，知识说明可跨模式且不读取当前值。

四类共208条来源记录已处理、0未处理，对应99条组件语义（含复用公共规则与暂缓／只读知识）；全量Agent回归452项通过，包含包源码收集和相对导入完整性校验，未生成新ZIP。

本次自动验证覆盖公开编译入口、标准名和模型可见目录、无读取授权的知识说明、合规／非法配置、复合快照／清空／重置、依赖与最终候选、四模式拒绝、生成范围及包源码收集。模拟生成器只证明编排和模型输入，不等于真实模型已识别自然语言。真实宿主新组件目录、实际确认卡安装产物、外部应用与部署不在本次只读转换验收范围；逐组件具体计数和处置以链接规范及会话审计JSON为准。

## 2. 组件标识与初始数据

| 用户名称 | componentName | 代码显示名称 | placeholder 初始值 | 默认值初始结构 |
|---|---|---|---|---|
| 单行文本 | `Input` | 单行文本 | `` | `mode="undefined", value=""` |
| 多行文本 | `Input.TextArea` | 多行文本 | `` | `mode="undefined", value=""` |
| 数字 | `NumberPicker` | 数字 | `请输入数字` | `mode="undefined", value=undefined` |
| 日期 | `DatePicker` | 日期 | `年-月-日` | `mode="undefined", value=""` |
| 时间 | `TimePicker` | 时间 | `请选择时间` | `mode="undefined", value=""` |
| 下拉单选 | `SelectSingle` | 下拉单选 | `请选择` | `""` |
| 下拉多选 | `SelectMulti` | 下拉复选 | `请选择` | `[]` |

当前节点模型是 fields[].props（容器子节点使用 children）；不是旧文档中的 CustomFormItem 包 Input 宿主结构。node.title 是组件类型标题快照，业务字段标题使用 props.label；目标定位使用 node.id，不能用标题或数据库字段名代替。

## 3. 截图属性映射（已核实）

| 界面语义 | Schema / 执行语义 | 说明 |
|---|---|---|
| 占位提示 | props.placeholder | 文本；清空为字符串空值 |
| 描述信息 | props.extra | 文本；面板最多 200 字符 |
| 描述平铺 / 问号 | props.extraType = text / icon | 初始 icon；Grid 表单级 extraType 存在时可统一覆盖字段描述方式 |
| 默认值“1” | 依组件设置默认值模式与内容 | 文本为字符串“1”，数字为 number 1，日期/时间必须是对应格式字符串；下拉为真实选项 value |
| 必填 | access.required，通过 applyAccessToggle | 兼容 required 时要保持一致；单独写 required 不足以复用面板联动 |
| 隐藏标题 | props.hideTitle = true | 七类组件只在 Flow 暴露该面板属性 |
| 标题左/右对齐 | props.textAlign = left / right | 字段可独立覆盖；未设置继承表单；不是输入内容对齐 |
| 标题上下 / 左右 | props.labelPosition = top / left | 字段可独立覆盖；未设置继承表单；仅 Flow 面板 |
| 尺寸大 / 默认 / 小 | props.size = large / medium / small | Schema 是 medium，控件内部映射 middle；移动端面板隐藏 size |
| 数据库字段名称 | props.name | 新增时可生成；当前更新动作明确拒绝已有字段改名，不能列为修改能力 |

## 4. 七类组件公共属性

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `label` / 字段标题 | string | "单行文本" | 最多 50 字符 | 普通字段条件下可配置 |
| `enableCustomTitle` / 自定义标题 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `customTitle` / 自定义标题文字 | string | "" | 最多 50 字符 | enableCustomTitle 为真 |
| `name` / 数据库字段名称 | string | "" | 最多 50 字符 | Agent 修改现有字段禁止 |
| `extra` / 描述信息 | string | "" | 最多 200 字符 | 普通字段条件下可配置 |
| `extraType` / 描述显示方式 | string | "icon" | "text" / "icon" | 普通字段条件下可配置 |
| `required` / 必填 | boolean | access.required：false | 面板未声明范围/枚举 | 写 access.required |
| `requiredMessage` / 必填提示内容 | string | 未声明（不等于 false） | 面板未声明范围/枚举 | required 为真 |
| `edit` / 编辑 | boolean | access.editable：true | 面板未声明范围/枚举 | 写 access.editable |
| `display` / 显示 | boolean | access.visible：true | 面板未声明范围/枚举 | 写 access.visible |
| `disableManualEdit` / 禁止手工编辑 | boolean | access.forbidManualInput：false | 面板未声明范围/枚举 | 写 access.forbidManualInput |
| `hideTitle` / 隐藏标题 | boolean | false | 面板未声明范围/枚举 | 仅 Flow |
| `readOnlyDisplay` / 只读显示 | boolean | false | false / true | 普通字段条件下可配置 |
| `textAlign` / 文字对齐方式 | string | 未写入；继承表单，最终 left | "left" / "right" | 仅 Flow |
| `labelPosition` / 字段标题位置 | string | 未写入；继承表单，最终 left | "top" / "left" | 仅 Flow |
| `size` / 组件尺寸 | string | "medium" | "medium" / "large" / "small" | 普通字段条件下可配置 |

补充：label 的默认值按各组件名称变化；name 的 meta 初始空字符串只用于模板，createNodeFromDef 会自动生成名称。required 的面板值来自 resolveFieldAccess；该函数不会从旧 props.required 兜底。公共默认值里没有 access 对象时，其权威默认值为 visible=true、editable=true、required=false、forbidManualInput=false。

清空/恢复建议（需要执行器实现）：字符串写空字符串；布尔开关关闭并执行相应联动；size 恢复 medium；extraType 恢复 icon；textAlign/labelPosition 移除局部键以恢复继承；标题不能清空；数据库字段名不能经修改提案清空或重命名。数值配置不能统一当成 0；应根据属性恢复默认值或解除条件。

## 5. 各组件专有属性

### 单行文本：`Input`

后续已按用户指定的 `ts-ui-ai-form-frontend` 当前源码复核单行公共／专有属性、四种端／布局、格式处理器与 AI 目录。完整转换结果见[文本组件规则](../specialized-agent-package/specs/components/text.md)：本地规则不代表宿主全量开放；当前 AI 目录以 `textLengthLimit`、`formatValidation` 成组写入，公式、关联和唯一性等仍有明确边界。以下表格保留原始属性盘点，历史绝对路径不是本次调查对象。

来源：[input.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/input.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位符 | string | "" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `defaultValueConfig` / 默认值 | string | "undefined" | "undefined" / "custom" / "formula" | 普通字段条件下可配置 |
| `defaultValue` / 默认值内容 | string \| FormulaDefaultValue | "" | 面板未声明范围/枚举 | custom / formula 模式分别使用对应 Setter；须成组写入 |
| `allowClear` / 清除按钮 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `showLimitHint` / 显示计数器 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `textMaxLength` / 计数器与输入长度上限 | number (finite) | 200 | min=1 | showLimitHint 为真 |
| `enableQuickCopy` / 快捷复制 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `enableLinkParser` / 解析超链接 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `isUnique` / 不允许重复值 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `uniqueMessage` / 重复值提示内容 | string | 未声明（不等于 false） | 面板未声明范围/枚举 | isUnique 为真 |
| `format` / 格式校验 | string | "none" | "none" / "chinese" / "number" / "letter" / "letter_num" / "phone" / "tel" / "postcode" / "idcard" / "email" | 普通字段条件下可配置 |
| `formatMessage` / 格式校验提示内容 | string | 未声明（不等于 false） | 面板未声明范围/枚举 | format ≠ "none" |

### 多行文本：`Input.TextArea`

来源：[input-textarea.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/input-textarea.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位符 | string | "" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `defaultValueConfig` / 默认值 | string | "undefined" | "undefined" / "custom" / "formula" | 普通字段条件下可配置 |
| `defaultValue` / 默认值内容 | string \| FormulaDefaultValue | "" | 面板未声明范围/枚举 | custom / formula 模式分别使用对应 Setter；须成组写入 |
| `rows` / 行数 | number (finite) | 3 | min=3；max=10 | 普通字段条件下可配置 |
| `disableAutoHeight` / 禁止高度自撑 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `showEmptyLines` / 显示空行 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `showLimitHint` / 显示计数器 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `textMaxLength` / 计数器与输入长度上限 | number (finite) | 200 | min=1 | showLimitHint 为真 |
| `enableQuickCopy` / 快捷复制 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `enableLinkParser` / 解析超链接 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |

### 数字：`NumberPicker`

来源：[number-picker.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/number-picker.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位提示 | string | "请输入数字" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `defaultValueConfig` / 默认值 | string | "undefined" | "undefined" / "custom" / "formula" | 普通字段条件下可配置 |
| `defaultValue` / 默认值内容 | number (finite) \| FormulaDefaultValue | undefined | 面板未声明范围/枚举 | custom / formula 模式分别使用对应 Setter；须成组写入 |
| `precision` / 小数位数 | number (finite) | 0 | min=0；max=10 | 保存后锁定 |
| `numberType` / 类型 | string | "numeric" | "numeric" / "permille" / "percent" | 保存后锁定 |
| `showAmountInUppercase` / 金额大写 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `amountInUppercase` / 金额大写显示 | string | "outer" | "inner" / "outer" | showAmountInUppercase 为真 |
| `thousandsSeparator` / 千位分隔符 | boolean | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `step` / 步长 | number (finite) | 1 | min=0 | 普通字段条件下可配置 |
| `innerAfter` / 单位 | string | "" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `minEnable` / 最小值 | boolean | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `min` / 最小值阈值 | number (finite) | 未声明（不等于 false） | 面板未声明范围/枚举 | minEnable 为真 |
| `minMessage` / 最小值提示内容 | string | 未声明（不等于 false） | 面板未声明范围/枚举 | minEnable 为真 |
| `maxEnable` / 最大值 | boolean | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `max` / 最大值阈值 | number (finite) | 未声明（不等于 false） | 面板未声明范围/枚举 | maxEnable 为真 |
| `maxMessage` / 最大值提示内容 | string | 未声明（不等于 false） | 面板未声明范围/枚举 | maxEnable 为真 |

### 日期：`DatePicker`

来源：[date-picker.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/date-picker.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位提示 | string | "年-月-日" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `defaultValueConfig` / 默认值 | string | "undefined" | "undefined" / "custom" / "systemDate" / "formula" | 普通字段条件下可配置 |
| `defaultValue` / 默认值内容 | string \| FormulaDefaultValue | "" | 面板未声明范围/枚举 | custom / formula 模式分别使用对应 Setter；须成组写入 |
| `format` / 日期格式 | string | "YYYY-MM-DD" | "YYYY" / "YYYY-MM" / "YYYY-MM-DD" / "YYYY-MM-DD HH" / "YYYY-MM-DD HH:mm" / "YYYY-MM-DD HH:mm:ss" | 保存后锁定 |
| `allowClear` / 清除按钮 | boolean | true | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `disabledDays` / 可选星期 | { enabled: boolean; days: string[] } \| null | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `minTimeCondition` / 最早时间 | TimeConditionValue \| null | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `maxTimeCondition` / 最晚时间 | TimeConditionValue \| null | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |

### 时间：`TimePicker`

来源：[time-picker.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/time-picker.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位提示 | string | "请选择时间" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `defaultValueConfig` / 默认值 | string | "undefined" | "undefined" / "custom" / "systemTime" / "formula" | 普通字段条件下可配置 |
| `defaultValue` / 默认值内容 | string \| FormulaDefaultValue | "" | 面板未声明范围/枚举 | custom / formula 模式分别使用对应 Setter；须成组写入 |
| `format` / 格式 | string | "HH:mm:ss" | "HH:mm:ss" / "HH:mm" | 保存后锁定 |
| `allowClear` / 清除按钮 | boolean | true | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `minuteStep` / 分钟步长 | number (finite) | 1 | min=1；max=59 | 普通字段条件下可配置 |
| `secondStep` / 秒步长 | number (finite) | 1 | min=1；max=59 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `minTimeCondition` / 最早时间 | TimeConditionValue \| null | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `maxTimeCondition` / 最晚时间 | TimeConditionValue \| null | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |

### 下拉单选：`SelectSingle`

来源：[select-single.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/select-single.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位提示 | string | "请选择" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `allowClear` / 清除按钮 | boolean | true | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `popupMatchSelectWidth` / 下拉菜单宽度限制 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `showSearch` / 可搜索 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `options` / 选项配置 | CustomComplexOptionValue | {"dataSource":[{"primaryKey":"1","value":"1","label":"选项1","activeKey":false,"color":null,"disabled":false},{"primaryKey":"2","value":"2","label":"选项2","activeKey":false,"color":null,"disabled":false},{"primaryKey":"3","value":"3","label":"选项3","activeKey":false,"color":null,"disabled":false}],"isColor":false,"nextValueSeed":4} | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |

### 下拉复选：`SelectMulti`

来源：[select-multi.meta.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/component-metas/basic/select-multi.meta.ts)

| 属性 / 中文含义 | 类型 | 初始值 / 回退 | 枚举 / 限制 | 显示 / 写入条件 |
|---|---|---|---|---|
| `placeholder` / 占位提示 | string | "请选择" | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `popupMatchSelectWidth` / 下拉菜单宽度限制 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `selectAll` / 全选功能 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `showSearch` / 可搜索 | boolean | false | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `supportReverseSelect` / 支持反选 | boolean | true | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `options` / 选项配置 | CustomComplexOptionValue | {"dataSource":[{"primaryKey":"1","value":"1","label":"选项1","activeKey":false,"color":null,"disabled":false},{"primaryKey":"2","value":"2","label":"选项2","activeKey":false,"color":null,"disabled":false},{"primaryKey":"3","value":"3","label":"选项3","activeKey":false,"color":null,"disabled":false}],"isColor":false,"nextValueSeed":4} | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `relatedField` / 选择关联表单字段 | RelatedFieldValue \| undefined | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `maxCountEnable` / 最多选择数 | boolean | 未声明（不等于 false） | 面板未声明范围/枚举 | 普通字段条件下可配置 |
| `maxTagCount` / 最多选择数 | number (finite) | 未声明（不等于 false） | min=1 | maxCountEnable 为真 |
| `maxCountMessage` / 超出最多选择数提示内容 | string | 未声明（不等于 false） | 面板未声明范围/枚举 | maxCountEnable 为真 |


这些上下限来自面板配置。当前 Agent 适配器未普遍校验 min/max、长度、有限枚举与跨属性组合；不能把面板限制直接当作 Agent 已强制执行。rows、步长、位数等是否强制整数也应由最终属性协议明确，不把面板未声明的约束伪称现有校验。

专有语义：

- 单行/多行：showLimitHint 开启后才将 textMaxLength 作为运行态输入长度限制，并显示计数器；默认 textMaxLength=200，但开关初始 false。多行不提供格式校验、不重复值和清除按钮面板项。快捷复制/解析超链接主要用于只读展示。
- 单行格式枚举：none（无）、chinese（中文）、number（数字）、letter（字母）、letter_num（字母和数字）、phone（手机号码）、tel（电话号码）、postcode（邮编）、idcard（身份证）、email（邮箱）。isUnique 与 uniqueMessage 是面板配置；Agent 配置这两项不要求查重服务，实际重复判定和提示展示由设计器项目负责。指定本地 AI 宿主已开放 Input PC Flow 配置，仍须真实目录和节点授权，不能仅凭属性存在宣称后端校验已接通。
- 数字：precision=0、step=1、numberType=numeric。numberType 还有 permille（千分比）、percent（百分比）。运行时显示百分比/千分比分别乘 100/1000，写回除以同一倍率；如要表达 10%，存储值为 0.1。金额大写仅在 numeric 类型生效。min/max 要与 minEnable/maxEnable 成组设置，关闭开关并不等同自动删除原阈值。
- 日期：format 改变会覆盖 placeholder；切到 YYYY 或 YYYY-MM 时还会清 disabledDays=null。保存后 format 锁定。默认值和固定边界按 format 写字符串。
- 时间：面板 format 只有 HH:mm:ss、HH:mm，保存后锁定；minuteStep/secondStep 初始 1、面板范围 1–59。hourStep 初始 1，但没有面板编辑行，不应因为存在于 defaultProps 就自动暴露为 Agent 可修改属性。HH:mm 下 secondStep 不影响实际秒列。
- 下拉单选：有 allowClear（初始 true）；多选没有清除按钮配置，运行时明确忽略历史 allowClear 并强制 false。
- 下拉多选：selectAll=false、supportReverseSelect=true；maxCountEnable + maxTagCount + maxCountMessage 才是最多选择数配置，其中 maxTagCount 在此业务里用于选择数量上限，不可直接解释成 antd 的折叠标签数。

## 6. 默认值不是一个简单属性

### 6.1 文本 / 数字 / 日期 / 时间

| 组件 | 模式枚举 | custom 内容 | 清空规则 |
|---|---|---|---|
| Input / Input.TextArea | undefined / custom / formula | string | mode 字符串设为 undefined，删除/清理 defaultValue |
| NumberPicker | undefined / custom / formula | 有限 number | 同上；0 是合法默认值，不可按空值处理 |
| DatePicker | undefined / custom / systemDate / formula | 按 format 的 string | systemDate 和 undefined 都清静态 defaultValue |
| TimePicker | undefined / custom / systemTime / formula | 按 format 的 string | systemTime 和 undefined 都清静态 defaultValue |

这里的模式 undefined 是字面字符串 **"undefined"**，不等于 JavaScript undefined。面板 helper 清值时写 JS undefined；JSON 序列化会丢失该键，所以 Agent 清空协议应显式支持 unset/reset，不能靠传 undefined，也不能假设所有属性都允许 null。

自定义模式必须原子设置 defaultValueConfig + defaultValue。切换模式要清理不兼容的原值，复用 default-value-helpers.ts 的 applyDefaultValueModeChange / applyCustomTextDefault / applyCustomNumberDefault / applyCustomDateDefault / applyCustomTimeDefault。公式结构为：

~~~json
{
  "defaultValueConfig": "formula",
  "defaultValue": {
    "mode": "formula",
    "formulaName": "公式名称",
    "formulaContent": "表达式",
    "formulaContentShow": "显示表达式"
  }
}
~~~

公式 helper 还兼容历史数组/前缀形式，但 Agent 新写入应使用规范对象；表达式合法性、字段引用与公式服务能力要单独检查。当前通用属性适配器拒绝公式对象，尚未提供完整公式写入能力。

### 6.2 下拉默认值与选项

下拉面板没有独立 defaultValueSetter；通过选项 activeKey 选择默认项。复杂结构：

~~~json
{
  "options": {
    "dataSource": [
      { "primaryKey": "1", "value": "a", "label": "选项A", "activeKey": true, "color": null, "disabled": false },
      { "primaryKey": "2", "value": "b", "label": "选项B", "activeKey": false, "color": null, "disabled": false }
    ],
    "isColor": false,
    "nextValueSeed": 3
  },
  "defaultValue": "a",
  "enableColor": false
}
~~~

单选默认值 string，清空时 setter 派生 undefined；初始 meta 为 ""。多选默认值 string[]，清空为 []。两者都要同步 activeKey；单选最多一个 activeKey=true；默认项须启用。颜色要同步 options.isColor 与 enableColor，不能只改一个字段。primaryKey 与业务 value 是不同标识，不能把标签或列表序号替代业务值。options.relatedParentField 可包含 parentFieldName、parentFieldLabel、parentComponentId、relations[{parentOptionValue,parentOptionLabel,childOptionValues}]。单选选项还支持 associateDirectory；更新时必须保留已存在的关联目录/父子关系等数据。

面板会调用 checkFieldValueUsage 检查删除选项是否被引用。Agent 仍只允许通过受控 options 语义补丁修改已存在选项，不开放新增、删除或业务 value／身份修改；2026-12-07 起四类选项组件的该语义属性在保存或入库后不再受状态锁限制。不能通过原始 options 替换绕过引用与身份检查。

## 7. 日期/时间范围、关联字段的复合类型

### 7.1 可选星期（DatePicker）

~~~json
{ "disabledDays": { "enabled": true, "days": ["1", "2", "3", "4", "5"] } }
~~~

虽然字段名是 disabledDays，days 表示 **允许选择** 的星期：周日="0"，周一到周六="1"…"6"。关闭为 null。启用时面板默认选中全部七天；当前运行时 days=[] 会回退为不限制，不能解释为所有日期禁用。年/月格式不支持星期配置，格式联动会清空它。

### 7.2 最早/最晚时间

minTimeCondition 和 maxTimeCondition 独立使用 TimeConditionValue | null，关闭写 null：

~~~ts
type TimeConditionValue = {
  enabled: true;
  source: "dynamic" | "fixed" | "field";
  dynamicMode?: "current" | "before" | "after";
  dynamicUnit?: "day" | "week" | "month" | "quarter" | "year";
  dynamicAnchor?: "today" | "currentWeek" | "currentMonth" | "nextMonth" | "currentQuarter" | "currentYear";
  offsetValue?: number;
  fixedValue?: string;
  fieldName?: string;
};
~~~

- fixed：写当前 format 对应字符串；field：写其他同类字段的 name（非标题）；面板排除当前字段自身。
- 日期 dynamic/current：支持当天、当周、当月、下月、当季、当年；before/after 使用 offsetValue（面板 min=0）和 dynamicUnit。
- 当前日期运行时的 before/after 以 day/week/month/quarter/year=1/7/30/90/365 天近似换算，并非自然月/自然年偏移；不要让 Agent 文案承诺另一种语义。
- 时间面板 dynamic 仅提供 current（填写时）；不应因为类型兼容字段包含 before/after 就暴露给 Agent。
- source 切换时要替换不再适用的分支字段，而不是无条件深合并保留旧配置。字段引用存在性、同类限制、上下界关系应由专用验证器检查。

### 7.3 关联表单字段

~~~ts
type RelatedFieldValue = {
  relatedFormId?: string;
  relatedType?: "form" | "document" | "process" | "person" | "department";
  componentName?: string;
  relatedFieldId?: string;
};
~~~

该 Setter 同时更新目标 node.props.relatedField 和表单 props.relatedFields，并依赖来源组件及远程字段元数据。清空也要同步清理两处；不能把其视为普通对象合并。当前 Agent 简单适配器拒绝该对象，应保留为需要专用接入的能力。

## 8. 写入条件与统一执行规则

1. 组件/系统限制：确认 node.id 存在且组件类型匹配；当前 AI 拒绝系统字段及容器更新，不应绕过。
2. 布局/设备：上述布局三项 hideTitle/textAlign/labelPosition 在七类组件的 Grid 面板隐藏；移动端还有 size/readOnlyDisplay 等过滤。现有 Agent getPropertyFields 未传布局，因此暂未执行相同过滤。
3. 保存锁：saved=true 或 disabledName=true 时，数字 precision/numberType、日期/时间 format 禁改；已有字段 name 的任何真正改名始终被当前提案转换器拒绝。
4. 条件显隐：requiredMessage、计数器长度、自定义/公式默认值、金额大写位置、min/max、最多选择数等应基于最终候选状态验证，允许一个原子补丁中先启用模式再写依赖值。
5. access 联动：显示关闭会关闭其余三个状态；编辑关闭会清必填/禁止手工编辑；开启必填或禁止手工编辑会开启显示+编辑。不能只 spread required。
6. 数值、字符串长度、枚举、日期字符串和范围关系需要执行期验证；属性名白名单不能替代值校验。
7. 嵌套结构分别处理：access 用 applyAccessToggle；默认值用 paired helper；options 用保留身份/引用的选项执行器；日期范围按 source 规范化；relatedField 做跨节点/表单同步。没有一种通用深合并能覆盖全部语义。
8. 日期联动应只由真正触发的格式变更执行；普通描述修改不应意外覆盖自定义 placeholder。整批修改最后一次性写 store，形成一个撤销帧。

### 8.1 清空与恢复规则对照

以下区分面板现有行为与建议的 Agent 操作；建议尚未实现，不能直接作为当前动作载荷发送。

| 属性或组合 | 清空 / 恢复语义 | 需要保留的联动或限制 |
|---|---|---|
| placeholder、extra、customTitle、各提示文案 | 写入空字符串 `""` | customTitle 清空不等于关闭 enableCustomTitle；提示文案为空时运行时可能使用默认提示 |
| label | 不允许把必填标题清空 | 修改业务标题使用 props.label，不能改 node.title 代替 |
| name | 现有字段禁止清空或改名 | 新增字段由新增动作生成合法且唯一的名称 |
| enableCustomTitle | 关闭写 false | 关闭后隐藏自定义标题输入；是否删除历史文字需显式定义，不默认丢弃 |
| required、edit、display、disableManualEdit | 转为对应 access 键，调用 applyAccessToggle(false) | display/edit 关闭会派生关闭其他权限；不能只改普通 props |
| hideTitle | 取消隐藏写 false | 七类组件的该配置面板仅在 Flow 展示 |
| readOnlyDisplay | 恢复“显示输入框”写 false | 它是只读展示形式，不等于解除字段只读权限 |
| size | 恢复默认写 `"medium"` | 不能把控件内部的 `"middle"` 写入 Schema |
| extraType | 恢复初始值写 `"icon"` | Grid 的表单级设置可能覆盖字段配置 |
| textAlign、labelPosition | 删除字段局部键，恢复继承 | 写 `"left"` 是显式覆盖，不等于恢复继承 |
| 文本/数字/日期/时间默认值 | 写模式字符串 `"undefined"`，同时清理 defaultValue | 复用默认值 helper；不能只把内容写空或写 null |
| systemDate、systemTime 模式 | 写对应模式，同时清理静态 defaultValue | 动态默认值由运行时生成，不固化当前时间 |
| 下拉单选默认值 | 取消所有 activeKey，setter 派生 defaultValue=undefined | 初始 meta 的空字符串与 setter 的清空结果应按语义兼容 |
| 下拉多选默认值 | 取消所有 activeKey，defaultValue=[] | 保留选项身份和业务 value |
| showLimitHint | 关闭写 false | 运行时停止计数和相应输入长度限制；不要求删除 textMaxLength |
| textMaxLength、rows、step、precision、分钟/秒步长 | 恢复各自 meta 默认值，或按业务定义解除配置 | 不统一写 0/null；precision 保存后不可改 |
| Input.format | 取消格式校验写 `"none"` | 是否清理 formatMessage 需明确；不把历史值残留误判为启用 |
| DatePicker / TimePicker.format | 恢复组件初始格式也属于格式修改 | 保存锁仍适用；日期格式改变还会修改占位提示及星期配置 |
| minEnable、maxEnable、maxCountEnable | 关闭对应开关 | 停用阈值校验，不等于自动删除原阈值/提示文案 |
| disabledDays | 写 null | 不使用 days=[] 表达“所有日期禁用” |
| minTimeCondition、maxTimeCondition | 写 null | 切换 source 时按新分支重新规范化对象 |
| options | 按业务动作增删改选项，不能通用清空覆盖 | 检查引用、默认项、稳定身份、关联目录和父子关系；当前已保存字段不开放 AI 修改 |
| options.isColor 与 enableColor | 同步关闭为 false | 不必因此删除选项已有 color，避免丢失配置 |
| relatedField | 清除字段绑定并同步清理表单 relatedFields | 需要跨字段/表单的一致性更新 |

其他布尔功能（如 allowClear、showSearch、selectAll、supportReverseSelect、enableQuickCopy、enableLinkParser、showAmountInUppercase 等）写 false 表示关闭，不一定等于恢复其初始默认值。例如 SelectSingle.allowClear 初始 true、SelectMulti.supportReverseSelect 初始 true；“恢复默认”和“关闭功能”应使用不同语义。

## 9. 当前 Agent 链路已存在与缺口

| 项目 | 当前事实 | 接入前需要处理 |
|---|---|---|
| 能力上下文 | blank-canvas-context.json 给所有组件同一组 label/name/required/placeholder/options | 七类组件逐项提供语义属性定义，区分新增与修改；非选项组件不能声明 options；修改能力不能声明 name |
| 简单属性 | 实际 adaptComponentProps 按 defaultProps + propertyFields 建允许集合，有基本类型/部分枚举校验 | 与上下文能力声明保持一致，校验范围、长度和写入条件 |
| 模式默认值 | 未复用默认值 helper | 成对写模式和值，并定义清空操作；模式枚举由 helper 提供 |
| 数字默认值 | defaultProps.defaultValue=undefined，适配器用 typeof expected，导致 number 1 被拒绝 | 按组件语义校验 number，而不是按默认值 typeof 推断 |
| 权限 | required 同步了 access.required，但没有 applyAccessToggle；display/edit/disableManualEdit 被当普通属性 | 复用面板 access 映射和联动 |
| 日期联动 | 适配器 changedKey=null，执行全部联动 | 仅格式变化触发相应值联动，避免改 extra 也重置 placeholder |
| 下拉默认值 | 写 defaultValue 不同步 activeKey；options 适配保留旧 activeKey | 由一套执行器同时维护默认值与选项状态 |
| 下拉复杂数据 | convertOptions 只输出有限字段，未保留 relatedParentField / associateDirectory 等 | 复杂适配保留已有数据并进行引用检查 |
| 清空 | 简单值路径不接受 null/undefined | 明确 set/unset/reset，按属性语义执行 |
| revision/目标 | target 必须带 baseRevision，但 convertFormProposal 中目标和版本比较的 if 被注释 | 恢复/完成实际校验；不能把现状描述为已有完整并发保护 |
| 幂等/事务/撤销 | controller 有 proposalId+fingerprint 幂等、事务副本、单次 store 提交、unsaved 回执 | 属性修改复用现有事务入口；联动和复合对象仍需补齐 |
| 保存 | Agent 应用回执 unsaved=true | 应用不等于已持久化到服务；保存链路及保存后回读需要在实施时验证 |
| 逐属性勾选 | 当前 selectedClientRefs 仅允许纯新增；非新增必须整批执行，edits 仅允许改新增列表标题 | 截图的逐属性勾选需要新契约，不能复用新增勾选语义 |

## 10. 属性动作草稿契约

2026-11-23 的输出调整统一使用顶层 `actions`，以 `actionId` 作为勾选和依赖标识。属性修改保留 `form.apply_property_change` 的语义处理，`payload` 保存 nodeId、componentName、property、operation 及适用的新值，`preconditions.before` 保存修改前状态。默认值模式与内容、选项默认项、access 联动属于一项完整语义操作，不能拆成会产生无效组合的任意叶子键。

子 Agent 仅输出 `{ form_proposal: proposal }`，整表推荐使用 `shared.form-create-confirm`，局部操作使用 `shared.form-change-confirm`；确认卡的 presentation 只含 kind 和 title，不复制 fields/changes/items 或 result.actions。用户编辑并选择后提交唯一最终动作草稿，不附旧载荷及 edits，也不维护旧输出双格式解析。“换一换”需要最新快照和 revision。宿主必须重新检查目标、版本、before、能力、依赖、锁定及最终候选状态，再原子应用；本次不修改设计器宿主，其接入仍需同步完成。第 9 节记录原核验时的宿主事实，不表示缺口已修复。完整契约见[三端接入说明](./ai-chat-property-edit-integration.md)。

现有更新动作载荷示例（只展示已有动作外形，不表示缺口已经修复）：

~~~json
{
  "actionId": "action_update_placeholder",
  "action": "form.update_component",
  "payload": {
    "fieldId": "fld_input_example",
    "changes": { "placeholder": "请输入申请说明" }
  }
}
~~~

## 11. 完整单行文本 Schema 示例

下面是当前模型的完整示例，不是线上用户数据。它展示标题、数据库标识、描述、默认值、权限与布局的组合。字段布局为 top，表单布局为 left，用以说明字段可覆盖表单配置。required 同步用于兼容，access 仍为权威状态。

~~~json
{
  "schemaVersion": "1.1.0",
  "id": "form_property_example",
  "props": {
    "description": "",
    "columns": 2,
    "labelPosition": "left",
    "labelWidth": 80,
    "textAlign": "left",
    "rowHeight": "16px"
  },
  "layoutMode": "flow",
  "fields": [
    {
      "id": "fld_input_example",
      "componentName": "Input",
      "componentCategory": "field",
      "title": "单行文本",
      "props": {
        "label": "申请说明",
        "required": true,
        "placeholder": "请输入申请说明",
        "defaultValueConfig": "custom",
        "defaultValue": "1",
        "allowClear": false,
        "showLimitHint": false,
        "textMaxLength": 200,
        "enableQuickCopy": false,
        "enableLinkParser": false,
        "format": "none",
        "isUnique": false,
        "enableCustomTitle": false,
        "customTitle": "",
        "name": "application_note",
        "extra": "请填写申请原因",
        "extraType": "text",
        "hideTitle": false,
        "readOnlyDisplay": false,
        "size": "large",
        "identifiers": {
          "name": "application_note"
        },
        "access": {
          "visible": true,
          "editable": true,
          "required": true,
          "forbidManualInput": false
        },
        "textAlign": "left",
        "labelPosition": "top"
      }
    }
  ]
}
~~~

## 12. 核验与证据入口

### 12.1 十项源码行为核验

此前已直接执行当前源码的元数据组合、默认值 helper、属性适配器、日期联动和 access 解析，以下十项观察均由断言确认。这里的“确认”表示复现当前行为，不表示功能已满足接入要求。

| 序号 | 输入或场景 | 已确认的当前结果 | 对 Agent 接入的影响 |
|---|---|---|---|
| 1 | NumberPicker 设置 `defaultValueConfig="custom"`、`defaultValue=1` | 当前通用适配器拒绝，报复杂默认值需要专用适配器 | 必须按数字语义校验，不能按初始值 undefined 推断类型 |
| 2 | Input.TextArea 设置 `rows=99` | 当前适配器接受，未执行面板 max=10 | 属性协议须补充范围校验 |
| 3 | Input 设置未知 `defaultValueConfig` 模式 | 当前适配器接受未知字符串 | 模式枚举须从默认值 helper 提供并在执行时检查 |
| 4 | Input 设置 `display=false` | 只写普通属性，`access.visible` 仍为 true | 应映射到 access.visible 并调用权限联动 |
| 5 | 原 access.visible/editable 均为 false，设置 `required=true` | access.required 变为 true，但 visible/editable 仍为 false | 与面板行为不同；须复用 applyAccessToggle |
| 6 | SelectSingle 设置 `defaultValue="2"` | defaultValue 改变，但选项 activeKey 没有同步 | 默认值与选项默认项应成组更新 |
| 7 | DatePicker 已有自定义 placeholder，仅修改 extra | 全量联动将 placeholder 重置为当前日期格式提示 | 应只在实际格式变更时执行格式派生更新 |
| 8 | 已保存 NumberPicker 修改 precision | 当前适配器拒绝 | 保留已保存字段的受保护属性限制 |
| 9 | 默认值模式切换为“无” | helper 写入字符串 `defaultValueConfig="undefined"` 和 JS `defaultValue=undefined` | JSON 协议须显式表达清值，不能依赖 undefined 序列化 |
| 10 | 调用文本自定义默认值 helper，输入字符串“1” | 同时写入 `defaultValueConfig="custom"`、`defaultValue="1"` | Agent 应复用成组写入语义 |

另已执行 validateSchema 对第 11 节完整示例做结构校验，并核验七类元数据来源与本报告全部源码链接存在。结构校验不替代逐属性业务校验。此次未修改项目代码，因此未运行全量 typecheck/build；未验证远程保存回读、真实公式服务、唯一性接口或浏览器交互，也未声称这些能力已接通。

本节记录整理时取得的核验结果；后续源码变化后，应重新执行相关核验再据此判断支持状态。

### 12.2 源码证据入口

| 证据 | 入口 |
|---|---|
| 公共属性、默认值、校验字段 | [sharedProperties.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/property-panel/sharedProperties.ts) |
| 面板保存锁、条件过滤与更新入口 | [PropertyPanel.tsx](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/property-panel/PropertyPanel.tsx) |
| 属性分组和布局可见性 | [propertyFields.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/registry/propertyFields.ts) / [gridLayoutPropertyRules.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/property-panel/gridLayoutPropertyRules.ts) |
| 默认值成组写入 | [default-value-helpers.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/setters/default-value-helpers.ts) |
| 权限解析与联动 | [access.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-schema/src/access.ts) |
| 字段布局继承、尺寸映射 | [fieldLayout.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-renderer/src/fieldLayout.ts) |
| 复杂选项编辑与默认项派生 | [custom-complex-option-setter.tsx](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/setters/custom-complex-option-setter.tsx) |
| 日期星期与边界 Setter | [custom-date-check-group-setter.tsx](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/setters/custom-date-check-group-setter.tsx) / [custom-time-condition-setter.tsx](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/setters/custom-time-condition-setter.tsx) |
| 关联字段双向维护 | [custom-related-fields-setter.tsx](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/configs/setters/custom-related-fields-setter.tsx) |
| 数字比例语义 | [number-picker-display.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-renderer/src/fields/shared/number-picker-display.ts) |
| 数字/多选等运行时校验 | [validators.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-renderer/src/validators.ts) |
| 能力声明 | [blank-canvas-context.json](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/left-panel/ai/blank-canvas-context.json) / [AgentChatPanel.tsx](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/left-panel/ai/AgentChatPanel.tsx) |
| Agent 属性适配与限制 | [component-prop-adapters.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/left-panel/ai/component-prop-adapters.ts) |
| 提案解析、修改执行、被注释的目标/版本检查 | [form-proposal-adapter.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/left-panel/ai/form-proposal-adapter.ts) |
| 宿主幂等与原子提交 | [use-form-proposal.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/left-panel/ai/use-form-proposal.ts) |
| 当前提案类型 | [form-proposal-types.ts](/Users/demo_user/Desktop/work/form-refactor/ts-ui-ai-form-frontend-refactor/packages/form-designer/src/modules/left-panel/ai/form-proposal-types.ts) |

既有 docs/input-default-value-chain.md 描述了旧宿主结构，不能替代这次以当前 meta 与 setter 为依据的清单。没有改动该文档。

## 2026-12-01 多行文本公共属性宿主补齐

经用户明确授权，本次在指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前 `dev-1.6.1` 分支直改，基线 `526cbf6acc43051bbc8c20053f94851eb2f36593`。真实 `property-engine-catalog.ts` 将 enableCustomTitle/customTitle/readOnlyDisplay 从 Input 专有分支移入两类文本共用的 textProperties；不登记到其他五类宿主组件。公共面板、类型、默认、处理器和最终条件均沿用已核验实现；三项通过 context 自动获得实际目录、节点授权与 stored/resolvedValue。

公共属性补齐时本地26条语义、真实目录从20增至23；随后用户明确24项面板清单，本地移除独立 showLimitHint/textMaxLength 与 relatedField 后为23条，与真实目录对应。计数器继续走复合 textLengthLimit；数据库字段名称保留新增命名，已有身份保护不变，不能借额外授权开放内部样式。下方2026-11-30的目录缺口和数量保留为当日历史，不能继续用来判断本次多行文本当前范围；NumberPicker、TimePicker、DatePicker 的三项缺口不因本次消失。

真实 context→Python→19动作确认草稿→测试 Store 预览/最终复验/原子应用/幂等/撤销通过，保存快照不变；宿主聚焦160项、Agent相关88项、设计器类型检查和构建通过。原登记修复未修改聊天消费端或 Renderer；后续24项面板范围收口已同步 ai-chat 中文投影与 Agent 运行时限制，范围见[中文确认说明](./ai-chat-property-edit-integration.md#2026-12-01-inputtextarea-面板范围与中文确认)。未验收实际模型、线上部署或用户表单。详情见[接入说明](./ai-chat-property-edit-integration.md#2026-12-01-inputtextarea-公共属性宿主接入)。

## 2026-12-01 数字面板范围与确认展示补充

用户确认 NumberPicker 仅覆盖25项面板配置及其子配置，完整清单见[数字规则](../specialized-agent-package/specs/components/number.md#当前面板范围2026-12-01)。保留32条现有本地语义，新增显式公共子集和原始基础键边界；高级数字配置不能借宿主 raw writableProps 绕行。自定义标题、文字、只读显示的宿主缺口、关联字段／公式暂缓、已有 name 保护及保存锁不变，本轮没有新增真实宿主授权。ai-chat 已补齐八项数字属性中文名、类型和大写位置选项及默认值／范围摘要，需消费更新构建；历史32／22数量不作为当前线上部署证明。

## 2026-11-30 三组件全量转换复核

本次来源是用户指定的 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend`，提交 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49` 的当前磁盘源码；核验开始时已有 `packages/form-designer/package.json` 修改，未改动外部项目。上面的 2026-11-18 数量、绝对路径和验证结果保留为历史，不作为本次全量或部署证据。

### 公共来源对账

三个组件均展开 `sharedProperties.ts` 的基础 6 项、校验 2 项、布局 8 项，共 **16 个公共面板键／组件，48 个组件＋公共键**。此数不含组件专有项、重复 defaultValue setter、运行时兼容键和派生内部状态；下表 16 项均有处置，不从 Agent 已登记规则反推来源全集。

| 来源键／面板名 | Agent 目标与处置 | 条件及外部差异 |
| --- | --- | --- |
| label／字段标题 | `label`，已有并复核；最多 50 字符，不能空白 | 不改数据库字段名；真实目录按组件默认标题重置 |
| enableCustomTitle／自定义标题 | 同名，默认 false，关闭保留文字 | 本地规则完成；这三个组件的真实属性目录尚未登记 |
| customTitle／自定义标题文字 | 同名，默认空串，最多 50 字符 | 依赖最终开关；真实目录同上 |
| name／数据库字段名称 | 受保护身份；新增沿既有命名规则，已有禁改 | 有意排除普通属性修改，不伪装为待补标量 |
| extra／描述信息 | `description`，默认空串，最多 200 字符 | 保留原 stored，不读取或泄露当前值来回答知识 |
| extraType／描述显示方式 | `descriptionDisplay`，问号 icon／平铺 text | 默认 icon；2026-12-07 取消因表单级配置、保存或入库而限制局部配置的 Agent 规则；读取仍区分 stored 与实际有效来源，不要求先改全局，不改变宿主展示优先级 |
| required／必填 | `required`，access.required 权威，兼容 required 同步 | 开启同时开启显示和编辑 |
| requiredMessage／提示内容（父级：必填） | `requiredMessage`，展示“提示内容（必填）”，保留旧别名 | 真实目录最多 200 字符、默认空串；非空需必填，clear/reset 清空不要求必填 |
| edit／编辑 | `edit` → access.editable | 开启同步显示，关闭必填和禁止手工编辑；不是任意 disabled |
| display／显示 | `display` → access.visible | 关闭同步关闭其余权限 |
| disableManualEdit／禁止手工编辑 | 同名 → access.forbidManualInput | 开启同步显示和编辑；不替代未注册的禁用需求 |
| hideTitle／隐藏标题 | `titleHidden`，默认 false | Flow；Grid 标题由单元格入口承载 |
| readOnlyDisplay／只读显示 | 同名，默认 false；显示输入框=false／显示文本=true | 本地规则完成；三个组件真实属性目录未登记；移动权限壳不保证同义消费 |
| textAlign／文字对齐方式 | `titleAlign`，左对齐 left／右对齐 right | 字段标题对齐，unset/reset 继承表单；Grid 面板隐藏 |
| labelPosition／字段标题位置 | `titlePosition`，上下 top／左右 left | unset/reset 继承表单；Grid 面板隐藏 |
| size／组件尺寸 | `size`，默认 medium／大 large／小 small | PC 控件 medium→middle；移动面板和运行时适用性见对应组件规范 |

共同依据（路径相对本次设计器根目录）：`packages/form-designer/src/modules/property-panel/sharedProperties.ts` 的 BASE_PROPERTY_FIELDS、LAYOUT_PROPERTY_FIELDS、buildValidationFields；`packages/form-designer/src/registry/propertyFields.ts` 的 normalizePropertyGroups；`gridLayoutPropertyRules.ts`；`packages/form-schema/src/access.ts` 的 resolveFieldAccess/applyAccessToggle；`packages/form-schema/src/field-title.ts` 的 resolveFieldTitle/applyFormTitleAffixesToProps；`packages/form-renderer/src/fieldLayout.ts`；`packages/mobile-renderer/src/fields.tsx`、`fieldAccess.ts`、`MobileGridRenderer.tsx`；真实 `property-engine-catalog.ts` 和 `property-engine.ts`。

公共运行时／隐藏配置另外交代：`access` 四项通过权限 helper 成组处理，不开放任意对象；兼容 `required` 不作为第二权威态。`id/identifiers/name/disabledName` 是身份和保存元数据；`__titlePrefix/__titleSuffix` 是表单标题装饰的渲染副本，`labelWidth` 属表单／布局继承，Grid 的 `align/style` 和 `__hideLabel/__canvasLayoutMode/__printTemplatePreview` 属单元格样式或内部呈现输入。这些不作为三组件普通属性写入，保留原快照。动态 `value/onChange` 和运行时 `disabled/readOnly/readonly` 不因此变成面板可写项。

四种模式分别核验：PC Flow 有共享面板、编辑与查看消费者，但写入仍需真实目录；PC Grid 有独立标题／内容格，隐藏三个 Flow 标题布局项；移动 Flow 由公共字段壳和组件 meta 分派，权限及交互有适配；移动 Grid 使用独立 Grid Renderer／标题格，不能以 Flow 投影拒绝 Grid 推断没有渲染能力。Agent 的语义修改、当前值查询、复制和撤销仍仅 PC Flow；知识说明可独立解释规则，不授权其他模式操作。

本地 `form.field.define` 保留七槽位，专有默认值、行数、数值范围、格式、步长及布局属性不在新增 IR 中；这条缺口保留在[待办](../component-property-backlog.md)，不能把已有属性可改或原始动作目录放行当成新增全量可表达。原始动作的既有可写键校验浅于语义处理器，本次不将其宣传为绕行通道。查询／复制依赖真实读取策略，撤销引用真实事务；本次没有外部应用、安装、真实模型调用或部署证据。

### 专有来源与完成对账

| 组件 | 面板唯一键（含公共16项） | 条件 setter 行数 | 额外来源口径 | 来源记录处理／未处理 | Agent 语义／真实目录 |
| --- | --- | --- | --- | --- | --- |
| 多行文本 Input.TextArea | 27 | 28 | 49 个运行时／隐藏键、子路径及参数，按12类证据归组 | 77／0 | 26／20 |
| 数字 NumberPicker | 33 | 34 | 12 组运行时／隐藏项 | 46／0 | 32／22 |
| 时间 TimePicker | 26 | 27 | 3 个独立时间运行时键、6 个动态 setter 子项、8 组相关运行时／身份项 | 44／0 | 25／20 |

面板合计 **86 个组件＋唯一键，89 条条件 setter 行**；3 条重复来自各组件默认值的 custom/formula 条件入口，不能删除重复后漏掉公式暂缓分支。来源记录的“键／组／条件入口”口径分别列出，不能把 77／46／44 当作各组件可写属性数；已处理包含已有复核、本地补齐、接口暂缓、身份／内部状态排除和外部未接入。当前没有影响来源全集的待核验项，也没有本次应做却未完成的本地规则项；接口暂缓及外部应用限制单独保留。

时间 `hourStep` 依据默认模板与 PC／移动消费者登记有界规则，真实目录无授权；历史 `timeFormat/hasClear` 只作兼容来源，前者遮蔽格式时明确澄清，后者的实际有效值须真实 resolvedProperties，均不升格为独立可写键。数字 `functionFormula/monitoredFields/monitoredType` 等隐藏入口按源码归组记录，未因此开放接口配置。多行文本的运行时／隐藏项包含权限、validation 子路径、渲染参数及内部样式，不是49个额外面板属性。

本次收尾同时补齐复合属性的处理器前置检查：clear/reset 跳过 set 值校验时，仍须真实 handlerId 和有界 schema；缺项不交付动作。文本默认值对同批计数器／长度配置的依赖同时接入 Input 与 TextArea，缺选依赖阻止提交；不增加循环依赖，不用生成时校验替代最终宿主复验。

专有来源、默认值模式、接口暂缓项、条件／副作用与独立来源测试分别见[文本](../specialized-agent-package/specs/components/text.md)、[数字](../specialized-agent-package/specs/components/number.md)、[时间](../specialized-agent-package/specs/components/temporal.md)。共享公开入口回归在 `tests/test_shared_component_conversion.py`：面板名称及选项、默认、权限联动／冲突、提示的空与非空条件、描述继承、身份保护、目录缺项和四模式拒绝；实际 handler 的模拟模型输入、知识与属性编译分别验证。模拟平台流水线只证明模型可见输入与受控 IR 编排，不能宣称真实自然语言识别验收通过。

本次最终执行 `python3 -B -m unittest discover -s specialized-agent-package/tests -q`，**341 项通过**；其中多行文本独立15项、数字独立16项、时间独立18项、公共转换12项，其他既有回归涵盖共用规则引用者与动作／事件／导入。打包源码收集检查覆盖本次所有规则模块；未生成 ZIP、升级版本、安装或部署。外部设计器未修改、未运行其构建；第三方指南及用户 `canvas.json/aa.json` 未改。


## 2026-12-02 单选框宿主授权更新

2026-11-30 以下四选项来源记录保留为历史证据。经用户授权，指定设计器于2026-12-02从 `dev-1.6.1` / `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b` 本地接入 Radio.Group 的 Flow 创建，以及20条非暂缓 PC Flow 语义（公共15条＋排列方向／自定义选项／默认值／颜色／关联父字段）。本地 Agent 仍登记21条，区别是 relatedField 仅作暂缓说明，不进入宿主可写目录。此单选框先行接入不自动授权其他组件；同日后续批量接入已凭真实目录及存储证据另行补齐复选框和两类下拉，当前四组件语义／操作分别20／47、21／49、23／54、25／59。

真实目录和节点策略、选项身份保留、颜色／父关系专用处理器、保存锁、默认项依赖、最终草稿与原子事务证据见[接入记录](./ai-chat-property-edit-integration.md#2026-12-02-radiogroup-宿主授权接入)。新增不扩大七槽位，高级已有属性仍限 PC Flow；不通过原始 options 替换绕过安全语义，删除引用父字段拒绝。宿主8组221项（新增单选框10项）及Agent57项回归通过。没有改动 Agent 运行时、manifest、ZIP、ai-chat 或线上表单，未安装或部署。宿主完整类型检查／构建仍受既有聊天包 loading 子入口缺失阻断，不能宣称可发布构建已完成。

## 2026-11-30 四选项组件全量转换复核

继续依据同一指定设计器目录与当前磁盘源码（提交 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`），全量转换单选框、复选框、下拉单选、下拉复选。外部项目仍只保留原有 `packages/form-designer/package.json` 修改；未写入、构建、调用接口、应用或保存。本文前述七类历史范围和三组件审计记录保留，不用历史计数代替本批来源全集。

### 来源对账与实际处置

| 真实组件名 | 面板唯一键（含公共16项） | 动态 setter／额外来源口径 | 来源记录已处理／未处理 | 本地语义数（含静态父关系） | 真实宿主目录 |
| --- | --- | --- | --- | --- | --- |
| 单选框 Radio.Group | 19 | 公共16＋专有3；动态子项及9组运行时／隐藏来源另列 | 41／0 | 21 | **历史（2026-11-30）未接入；当前见上方2026-12-02记录：Radio create＋20条非暂缓属性已接入** |
| 复选框 CheckboxGroup | 20 | 公共16＋专有4；动态子项及9组运行时／隐藏来源另列 | 42／0 | 22 | 2026-11-30未接入；2026-12-02批量接入后create＋21条非暂缓语义／49条操作已验证 |
| 下拉单选 SelectSingle | 22 | 公共16＋专有6；8组动态 setter、12组运行时／隐藏来源 | 42／0 | 24 | 2026-12-02当前create＋23条非暂缓语义／54条操作已验证，含颜色、静态父关系与适用公共项 |
| 下拉复选 SelectMulti | 26 | 公共16＋专有7＋数量限制的3个条件键；7组动态 setter、13组运行时／隐藏来源 | 46／0 | 29 | 2026-12-02当前create＋25条非暂缓语义／59条操作已验证；独立数量叶子仅由selectionLimit复合语义表达 |

合计 **87 个组件＋面板唯一键、171 条来源记录**。本批各 meta 面板键无上一批默认值公式双 setter 的重复；动态 setter 的颜色、默认项、关联目录、父字段关系等另计，不能只取面板键就宣称全部。记录“已处理”包括来源核验、本地规则、身份／内部状态有意排除、接口暂缓和外部未接入，不表示171项都可写。来源全集从真实 meta、normalizePropertyGroups、sharedProperties、setter、运行时、移动注册／投影和真实 AI 目录展开，没有从本地 property_names 倒推。

四组件均复用上节公共16项的实际来源与身份、权限、描述继承规则。单／复选框的专有为“自定义选项”“排列方式”，复选框另有“反选”；没有凭下拉经验添加搜索、占位提示、数量上限或卡片样式。排列横向 horizontal／纵向 vertical，反选默认 true，历史别名遮蔽时按实际消费者限制处理。下拉专有名、默认、宽度／搜索、全选／反选、选择数量及条件“提示内容”见[下拉规范](../specialized-agent-package/specs/components/dropdown.md)。meta 的 options 标签为空白，实际 setter 标题为“自定义选项”，`选项`／`选项文字`只作识别别名；面板父级名不能由目录别名第一项猜测。

来源入口（均相对指定设计器根）：`packages/form-designer/src/configs/component-metas/basic/{radio-group,checkbox-group,select-single,select-multi}.meta.ts`；`configs/setters/custom-complex-option-setter.tsx` 及 `custom-complex-option-utils.ts`；`registry/propertyFields.ts`；`modules/property-panel/sharedProperties.ts` 与 `gridLayoutPropertyRules.ts`；`modules/left-panel/ai/designer-capabilities.ts`、`property-engine-catalog.ts`、`property-engine.ts`；`packages/form-renderer/src/fields/{RadioGroupField,CheckboxGroupField,SelectSingleField,SelectMultiField}.tsx` 及 optionUtils／related-parent-field／共享标签；`packages/mobile-renderer/src/{fields,projection,fieldAccess,MobileGridRenderer}.tsx/ts` 和各组件 meta；移动预览独立 Grid 入口。逐项源码锚点、类型／默认、四模式和排除／暂缓记录在会话来源审计，稳定业务规则见[选项族](../specialized-agent-package/specs/components/choice.md)、[单／复选框](../specialized-agent-package/specs/components/choice-groups.md)与[下拉](../specialized-agent-package/specs/components/dropdown.md)。

### 共享选项、默认项与父关系

真实下拉 `option-patches.v1` 的 `options` 是非空补丁数组，每项引用已有 primaryKey，仅可改 label／disabled／color；并非整份 dataSource 对象。本地补齐该结构及原快照形态保留：before 为真实完整存储态，唯一目标新值仍只在 payload.value。补丁不增删、改 value、重排或改关联，保留未知字段和 nextValueSeed。完整对象仅在宿主额外明确 schema／handler 时接受，仍拒绝身份、关系与未知数据丢失。相同补丁无实际变化返回 no_change；默认项与显式停用的矛盾整批拒绝。旧通用 form.update_component_options 的检查浅于此语义处理器，不能当作已完成删除／引用检查。

单选默认值接受真实业务字符串及空串无默认，多选为唯一字符串数组；按真实 handler 同步 activeKey 并自动启用默认项，已有 defaultValueConfig 同步 custom／undefined。多选默认项不能超过最终数量上限，显示清空、重置和 null 的区别见组件规范。默认项依赖同批选项修改，缺选依赖明确阻止；copy／query 仍分别要求来源与目标真实读取授权，不能继承 fixture 的扩展 operations。

颜色是“自定义选项”中的子配置。本地成组语义同步 options.isColor、enableColor、activeKey 对应默认值／模式，关闭清空各项色值；开启缺色时澄清，不自动生成随机数据。2026-11-30真实下拉仅支持单项 color 补丁，当时缺独立颜色开关 handler；2026-12-02四选项组件均已补齐颜色开关处理器及操作存储证据。历史数组到复杂颜色对象迁移仍未开放。2026-12-07 起颜色与另外两项语义配置不再受字段 saved／入库状态锁限制；schema、handler、节点显式锁与最终候选仍分别校验。同日指定设计器联修将旧 lockAfterSave 从真实目录移除，避免保存态再次投影为 lockedProperties，并同步正式导出的执行集合与四模式 profile；见三端接入说明的联修记录。

“关联父字段”从当前 Schema 收集同表单字段和选项，**无需远程接口，不属于接口暂缓项**。本地独立 relatedParentField 语义维护 options 内的真实父组件、父字段名、父选项与子选项关系，保留外层未知配置；按当前 Schema 复验身份、真实业务值、目标范围与循环，清空／重置原子解除关系；依赖另一节点先解关系才能安全建立的新关系保守拒绝，避免勾选子集成环。它仍需专用有界 schema／宿主 handler；2026-11-30真实目录未开放的缺口已于2026-12-02为四组件补齐并验证 set/clear/reset，不能用普通 options 补丁手填关系绕行，query/copy不随写入授权开放。“选择关联表单字段”和单选选项的“关联知识库目录”配置本身需要接口，继续按约定暂缓；隐藏公式／监控保持说明和待办，不虚构额外可写键。

### 模式、公开路径与外部限制

PC Flow 的面板、编辑与查看有真实消费者；PC Grid 使用独立标题／内容格，三个 Flow 标题布局项隐藏。移动 Flow 有各组件注册、投影和字段分发；移动 Grid 有独立 Renderer 与预览入口，旧映射文档的“不支持 Grid”不能代替当前源码。移动与 PC 的默认回退、颜色标签、尺寸／只读显示消费和数量限制校验有差异，详见各组件规范；能渲染不授予 Agent 操作能力。语义修改／查询／复制／撤销仍仅 PC Flow，字段与原始动作仅单层 Flow，知识说明无需当前值读取授权。

**历史（2026-11-30转换时）**：当时新登记 Radio.Group 的生成、选项目录、澄清候选、原始动作组件范围和属性路径，CheckboxGroup 补属性路径；当时为十种基础字段、九类属性规则，真实宿主仅原七类，单／复选框缺目录，两下拉缺部分公共项、颜色与父关系。**当前（2026-12-02批量接入后）**：上述四组件缺口均已补齐，四类共89条非暂缓语义／209条操作通过；仍以每轮真实目录为准，不合成授权。模型元数据补标准名只作用于本轮已有目录项；确认卡仍从真实目录投影，不能用模型副本修名冒充消费端同步。

历史七槽位创建限制已由2026-12-02受控 props 扩展更新，逐组件键见[创建矩阵](../specialized-agent-package/specs/components/README.md#2026-12-02-受控创建矩阵)：复选框新增可表达排列和反选，四组件默认项、颜色及父关系仍不开放为新增 props，不能绕行后补修改本批新节点。当前值 query、copy、撤销和统一混合变更沿既有授权与协议；当前已有真实context→Python→宿主原子应用的测试证据，未代表真实模型调用、确认卡完整UI、安装或部署验收。具体后续缺口维护在[属性待办](../component-property-backlog.md)，不能把本地完整转换等同端到端全部可写。

本批最终执行 `python3 -B -m unittest discover -s specialized-agent-package/tests -q`，**394 项全部通过**。其中单／复选框15项、下拉12项、共享选项及类型澄清13项、静态父关系13项；覆盖公开编译、模型元数据、知识说明、生成和模式门禁、身份保留、保存锁、读／复制授权、clear/reset/unset 差异、同批依赖及跨节点勾选子集成环拒绝。49个插件源码／规范文件通过收集、AST／JSON、相对导入与内存归档完整性检查；133项当前文档文件链接有效，保留26项历史外部绝对链接，新增无缺失。差异空白检查通过，未生成 ZIP、升级版本、提交、推送、安装或部署；外部设计器及只读第三方指南、用户 canvas.json／aa.json 未改。
