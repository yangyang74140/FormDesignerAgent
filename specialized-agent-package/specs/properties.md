# 属性规则与宿主授权

本规范维护三十七类已登记组件的属性语义，完整范围见[组件目录](./components/README.md)，并统一使用顶层 actions 草稿。修改确认的 presentation 仅含 kind/title；局部操作使用 `shared.form-change-confirm`，整表推荐处理同名后即使只剩属性修改也使用 `shared.form-create-confirm`；没有属性 items、after 或第二份目标新值。2026-11-23 用户指定的本地设计器已接入 PC Flow 既有处理器的最终草稿复验与执行，未实现能力仍不得开放；这不表示已部署。 本地组件定义只代表 Agent 理解和校验范围，宿主每轮声明才决定实际能力；未核验的组件或属性不自行补充。2026-12-01 多行文本按用户24项面板清单收口，数据库字段名称保留新增命名、已有身份禁改，其余23条语义；计数器仅复合 textLengthLimit，独立 showLimitHint/textMaxLength 不开放。relatedField 曾按该清单排除，本轮用户明确单独恢复，见下节，其他收口不变；宿主额外授权不自动扩大本地范围。详见[多行文本清单](./components/text.md#多行文本字段配置)。

## 选择关联表单字段

参照 Input 已跑通的两轮原生“问题澄清”，用户明确恢复真实 meta 含 `relatedField` 的22类：**Input、Input.TextArea、NumberPicker、DatePicker、TimePicker、RangePicker、SelectSingle、SelectMulti、Radio.Group、CheckboxGroup、CascaderSelect、AreaCascader、Upload、ImageUpload、Rating、Switch、CustomProgress、PersonSelect、DepartmentSelect、AssociateForm、AssociateDocument、AssociateProcess**。本次多行文本恢复仅此一项，不扩大独立计数器叶子、样式或公式。

- 同名组件文件通过 `RELATED_FIELD_COMPONENT` 显式选择共享规则，`_shared/related_field.py` 负责同一语义处理，不在编排器堆各组件分支。**仅 PC Flow 已有顶层字段 set／改绑、clear**；不开放新增关联、copy/reset/unset。无真实面板项的 RichText、Calculate、SerialNo、CustomDatasourceCascader、CorrespondenceUnit 等不开放。
- 第一轮按完整最新画布选择五类真实来源，排除自身、CustomSubForm 子树与系统来源；整树 id 和非空 name 去空白后须唯一。第二轮读取固定 getType 接口并选择真实字段。`type` 与动作内两处 `componentName` 都是目标的原始 Schema 名，例如 `Radio.Group`，不得转别名或串用 Input 目录。完整值结构见[动作契约](./actions.md#已有单行文本关联字段)。
- 私有可信目录仅含 `{id,label,fieldType?,dataFormId?}`。`fieldType=raw.fieldType ?? raw.type`，仅非空字符串或有限数字字符串化；布尔、对象、数组省略，非法非nullish不回退type。`dataFormId` 缺失/null省略，非空字符串保留原串（trim只验非空）且最多200字符，或安全整数转字符串；其他值整份目录拒绝。这些字段不扩展最终动作value。
- 根映射 `componentType=目标原始类型`。AssociateForm **目标**合并 `{...props.associateForm,...props.associateProcess,...props}` 后，按 `formId ?? id ?? dataFormId ?? bindFormId` 选择目标ID，合法值字符串化并trim；明确非字符串／非安全整数拒绝。没有有效非空目标ID时，各目标均可在所选目录项 `fieldType=AssociateForm` 时回退其真实 `dataFormId` 原串。两者都没有就不写 `bindFormId`，来源 `relatedFormId` 不代替目标绑定ID。
- 入库状态本身不锁此配置，但真实属性及操作授权、显式节点／属性锁、before、revision、引用、旧绑定歧义与循环、完整候选均继续校验。Agent 只建议配置，不在配置阶段回填字段值；文本拼接、数值／单选取首项、多选／上传／区间保留数组、引用类按single/multiple适配仍归运行时处理。
- 最终一条原属性动作，宿主 Apply 独立重读目录、复验并原子双写节点与根 `relatedFields`，改绑／解除只清理当前目标，保留无关及兼容数据。用户确认、一步撤销和独立保存不变；ai-chat 沿既有通用差异投影，无需每组件复制。认证不进入模型、检查点或提案，本地代码与回归不代表平台网络、真实模型或部署验收。

来源为指定设计器 `configs/component-metas/basic/*.meta.ts`、`advanced/*.meta.ts`（Rating／Switch／AssociateProcess经共享属性组合）、`custom-related-fields-setter.tsx` 的 `getRelatedFieldTypeList(type:targetInfo.componentName)`／`buildRelatedInfo`，及共享 related-field handler；正式执行定义和四模式profile须从实际设计器导出再同步，不手写能力或指纹。

## 批量接入的双授权边界（2026-12-02）

用户明确选择批量打通33类组件的创建及已有属性配置。已有属性继续使用本文件的语义规则与 `properties`、operations、handler、节点策略授权；创建独立读取 `create.writableProps`，不得由属性规则或测试fixture补成宿主能力。新增静态配置与已有节点属性配置不是同一个值通道：创建必须通过本地有界创建规则，已有节点仍用 `form.property.change`；禁止后补修改本批clientRef绕过创建限制。

33类已有本地语义共673条，包含公共复用、复合语义及暂缓知识，不等于673项均可写。除上节用户明确恢复的已有字段 relatedField 外，其他接口依赖来源／函数、远程人员部门目录、文件选择与监控配置继续按约定暂缓；静态开关、文字、数值及本表引用不得仅因运行时依赖接口被误拒。原 Input、Input.TextArea、NumberPicker 收口不变，Grid／mobile属性操作、系统节点只读、保存锁、revision、before、依赖和整批候选校验不因本轮批量接入放宽。逐类创建与宿主验证现状见[组件目录](./components/README.md)，历史“未接入”记录须按其核验日期理解，不用旧计数推断当前可写目录。

2026-12-17 补充：多个已有字段统一设置“必填”时，Agent 对每个目标独立检查本地组件规则、宿主操作授权及节点策略。缺少必填支持、被锁定或未获本轮授权的目标跳过，并在最终摘要和诊断中说明；其他符合条件的字段继续生成同一 actions 草稿。此规则不改变宿主权限，也不适用于其他属性、单字段修改或全局合同错误；最终草稿仍须由宿主逐项复验。

## 规则的组织方式

组件规则按公共定义、实际复用的族定义和具体组件定义组合。每个组件在 `form_generation/components/definitions/` 下有同名属性文件，例如 `NumberPicker.py`；`Input.TextArea` 映射为 `InputTextArea.py`。运行时注册表提供单个组件的完整属性定义；编译器无需维护一份汇总各组件的巨型属性字典。值校验、默认值和清空、预览联动应使用同一条规则链。

2026-12-03 新增字段的 `form.field.define.properties` 复用该组件规则链，但通过独立 `create.properties` 授权；它不借已有节点的属性目录或节点策略获得新增权限。`creation.py` 负责创建合同、匹配真实handler、值／依赖及最终候选编排，专有逻辑仍在组件文件。最终为单条 add 的语义 props，要求1.1／v2与目录版本协商；完整合同及定位诊断见[新增组件语义属性](./actions.md#新增组件语义属性2026-12-03)。原始更新、已有节点属性动作与接口暂缓不随此扩展。

通用编排保留在 `form_generation/properties.py`：定位节点、宿主目录与策略、提案状态、动作生成、复制来源、批次依赖及最终候选校验。组件专有规则和处理放在对应组件文件，文本、日期时间、选项、关联与组织选择实际共享的处理放在 `definitions/_shared/`。通用规则／联动／公式预留动作没有当前宿主授权，已整体撤下注册及组件专属扩展声明；未知请求明确拒绝，各属性自身的接口暂缓、公式拒绝及安全校验仍保留，不能借其他动作绕行。固定本地业务列等引用使用 `LOCAL_REFERENCE_PROPERTIES` 声明，经组件自身有界结构及枚举校验，不把其fieldId误作画布节点；其他语义继续通用引用检查。公共属性 `common.py`、结构化 schema 校验 `validation.py` 和统一注册 `registry.py` 保留在 `components/` 根层。

## 公共语义

| 语义 | 类型或存储映射 | 特殊约束 |
| --- | --- | --- |
| label、enableCustomTitle、customTitle | 标题、标题开关、自定义标题 | 标题不得为空；label/customTitle 最多 50 字符；customTitle 依赖开关 |
| description、descriptionDisplay | extra、extraType | 标准名称“描述信息”，描述／说明为识别别名；描述最多 200 字符；展示方式平铺 text／问号 icon，不因表单级配置、保存或入库限制配置；实际显示来源独立读取 |
| required、edit、display、disableManualEdit | access.required/editable/visible/forbidManualInput | 通过权限联动；不是任意设置四个独立布尔值 |
| requiredMessage | 提示内容（父级：必填），字符串最多 200 字符 | 非空提示依赖最终 required；clear/reset 写空串，不要求开启必填 |
| titleHidden、titleAlign、titlePosition | hideTitle、textAlign、labelPosition | 仅 Flow（缺省 flow）；对齐 left/right；位置 top/left；对齐与位置可删除局部覆盖恢复继承 |
| size、readOnlyDisplay | 尺寸 small/medium/large、只读显示布尔 | 使用规范 canvas.deviceMode，当前处理器仅支持 PC Flow（缺省 pc/flow） |
| placeholder | 字符串 | 默认值由具体组件确定 |
| defaultValue | 组件决定的语义类型 | 文本、数字、日期时间与选项不能统一用同一种值结构 |

公共语义由各属性组件按真实来源组合并排除不适用项；十种生成组件已登记属性路径，但新增授权与已有属性授权独立，也不表示各组件都有 placeholder 等族专用项。实际可写范围还必须与宿主属性目录和节点策略一致。name、identifiers、id 及任意点路径、数组路径、原型键不允许作为可修改属性。`COMMON_PROPERTY_NAMES` 按真实来源选择公共项；同名不同义由组件优先归一化、快照／模拟和存储说明处理，不能只改label。组件`resolve`仅按已核验规则解析主题等有效值，返回值与真实stored分开并校验来源，宿主resolvedProperties始终优先。模型上下文的已有属性目录会滤除本地未登记项，但独立create/writableProps授权不因此改变。

## 级联数据源的复合副作用

仅已有 `CascaderSelect.options` 的真实 `structured-options.v2` 声明 `storageKeys=["options","defaultValue"]`、`clearsDefaultOnOptionsChange=true`：一条set提交最终静态树，空树表示清空。实际可编辑内容变化在该动作内原子清默认值为null，同树不写、不清默认。before 为多键 raw 快照 `{exists:true,value:{options?:原值,defaultValue?:原值}}`，成员仅真实存在时出现；均缺失为 `{exists:false}`，不能将缺失/null/[]混同。默认值clear的目录／操作／节点权限及显式锁单独检查，公式不能借副作用绕过，同批非空默认路径拒绝。完整原快照及最终候选都检查破坏性路径引用；入库破坏旧身份仍拒绝，不迁移业务记录。历史customOption为唯一来源不在快照内，明确拒绝，不静默规范化。

该复合副作用不增加动作或勾选单位。ai-chat按通用tree格式从复合before的options读取旧树，保留effects说明；真实宿主复验并原子更新／一步撤销两键，保存独立。其他组件、原始options动作、新增复杂树和query授权均不扩大。详细规则见[级联选择](./components/cascader.md#静态数据源重配2026-12-30)。

## 设计器标准中文名

面向用户的属性名称须与指定设计器属性面板一致；常用简称只用于识别，不作为替代展示名。内部语义键、Schema 存储键和动作协议保持不变。2026-11-27 按指定 `ts-ui-ai-form-frontend` 的 `sharedProperties.ts` 与 `input.meta.ts` 核验本次七项（“显示计数器”重复列出时只维护一份）：

| 面板标准中文名 | Agent 语义／存储映射 | 值与当前边界 |
| --- | --- | --- |
| 自定义标题／自定义标题文字 | `enableCustomTitle`／`customTitle` | 开关为布尔，文字最多 50 字符；文字修改依赖最终开关已开启，允许同批开启后填写。2026-11-30 本地宿主接入 Input，2026-12-01 复用相同定义接入 Input.TextArea，均仅 PC Flow；仍须本轮目录和节点授权 |
| 显示计数器 | `textLengthLimit` 成组处理 `showLimitHint/textMaxLength` | set 正整数开启并设置输入长度上限；关闭用 clear，重置用 reset。明确上限优先，仅要求开启时沿用真实字段显式合法阈值；没有则原生澄清“使用默认200字／自定义上限”，说明同时限制输入长度，用户选择后才用200。规划、分组与动作不以独立叶子为执行目标，不将布尔值转换为数值；本地叶子知识不授予独立写入 |
| 组件尺寸 | `size` | 面板“默认／大／小”对应 `medium/large/small`；简称“尺寸”只作别名 |
| 字段标题位置 | `titlePosition` → `labelPosition` | 面板“上下／左右”对应 `top/left`；简称“标题位置”只作别名；unset/reset 恢复继承 |
| 文字对齐方式 | `titleAlign` → `textAlign` | 面板“左对齐／右对齐”对应 `left/right`；简称“标题对齐”只作别名；当前控制字段标题，不是输入内容 |
| 只读显示 | `readOnlyDisplay` | 面板“显示输入框／显示文本”对应 `false/true`，缺省 false；只改变只读展示形式，不设置只读权限。2026-11-30 指定本地宿主接入 Input，2026-12-01 补入 Input.TextArea，均仅 PC Flow，开放 scalar.v1 的 set/reset，reset 恢复 false；仍需本轮目录及节点授权 |
| 不允许重复值 | `isUnique`，仅 Input | 配置布尔开关，默认 false；指定本地宿主 Input PC Flow 支持 set/reset，reset 写 false 并保留提示。仍需 schema、handler 和节点授权，配置不要求查重服务 |
| 提示内容（父级：不允许重复值） | `uniqueMessage`，仅 Input | 字符串；模型与卡片用“提示内容（不允许重复值）”消歧，“重复提示”等为别名；支持 set/clear/reset，清空／重置写空串，修改依赖最终 isUnique=true，允许同批启用并填写 |
| 数据库字段名称 | `name` | 新增可按命名规则生成；不是普通可写属性，已有字段改名明确拒绝；不能用中文别名绕过身份保护 |

标准名、补充识别别名和已核验选项通过 `PropertyRule.label/aliases/options` 随公共、族或组件规则维护，由注册表统一归一化和返回脱离原数据的元数据；不另建整份重复组件规则。`数据库字段名称` 只作受保护身份名的识别映射，不加入可写属性注册表。

第一阶段 `requirement_context` 为画布中各已登记的组件类型提供一份 `propertyIndex`，用 `{语义键: [面板标准名, ...别名]}` 投影同一份组件规则。全组件名称索引仍用于识别新增目标，属性索引覆盖所有实际画布节点类型，含未选中的节点。`propertyIndex` 只有名称元数据；默认值另附该类型的一份 `defaultValueRule`，复用真实执行Schema、operations、清空／重置声明与本地简短说明，模式型组件另给 `rawContentSchema`。不可用时保留 supported=false 及真实原因，不附全量属性目录；未在画布的类型按需在后续加载。识别和默认值知识均不授予写入权。

第二阶段 `model_host_context(context, scope)` 为需求分析涉及的属性及其依赖读取已获真实授权的本地执行Schema及标准label/aliases/options和description，选项继续服从执行Schema。提案链路显式传入范围，只有独立调用省略scope时才使用完整本地视图。编译始终使用独立的完整快照。模型使用规范语义键生成IR，编译器接受标准中文名与别名，最终payload.property仍为既有语义键。修改、查询、复制和同属性冲突共享归一化；“显示计数器”固定指向复合语义，不静默退化为叶子开关。

当前已有组件语义属性工作项按冻结范围构造本组菜单和模型视图，`property_generation.property_group_rules` 只提供实际消费的组级及条件提示，不再构造旧整请求菜单、视图或示例。全部原始要求、请求属性及依赖保留，编译仍绑定独立完整快照；越界IR整批拒绝，不交付部分动作。混合请求先在当前工作流拆为受控工作项，查询／撤销和最终动作协议不变。内部范围不授予能力，也不证明线上模型耗时已经改善。

充分结构化的明确赋值可由内部 `configuration_complete` 标记启用Python直构 `form.property.change(operation=set)`，仍由原菜单和完整快照编译，不绕过读写授权、显式锁、复合依赖或最终候选；选项修改补丁、复制及清空／重置等不走此路径。组件生成和回答解释可按 `shared_requirements` 投影当前完整要求及相关历史；未明确无损作用域则保留完整原文路径。该减载不改变属性协议，原文与独立完整编译快照不裁剪。

已确定的组件／单属性说明直接构造原 `form.component.describe`，仅查询本地规则，不再构造配置模型视图或调用配置生成模型；明确目标属性的当前值查询直接构造原 `form.property.query`，仍由真实快照、读取授权及原专用编译器决定能否返回。待确认草稿内容讨论不冒充当前值查询，继续核验完整选定草稿且不返回actions或baseProposalId。轻量规则查询不增加宿主写入或读取能力。

属性视图同时提供合并后的有效 `savedLock` 与 `editableAfterSave`：先合并执行定义的保存锁与本地 `saved_lock`，本地规则明确可在保存后编辑时再将 `savedLock` 置为 false，与编译器策略一致。模型不得仅因节点已保存而提前拒绝；节点显式锁、实时授权和最终编译校验仍有效。名称与知识不合成目录、operations、handler、服务或节点授权，不改变编译快照。

2026-12-07 按包内 PC Flow 宿主 profile 复核 37 类组件的 698 条 `set` 语义。口语别名由公共、组件族和具体组件规则提供。枚举值、对象结构和联动继续以执行定义为准。例如「控件尺寸」的小、默认（中）、大分别对应 `small`、`medium`、`large`；同样说「单选模式」，关联公文用 `single=true`，采用反向开关的关联数据用 `multiple=false`。歧义名称仍须明确其所属面板项。

标准中文名也用于下述确认卡展示元数据；名称、枚举与格式文案仍只在 Agent 对应规则维护，ai-chat 不再按组件增加属性翻译表。其他尚未核验的属性名称不按经验补全，按[转换规范](../../component-conversion.md#53-属性中文名与设计器一致)逐项维护。早期“名称仅补模型上下文”的实现记录属于历史，不再代表当前输出。

## 确认卡展示元数据

每条 `form.apply_property_change` 的 `display.property` 由编译器确定性生成，不接受模型填写。它与中文识别使用同一 `PropertyRule.label/options`；面板原选项没有中文时，可在同一规则通过 `display_options` 提供确认卡专用标签，仍保持原 value，不改变 `property_metadata` 的面板知识或执行 Schema。例如段落样式 `blue/green/red/orange/darkBlue/grey` 在确认卡显示为蓝色／绿色／红色／橙色／深蓝色／灰色。复杂格式通过同一规则的 `value_format` 引用 `_shared/display_formats.py`。公共属性复用公共规则，不按组件在 ai-chat 维护副本。仅输出本动作所需元数据，不输出整份目录或完整规范，不新增模型调用或网络请求。

```json
{"version":"1.0","label":"只读显示","options":[
  {"value":false,"label":"显示输入框"},
  {"value":true,"label":"显示文本"}
]}
```

结构为 `{version:"1.0",label,options?,valueFormat?}`，选项为 `{value,label}`，严格区分字符串、布尔、数值与 null。真实面板空选项名不伪造翻译，省略该选项映射并保留原值。元数据不含 aliases、before/after、目标新值副本或执行指令。`options[].value` 是枚举字典，不是该动作第二份新值。目标新值仍只在 payload.value；原状态仍只在 preconditions.before。

`valueFormat` 是受控纯 JSON 描述，不是模板、脚本、HTML 或表达式。当前通用格式：

| kind | 结构和解释 |
| --- | --- |
| `modeled-default` | valueType 为 string/number/time，modes 为原值与中文名；解释无、自定义和已登记系统时间，不计算动态值 |
| `text-length` | labels.enabled/disabled/limit，解释标量上限或 stored 的 enabled/maxLength；保留关闭与阈值 |
| `format-validation` | noneValue、options、labels.message/inactive，解释 format/message；none 下保留提示并标为不生效 |
| `numeric-range` | labels.min/max/message/inclusive/disabled，逐侧解释 value/message，保留零、不进行百分比换算 |
| `selection-limit` | labels.enabledField/count/message/enabled/disabled，将同一数量限制动作投影为“是否开启／最多选择数量／提示内容”三行；对象为开启、null 为关闭、缺失为未设置，不把非法空对象当作关闭 |
| `temporal-bound` | valueType=time，labels.disabled/fixed/field/dynamic/current，解释固定、字段和填写时边界；不执行计算 |
| `choice-options` | fields 为 key/label/valueType（string/boolean/nullable-string），labels.item/items/isColor/nextValueSeed/enabled/disabled，解释选项数组、dataSource 容器或补丁，保留真实身份与业务值 |
| `choice-default` | multiple 为布尔；用真实选项唯一 value 查找中文文字，区分单选与多选 |
| `tree-options` | labels.empty/disabled，静态树按真实 label 展示完整叶子路径，保留层级、顺序及禁用状态；不展示 code 等内部元数据 |
| `tree-default` | labels.empty，单路径／多路径按真实树逐级匹配同类型 value，展示完整标签路径；null／空数组显示空值文案 |
| `object` | fields 为 key/label/valueType（string/number/boolean/string-array），可带 options、storageKey；after 按 key 读取，before 的原始样式对象按 storageKey 读取，缺项显示未设置。用于容器复合配置的只读中文差异，元数据不授权 |

ai-chat 依据唯一动作当前值即时投影，编辑 payload 后不能沿用旧中文摘要。默认选项优先使用同节点同组件的宿主快照，无快照时只读同字段 options 动作的 before；此前选项身份补丁仅影响变更后文字。不能唯一匹配、未知字段、非法结构时整体保留该值，不根据 label/primaryKey 猜业务 value。clear/unset/reset 的操作文案独立保留，不误当成选项值。快照晚到可补入，取得后按本提案冻结，避免画布变化污染 before。

树格式同样只读取同节点、同组件的真实数据源：变更前使用冻结快照，无快照才使用同批 options 的 before；变更后使用同批唯一 options 动作的最终树，不依赖两动作的列表先后。树和路径限制16层、1000节点／路径；类型不符、路径不完整、禁用、重复、缺少真实树或结构无法识别时整体原值回退。树标签按真实内容展示，不擅自翻译英文标签，不把业务 value 改为中文；数据源、默认值和元数据均不复制进展示描述。

`form.add_component`、普通 `form.update_component` 与 `form.update_component_options` 使用 `display.properties={配置键: 同结构描述}`，同样由真实组件的规则生成，只包含本动作涉及且已知的配置。新增按 payload.componentName 取规则，字段 IR 和原始新增均只描述唯一 payload.props 中的已知键；2026-12-22 起，已在字段表格展示的 label/required/options 及内部 name 不重复生成新增配置摘要元数据，额外占位符、描述、默认值等仍按规则提供描述。普通修改描述 payload.changes 或 options，不受新增摘要过滤影响。存储别名（如 textAlign）复用规范属性元数据，不改变 payload.props/changes/options 或新增写入授权；不推测未知配置、身份键与表单级配置的面板名称。没有第二套中文字典、目标值或执行清单。

元数据版本未知、缺失或校验不通过时，确认卡按项回退原属性键与通用原值，不恢复旧的按组件翻译白名单。描述校验限制深度10、总节点4096、单容器1000项（对象100键）、单字符串4096字符；不执行或渲染为 HTML。宿主只允许此展示字段通过 JSON 封装检查，执行完全忽略它；伪造中文不能改变 payload 类型、枚举、授权、before、固定身份、revision 或原子校验。

这是三端项目的展示契约扩展，不更改动作名、IR、contractVersion/actionVersion 或平台事件。Agent、ai-chat、宿主分别打包更新，不依赖彼此源码；旧严格宿主需先更新以接受 display.property，旧卡片缺元数据可原值显示。生产部署仍需各端加载更新产物，本地测试不代表发布完成。

## 静态能力profile合同（2026-12-04）

唯一网络输入为 `capabilities={contextVersion:"form_context.v2",profileRef,restrictions?}`；旧v1及完整components/propertyRules/propertyCatalog等静态目录全部拒绝。每轮 `snapshotScope:"full"` 和完整最新 `currentSchema.fields` 必需，包括所有节点、属性、选项、顺序及未保存改动。真实requestId/target/revision/selection、顶层nodePolicies和resolvedProperties继续发送；Agent不从历史提案猜测已修改内容。`snapshotScope`是宿主声明，不替代宿主实时取完整Store及最终Apply并发复验。

包内 `definitions/_shared/capability_profiles.py` 保存真实宿主导出的 `modes={"pc/flow"|"pc/grid"|"mobile/flow"|"mobile/grid":{capabilities,supportedActionVersions,supportedProposalVersions}}`。capabilities不含contextVersion和节点策略，保留真实组件／create／原始writableProps／逐属性operations、propertyRules、动作协议／展示、propertyEditing及命名规则。内在规则知识不等于能力，此profile才是已核验静态授权基线。当前profileRef为 `sha256:a1afeee4d3198e21fb5b79b6015ef0beb0309fcd1f8d29d5b7a6ce2dd9492690`，按当前canvas选模式，不依据画布节点猜授权。

1.2.59 同步真实 PC Flow 的新增语义属性、组件转换和动作版本，其余三模式不变。已解析包内profile的 `components.*.create.properties.*.valueSchema` 允许最多96层元数据；仅此路径使用扩展预算，网络完整目录、表单快照、默认值和属性请求继续限制30层。JSON序列化后的普通对象不保留内部授权类型，不能获得此预算或冒充已解析profile；原型键、非有限值和单容器1000项上限仍拒绝。

稳定导出形状：`{format:"designer-capability-profile.v1",profileVersion:"designer-capabilities.v1",propertyRulesRef,profileRef,modes}`。profileRef是按下述规范JSON对 `{profileVersion,propertyRulesRef,modes}` 计算的sha256，绑定全部四模式及底层执行集合；不含schema/node/request/revision。未知或不匹配返回 `CAPABILITY_PROFILE_MISMATCH`，快照声明缺失返回 `FULL_SNAPSHOT_REQUIRED`；旧格式及网络顶层静态版本／命名覆盖返回 `CONTEXT_CONTRACT_UNSUPPORTED`。不接受远端profile下载或任意override，构建期同步命令见包README。

`restrictions`可含mode同形稀疏 `capabilities/supportedActionVersions/supportedProposalVersions`，缺项继承基线。递归要求键已存在；授权数组只能原集合子集（可空），布尔只保持或true→false，标量不可改。null只能删除现有授权：`capabilities.components.<组件>`、`.<组件>.create`、`.<组件>.writableProps`、`.<组件>.properties.<语义键>`、`supportedActionVersions.<动作>`。含点组件名作为完整对象键处理。不能删除devices/layouts等校验范围、propertyRules、propertyEditing开关或命名约束；fieldNameRules/optionRules/unsupportedIntents整体只允许完整、类型严格相同的原值，不接受局部覆盖或布尔／数字混同，避免删除限制反而扩权。非法收窄返回 `INVALID_CAPABILITY_RESTRICTION`，整批不产动作。禁用adapter用propertyEditing.enabled=false并收窄actions／逐动作版本，不增删执行合同字符串。创建与原始更新授权独立；关闭属性不借用create，关闭create也不回退根writableProps。

内部propertyRules仍为 `{definitionRef,handlers,devices,layouts}`，集合指纹为 `sha256:dda16b65de088f158ef26acad0b45419d78677cb16b873c0c3843387a1643fd0`。`execution_contracts.py` 保存去重执行定义与组件属性映射；描述与名称仍使用同组件 `PropertyRule`。两套静态发布物都不进入请求体，也不被整份注入模型。

2026-12-07 联修从指定设计器正式重导出：仅四类选项组件三项语义不再带 lockAfterSave，其他保存锁保留。目录、上下文投影与 Apply 同源后同步本地执行集合及四模式 profile；旧 profile 明确拒绝，不能只更新 Agent 或让生成器忽略节点显式锁。宿主描述显示方式配置门禁同时移除，字段局部值与实际显示来源仍分离。两端必须加载匹配版本并用最新完整画布重新请求，不自动迁移旧上下文或旧草稿；不新增 props ACL 锁通道。

指纹算法：真实宿主属性定义去掉label/description/aliases/conditions/devices/layouts/supported后，有限JSON对象键按Unicode码点升序、数组顺序保留、紧凑UTF-8且不转义中文，逐条计算sha256；再对 `{component:{property:"sha256:..."}}` 映射按相同规范计算集合sha256。operations/handlerId/valueSchema/defaultValue/clearValue/storageKeys/inheritKey/lockAfterSave/constraints等执行字段均绑定；Schema或默认值变化必须生成新集合指纹并同步Agent，不静默使用旧规则或接受任意override。

编译器只解析目标实际请求的属性，要求其规范键在已解析profile与本轮收窄后的授权中、operations为该本地定义允许的子集且实际handlerId在内部授权handlers中。公共propertyRules范围与逐属性范围取交集；propertyEditing启用、操作范围及逐动作声明必须同时满足。节点策略、保存锁、引用、设备布局、before/revision及最终候选继续独立复验；普通本地定义绝不自动生成授权。属性执行集合不一致返回 `PROPERTY_DEFINITION_MISMATCH`，操作/内部授权形状非法返回 `INVALID_PROPERTY_GRANT`，缺处理器仍明确拒绝。知识说明不要求宿主读写profile，不因此获得当前值读取或写入能力。

网络IR、currentSchema、resolvedProperties及轻量授权统一使用30层、每容器1000项的有限JSON预算，原型键和非有限数拒绝；删除旧全量网络Schema的128层例外。本地已核验Schema不作为网络业务数据反复传输，也不放宽真实值预算。按需模型视图的新增属性规则同样受本轮属性范围及依赖约束；完整创建授权只在编译快照中保留，不因宿主新增授权而把全部新增属性注入已限定的模型视图。

1.2.73 将上述按需边界同步到整个 Native Capability 请求：`allowed_capabilities` 中的字段定义及字段澄清均只加载需求范围内组件的属性 Schema；不再注入旧槽位 `field_requirements`，不减少原有字段新增、混合修改或澄清能力。`original_input` 若为含 `user_input` 和平台编排键的信封，只投影用户原文；独立 `context` 仍是完整权威快照，内部计划不冒充用户要求。回归预算涵盖菜单、输入、提示和示例；不添加平台超时参数或心跳事件。

1.2.74 将轻量需求分析注册为独立 internal Pipeline step，方案生成消费已校验 scope，不在同一步重复分析。普通场景答案的分析与复验也分步；检查点以完整归一化宿主指纹绑定原始业务要求，生成前仍从独立 `context` 核验完整最新画布、策略及授权。快照／要求不匹配返回 `form_requirement_analysis_stale`，不复用旧画布或降级授权。检查点不携完整画布、静态目录或令牌，不属于最终提案合同；平台自行产生真实步骤生命周期，Agent不发伪进度或心跳。时间驱动回归不代表真实模型或发布环境通过，验收边界见包README。

### JSON 输入失败诊断（1.2.51）

属性编译保留 `unsupported/INVALID_INPUT`，但不再把不同失败统称为“不是有限 JSON”。`diagnostics` 的第一项与 `summary` 同源，增加 `diagnosticVersion=property-json.v1`、`source`（`property_request` 为内部 IR 项目数组，`host_context` 为归一化宿主上下文）、`path`、`reason`、`actualType`。深度／数量超限另含实际 `depth/count` 和 `limit`，根容器类型错误另含 `expectedType`。`reason` 区分 `invalid_root_type/max_depth_exceeded/max_items_exceeded/non_finite_number/unsupported_type/non_string_key/forbidden_key`。仅报告按原校验顺序发现的第一处失败，不把尚未检查的数据描述为已通过。

路径从 `$` 开始，数组保留下标；仅显示本地固定协议、组件和语义键。任意业务键、节点 ID、非法键均用 `<key#N>` 代替（N 为该对象中从1起的成员位置），路径超过400字符保留首尾，中段省略。值、类型自定义名称、对象 repr、令牌及整份 IR／快照均不进入诊断。字段已有的业务提案目标仍按原契约保留，不属于新增诊断采集。该诊断沿既有提案和业务事件返回，不添加平台事件、日志或执行动作；失败无可应用草稿。不能由 `INVALID_INPUT` 推断快照缺失、宿主未授权或插件版本过旧，仍须按实际来源及路径核验。本包增加可观测性，不声称已修复线上尚未捕获的具体异常；JSON 预算、能力和保存锁不变。

## 表单容器配置（1.2.71）

本节与字段组件属性独立；只对 PC Flow 的 Schema 根级 `props` 生效，不构造节点，不给 `form.apply_property_change` 虚构 nodeId。真实定义由指定设计器导出为 `capabilities.formConfig`，纳入完整 profileRef；网络不得传第二份目录或状态。`version="form_container_properties.v1"`、`atomic=true`，逐项包含 `label/valueSchema/storageKeys/operations/handlerId/defaultValue`（有真实默认时），`rules` 描述端布局、原始快照、标题范围及保存其它配置。operations 首期仅 set；恢复、清空等仅在可表达为真实合法设置值时使用，不开放通用删除或任意 CSS。

| 语义键 | 标准名称／完整设置值 | 根级存储 |
| --- | --- | --- |
| columns | 列数：1、2、3、4 | props.columns |
| rowHeight | 行高：默认 16px／紧凑 12px／宽松 20px；真实含义为行间距 | props.rowHeight |
| labelPosition | 字段标题位置：上下 top／左右 left | props.labelPosition |
| labelWidth | 字段标题宽度：非负安全整数 px | props.labelWidth |
| textAlign | 标题对齐方式：left／right | props.textAlign |
| titlePrefix／titleSuffix | 标题前缀／后缀：enabled、symbol、scope（global／fields）、fieldIds | props 同名完整对象 |
| margin／padding | 外边距／内边距：top、right、bottom、left，非负安全整数 px | props.styles.marginTop／paddingTop 等四方向叶子 |
| backgroundColor | 背景颜色：#RGB／#RRGGBB／#RRGGBBAA／transparent | props.styles.backgroundColor |
| border | 边框：width、style（none／solid／dashed／dotted）、color、radius；尺寸为非负安全整数 px，颜色同上 | props.styles.borderWidth／borderStyle／borderColor／borderRadius |

模型候选值的入口 schema 仅用于把当前授权语义键送入本地编译器；候选结构不完整或与类型、枚举、范围、颜色格式不符时，Agent 先使用原生问题澄清收集业务信息，再按最新画布和真实 `valueSchema` 重编译。复合配置只保留或调整真实可表达的子项，最终 `form.update_form_config` 仍须完整通过宿主约束；该入口放宽不扩大配置授权，也不接受任意路径或跳过整批校验。

标题符号按 Unicode 码点仅允许 P（标点）和 S（符号），启用时非空；禁用允许空串，但非空仍须校验。fieldIds 不接受 clientRef、猜测或重复身份，均须来自真实已有节点并在最终候选存活；启用 fields 范围至少选择一项。同批删除或替换相关字段不能留下引用。全局设置不逐字段重写标签或覆盖字段配置，局部值与有效展示优先级保持真实设计器行为。

每个 `form.update_form_config` 动作只含 `payload.changes` 的一个规范语义键，复合对象必须完整且无额外字段。before 对基础／背景为原始单值，对前后缀为原始完整对象，对 margin/padding/border 为已有样式叶子组成的 flat 对象；没有任何受影响键时 exists=false。0、空串、false 不能视为不存在，不用默认有效值伪造 before。样式执行按登记映射逐项合并，不替换整包 styles，保留无关叶子。模型视图可用真实导出默认值补出 currentValue，执行 before 仍保留原始存在性。

需求分析的可选 `form_properties` 通过表单名称索引识别，不占字段组件 properties；模型仅获得本轮请求规则，scope 检查不许通过原始动作绕过。未知属性及关闭授权不静默过滤。静态 valueSchema/defaultValue/storageKeys/handlerId/rules 不能通过 restrictions 改写，operations 只能收窄或移除该属性授权。运行期仅使用本轮完整最新 Schema，不读取其他项目文件。

批次要求统一变更契约、v3、真实 catalogVersion 及各动作独立授权。保持 actions 唯一草稿，容器确认按“配置项／变更前／变更后”三列逐项只读展示，支持 actionId 勾选，不提供容器值编辑控件；复合差异用 `display.properties[语义键].valueFormat.kind=object` 的中文子项，fieldIds 用真实字段中文名称展示，不要求业务用户填写 JSON／节点 ID。容器动作原值提交；混合批次其它动作按各自规则处理。宿主始终重新检查最终草稿的 before、revision、授权、引用及候选，整批原子应用、一步撤销，保存另行执行；仅源码接入不证明部署。

## 宿主目录与策略

宿主提供 `capabilities.catalogVersion`、`propertyRules` 集合引用及 `components.<componentName>.properties` 的逐项轻量授权；执行Schema、handler映射、default/clear/reset等定义来自匹配的本地规则，实际operations/handler可用性、节点与范围来自本轮宿主。supported=false明确关闭，不接受旧完整属性定义。

节点策略须明确读写授权。现代策略使用 canRead、canModify、allowedProperties；受保存锁保护的属性也仅根据本轮完整 Schema 中字段 props.sourceFieldId 判定是否入库，不要求额外 saved/disabledName。已保存数字的 precision/numberType、日期时间 format 等仍受锁属性继续拒绝修改。2026-12-07 用户确认：四类选项组件（`SelectSingle`、`SelectMulti`、`Radio.Group`、`CheckboxGroup`）的 options／自定义选项、enableColor／颜色、relatedParentField／关联父字段，在保存或入库后仍可按原有语义修改；本地规则对这三项标记 editable_after_save，覆盖已核验宿主定义中的 lockAfterSave，但不改写宿主执行集合／profile 指纹，也不扩展 operations、handler 或值结构。宿主显式 lockedProperties/readOnlyProperties、节点可写策略、本轮能力与处理器授权仍优先生效，真实宿主最终应用仍独立复验。

2026-12-17 用户确认入库证据改为唯一来源：本轮真实字段 props.sourceFieldId 有有效值即已入库，缺失或空值即未入库；不读取其他位置的 sourceFieldId，不以 saved/isSaved/persisted/disabledName/bindingState 或保存基线推断，也不要求 saved=false。非法绑定值仍拒绝相关存储操作；该规则覆盖2026-12-03的多标记判定。原始 update/options 同样禁止改写身份、绑定、类型及受保存锁保护的存储配置；纯 UI 属性继续按现有规则独立授权。组件替换的 props 是目标节点的受控语义配置，复用相同 schema、handler、条件及候选验证，不开放通用创建或本批新节点属性引用；详见[组件原子替换](./actions.md#组件原子替换与入库硬校验2026-12-03)。

最终支持范围是本地已实现规则、宿主目录、节点授权、布局设备、保存状态及处理器可用性的共同约束。组件级和属性级 supported=false 均拒绝。缺失声明不能自动从本地默认值补成可执行能力。复合属性必须有有界结构定义和真实处理器；“选择关联表单字段”仅在[本轮明确恢复的22类](#选择关联表单字段)开放PC Flow已有顶层字段set／改绑／clear，须两轮原生澄清、目标类型真实接口目录、`related-field.v1`及宿主原子同步节点与根映射。新增关联、copy/reset/unset及清单外组件不开放。自定义选项内“关联父字段”仅引用当前 Schema，不以远程服务为前提，需专用本地引用／循环校验处理器。Input 的 isUnique/uniqueMessage 只配置字段属性，不要求 serviceAvailable 或查重服务；重复判定和提示展示由表单设计器项目负责，不能宣称配置应用等于已执行查重或后端校验生效。

“禁用”没有已注册语义及写入规则时，必须说明“暂时还不支持禁用”，不能猜 disabled/readOnly 或擅自映射 edit=false、access、disableManualEdit。edit、display、disableManualEdit 只用于对应已确认的权限语义，并继续要求本轮属性目录与节点授权。无法表达的用户要求不能静默省略；含不支持项的修改批次不交付任何动作。拒绝原因同时出现在 summary 与 diagnostics.message，避免摘要仍显示请求已完成。

值 schema 的对象字段校验失败使用 `INVALID_VALUE`，message 包含出错属性标准名／语义键、值路径（如 `$[0]`）以及缺失必需字段或不支持字段名，不复制提交值。该诊断只证明本次提交值与 schema 不匹配；缺少真实选项快照使用 `MISSING_OPTIONS`，选项身份不合法使用 `INVALID_OPTIONS`，节点／能力门禁各自使用对应诊断。最终解释不能把通用值错误推广为快照不存在或宿主服务拒绝读取；未完成的前置检查应如实标记未验证。

## IR 与统一动作

输入 IR 不变：`proposal.begin.slots.result_kind` 使用 property_changes、property_query 或 property_undo。目标为 node_id、use_selection，或可唯一匹配的 node_label/node_name。node_label 可匹配 props.label，也可匹配 enableCustomTitle=true 且非空白的 customTitle；未开启或空白的自定义标题不作为别名。多个节点命中任一标题、或显式选择器指向不同节点时继续澄清，不静默优先匹配。编译后的动作绑定真实 nodeId，不能在应用时跟随新的 selection。

| IR | 关键 slots | 输出 |
| --- | --- | --- |
| `form.property.change` | property、operation；set 带 value；copy 带 source_node_id/source_property | `form.apply_property_change` |
| `form.property.query` | property | 只读查询，无 actions，不要求写动作版本 |
| `form.property.rule` | operation=add/replace/remove、rule_type、rule_id、value | `form.apply_property_rule` |
| `form.property.linkage` | operation=add/replace/remove、linkage_type、linkage_id、value | `form.apply_property_linkage` |
| `form.property.undo` | transaction_id | `form.undo_property_transaction`；只允许真实当前可撤销事务 |

修改提案保留 `protocol=form-agent.v1`、`contractVersion=form_change_proposal.v1`，顶层为 `mode=append`、`actionVersion=form_change_actions.v1` 和 actions。每条动作都有唯一 actionId、action、payload、dependsOn 数组及 display.selectedByDefault；属性变更动作还需 `preconditions.before={exists,value?}`。原状态优先读取 resolvedProperties[nodeId][property].stored，要求仅含 exists/value、exists 为布尔且与 value 是否存在一致，并为有限 JSON；没有 stored 时由组件规则读取本地快照。exists=false 不带 value；显式 false/null/0/空字符串不能被当作不存在，继承有效值不能冒充本地存储状态。

修改 payload 包含 nodeId、componentName、property、operation。set 的新值只在 payload.value；copy 固定 sourceNodeId/sourceProperty 和既有来源读取快照，复制值只在 payload.value；sourceSnapshot 是来源前置状态，不另造展示用目标新值副本。clear/unset/reset 不携带 value。before 是并发前置状态，不是重复新值；不得另加 after 或展示用目标新值。可选 display.effects 仅用字符串解释派生影响，例如“同时开启显示和编辑”，不作为写入指令。

属性规则/联动缺少已约定的新可写协议，即使宿主仍声明旧目录和版本也返回 unsupported，不生成动作或确认卡。查询保留 `contractVersion=form_property_query.v1`、`presentation.kind=component_property_query`、readOnly=true 及 items，不含动作。撤销保留 form_property_proposal.v1 / form_property_actions.v1 和 component_property_undo 专用展示，transactionId/canUndo 用于真实事务状态，执行动作位于顶层 actions；不得投影为普通属性勾选卡。

## 组件与属性知识说明（2026-11-30）

“单行文本有哪些可配置属性”“只读显示是什么意思”“设计器有哪些组件”是已登记知识说明，不是读取画布属性当前值。原 `property_query` 分支需要宿主 `readable=true` 或 operations 包含 query；缺少时产生的 QUERY_UNSUPPORTED 仅说明本地编译器拒绝当前值查询，不能描述成宿主服务实际发起读取后返回拒绝，也不能据此声称 Agent 没有属性知识。

新增受控 IR：

```json
{"plan_items":[
  {"capability":"proposal.begin","slots":{"result_kind":"component_description","request_intent":"other","summary":"介绍单行文本属性规则。"}},
  {"capability":"form.component.describe","slots":{"component_name":"Input"}}
]}
```

- `component_name` 可用本地组件键或已登记中文组件名；“图片”解析为ImageUpload（标准面板名“图片上传”），与附件Upload分开；“人员类型／人员选择”解析为PersonSelect；省略时列出三十七种已登记组件及其受控创建／属性规则范围；标准名为单选框、复选框、下拉单选、下拉复选，保留复选框组／下拉多选识别别名。`property` 可选，使用语义键、已有标准名／别名，仅输出对应规则；省略时逐项输出该组件全部已登记规则。受保护 name/id/identifiers 可以解释其身份边界，不会被加入可写注册表。
- `use_selection=true` 或 `node_id` 仅从真实快照定位组件类型；无选择、目标不存在或与指定类型冲突返回 needs_clarification。明确组件类型无需节点、revision、catalogVersion、capabilities 或 resolvedProperties；空画布不触发表单创建引导。
- 编译器复用组件注册表的类型、枚举、默认、重置、prerequisite、保存锁、专用处理器需求和描述元数据。描述放在公共／族／组件同名规则中，不另建重复属性表，不读取 Markdown。模型每轮只得到简短 component_reference 索引，按语义选择该路径，由 Python 确定性生成说明。
- 说明沿用 `{form_proposal: proposal}`、`protocol=form-agent.v1`、`contractVersion=form_agent_proposal.v1`、`status=no_change`，文字在 summary；没有 actions、presentation、mode、actionVersion 或新输出结构。此处 no_change 表示只回答知识，最终用户回答须根据 summary 展开属性与规则，不能仅显示“无需修改”。平台最终 output 和 form.proposal.completed 不变，无新增宿主动作、确认卡或平台事件。
- 只介绍 Agent 已登记规则，不宣称列全设计器全部面板项，不把本地登记当作宿主操作授权。开关按真实公共子集排除必填／必填提示；辅助组件不继承不适用的全部字段属性，请求未登记属性时明确 unsupported。未知组件或属性也明确拒绝，不猜测；非法 slots 或混入修改／当前值查询整批拒绝。
- 说明不读取属性当前值，宿主 canRead=false、readable=false 或未提供 query 操作不会拦截规则说明；当前值查询、修改、复制、撤销继续走原授权与 PC Flow 门禁。说明可在 mobile/Grid 下解释既有规则，并明确当前操作范围；不授权这些模式下的属性操作。模式值本身仍按统一输入规范校验。

回归覆盖原始用户问题穿过准备→引导→最终输出路径、无宿主上下文、空表、明确禁止读取、全部已登记属性与组件隔离、标准中文名单项查询、选中类型歧义、未知项、混入操作拒绝及当前值读取门禁。真实模型能否准确选择该 IR 仍需上传更新插件后用真实平台验收；本地测试不代表已部署。

## 组件默认值模式与内部需求归一

默认值按“组件 × 模式 × 内容类型 × 操作”解释。组件模板的初始配置、字段默认值配置、运行时当前业务值彼此独立；不能从一种推造另一种。`PropertyRule.default_content_schema` 仅由实际使用 mode/value 的组件或共享族声明，`ComponentRules.normalize_requirement_value` 对匹配的静态内容无损包装，再由原真实Schema和最终候选验证。它不加载新能力、不转换数据类型、不修复非法结构；正式模式对象幂等保留，模式缺失、未知模式、多余键及非法内容仍拒绝。

| 组件／族 | 默认值的正式语义类型 | 模式、清空及保留边界 |
| --- | --- | --- |
| Input、Input.TextArea | undefined 或 custom 的 mode/value 对象；custom 为原字符串 | 内部字符串可归一为custom；空串、多行保留。clear/reset 成对清模式和静态值，不把空串视为无 |
| NumberPicker | undefined 或 custom；custom 为有限数字 | 内部数字可归一，0合法，布尔和数字字符串不转换；存储数值不按百分比／千分比显示倍率重算，范围仍按最终候选 |
| DatePicker、TimePicker | undefined/custom 及各自 systemDate/systemTime；custom 为日期／时间字符串 | 内部字符串仅包装，不猜格式或替换日期；系统模式不计算当前时钟，custom 须匹配最终format |
| RangePicker | undefined/custom/systemDate；custom 是恰含起止两项的字符串数组 | 不接受start/end对象、单端或倒置区间；最终按dateFormat验证真实日期、顺序和范围；无／系统模式不携带静态value |
| SelectSingle、Radio.Group | 真实选项value字符串 | 不套mode对象，保留0与前导零；解析名称仅用真实唯一选项。下拉单选clear/reset写空串，单选框删除局部默认，均维护activeKey |
| SelectMulti、CheckboxGroup | 唯一真实选项value字符串数组 | 空数组合法；clear/reset为空数组并维护activeKey；最终选项及选择数限制仍校验 |
| Switch、Rating、CustomProgress | 分别为布尔、有限评分数字、有限进度数字 | false、0是值而非缺失；不套mode，不把字符串转数字或截断越界；真实operations独立，不能因本地存在clear规则扩大宿主授权 |
| RichText | 安全静态HTML字符串 | clear/reset为空串；仍经同一显式HTML白名单，不strip危险内容后放行，不改成文本mode对象 |
| CascaderSelect、AreaCascader | 前者为真实完整叶子路径／路径数组，后者为真实地区叶ID／ID列表 | 不能混用路径与叶ID；保留真实ID类型及模式。级联clear=null、reset=[]；地区默认值与标签快照原子维护 |
| CustomDatasourceCascader、RepeatCycle、MessageRemind | 各自有界路径包装对象、周期对象、完整提醒对象 | 原对象保持，不以mode/value、单个ID或统一空对象替代；专有元数据及清理副作用仍由对应处理器负责 |
| Upload、ImageUpload、AssociateForm/Process/Document/Data | 附件／关联仅空列表或已登记清理；图片仅真实已有uid的保留列表 | 不造远程ID、URL或记录；图片只按原序删减并保留元数据与开关，关联清理缓存由专有处理器原子完成 |
| PersonSelect、DepartmentSelect、CorrespondenceUnit及未登记defaultValue的组件 | 不开放默认值写入或无该属性 | 不借空列表、clear/reset/copy或新增绕过接口暂缓，不按名称推导默认值能力 |

归一覆盖逐组件规划分组、当前片段、回答解释和确认值回填；明确赋值直构同样在归一后执行。冻结比较逐层核对类型和内容，不把对象／数组内的false与0、true与1当作同值。新增片段只在当前创建菜单声明的位置整理值，转换按已冻结目标组件规则处理；两者仍分别验证独立创建／目标授权。外部直接编译、已交付actions及用户编辑草稿仍须符合原正式值Schema，不能把内部整理能力当作宽松执行协议。已有字段的冻结条件仍只由真实 `props.sourceFieldId` 决定；真实内容或模式改变照常拒绝，改名后不重新按标题找目标。

`""`、0、false、[]、null、缺失与clear/reset/unset不等价；字面自定义文字undefined/systemDate也不是动态模式。无法唯一解释的业务信息走原生澄清，已明确非法类型、公式和未知结构不得通过字符串化、丢键或猜值修复。真实operations、节点锁、保存锁、引用、端／布局、安全及整批候选约束均不因归一放宽。此为Agent本地实现和Mock回归，不代表真实模型、宿主安装或部署已验收。

## 设置、清空、删除、重置与复制

- set：使用该组件的语义类型校验，有限数字不接受 NaN/Infinity，不将 0 当成缺失。
- clear：清空内容或关闭配置。字符串可为空；日期范围可为 null；默认值按各组件处理。不能统一写 null、0 或 false。复合 clear/reset 可跳过 set 值 schema 校验，但仍必须校验已登记规则要求的真实 handlerId/schema，不能借清空或重置绕过处理器授权。
- unset：删除明确允许的局部覆盖；标题、权限及复合语义不能用任意删键代替 helper。
- reset：恢复明确的默认值或继承；优先使用宿主声明的默认值，再采用已实现的组件规则；没有重置语义时拒绝。
- copy：读取生成时的真实来源及有效值，校验来源权限和目标类型；语义不同需要宿主声明兼容组，不能复制身份或猜引用迁移。

权限联动：开启 edit 同时开启显示；开启 required 或 disableManualEdit 同时开启显示与编辑；关闭显示会关闭编辑、必填和禁止手工编辑；关闭编辑会关闭后两项。兼容 required 同步到 access.required。

2026-11-30 按指定设计器的 `sharedProperties.ts`、`form-schema/src/access.ts` 与 `property-engine.ts` 复核三种组件继承的公共规则：自定义标题开关、隐藏标题与只读显示默认 false，自定义标题文字、描述和必填提示默认空串（提示默认来自真实语义目录，不把 meta 的缺失当作已存储空串）。描述显示方式的标准选项为“平铺=text／问号=icon”。2026-12-07 用户确认移除 Agent 专属配置限制：已有字段修改和新增配置均不因表单 `props.extraType`、字段已保存或入库而拒绝或澄清，不要求先更改全局配置；仍按真实宿主目录验证操作与合法值，保留通用节点只读、端／布局及整批校验。查询仍区分局部 stored 和真实有效来源，宿主显式 resolvedProperties 优先；未提供时保留既有表单级继承解析，不以读取优先级阻断局部配置，也不宣称运行时展示必然改变。必填提示使用“提示内容（必填）”消歧，保留“提示内容／必填提示内容／必填提示”识别。标题仅含空白拒绝。来源独立对账与三组件外部差异见[核验清单](../../doc/component-property-inventory.md#2026-11-30-三组件全量转换复核)。

## 批次、依赖与失败

每批先在副本上模拟，再按最终候选状态校验值、条件与联动。默认值依赖本批格式或选项变更；提示内容依赖对应开关。`dependsOn` 统一引用本批其他动作 actionId，无重复、自依赖、环或悬空引用；默认勾选或用户最终选择缺少依赖时明确阻止，不静默代选。同节点同语义重复、互斥设置及派生影响冲突均拒绝。权限及复合语义的底层效果封装在同一个处理器内，不能拆成独立叶子动作供勾选。

ai-chat 直接编辑 payload 并按 actionId 选择同一 actions 草稿，提交 `{proposal: 最终已编辑且已选择的提案}`。不得将改动只写进卡片文案后仍提交原始动作，也不另传选择 ID 列表或 edits。编辑不改变原 before；已交付的 ai-chat 属性接口直接调用 `bridge.apply({proposal, applyRequestId})`，无 register 步骤，回执使用 appliedActionIds。前端支持真实 context 的 formDraftCapabilities；applyRequestId 独立于 proposal，宿主须以它关联最终请求指纹，指定本地宿主已按此最小属性链路接入；仍以其真实处理器及部署状态为准。

| 情况 | 状态或典型错误码 |
| --- | --- |
| 目标为空、重名、需要补值或选择依赖不满足 | needs_clarification；TARGET_REQUIRED/VALUE_REQUIRED/SELECTION_DEPENDENCY 等；TARGET_REQUIRED 的 clarificationKind 为 target，其余属性澄清为 property |
| 目录、策略、动作版本或处理器缺失 | unsupported；MISSING_PROPERTY_CATALOG/MISSING_NODE_POLICY/ACTION_VERSION_UNSUPPORTED/MISSING_COMPOUND_HANDLER |
| 属性、类型、保存锁或组合非法 | unsupported；UNSUPPORTED_PROPERTY/SAVED_PROPERTY_LOCKED/PROPERTY_CONFLICT/SEMANTIC_CONFLICT 等 |
| 存储状态及候选状态均无变化 | no_change |

非 ready 修改结果没有执行动作或可应用确认卡。生成校验不授权编辑后的草稿：宿主须复验固定目标、revision、目录与能力、动作版本、before、复制来源、依赖、引用和顺序，在副本运行真实处理器并验证最终候选，全部通过才原子提交。回执和撤销必须反映实际事务；应用仅更新画布，保存另行完成。具体请求和验收见[三端接入说明](../../doc/ai-chat-property-edit-integration.md)。

具体组件属性、类型和复杂结构见[组件目录](./components/README.md)；完整宿主属性核验依据见[属性清单](../../doc/component-property-inventory.md)，其中标为建议的行为不能视作已部署。

模式统一由 `form_generation/modes.py` 解析；查询、复制来源与修改共享范围校验，撤销同样受 PC Flow 实现边界约束。完整默认、非法值及目录范围规则见[动作规范](./actions.md#端与布局模式2026-11-27)。
