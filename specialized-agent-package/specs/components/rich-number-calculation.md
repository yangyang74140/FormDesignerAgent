# 富文本、编号与运算组件

2026-12-02 更新：三类已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)，Calculate不开放required。下文十种／七槽位／未接入为此前转换时点，最新接入与验证见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。本地编号来源／日期／前后缀不属接口暂缓；安全静态HTML用户决定见本页RichText章节，函数公式及监控暂缓独立保持。

核验日期：2026-12-01。只读设计器为 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend`，HEAD `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b`，核验时工作区无改动。Schema 身份分别为 `RichText`（富文本）、`SerialNo`（编号）、`Calculate`（PC 面板“运算组件”，移动 meta“运算”）；历史 `CustomCalculate` 仅是外部兼容渲染身份，本次不另注册。

来源入口：`packages/form-designer/src/configs/component-metas/basic/rich-text.meta.ts`、`advanced/serial-no.meta.ts`、`advanced/calculate.meta.ts`；公共组合来自 `modules/property-panel/sharedProperties.ts`，Grid 过滤来自 `gridLayoutPropertyRules.ts`。不复制 Renderer、DOM 或源实现。

2026-12-02 三类已登记基础新增：RichText 为 label/name/required/placeholder，SerialNo 为 label/name/required，Calculate 为 label/name；真实模板创建空编辑器、编号或计算占位，不生成真实编号、公式或计算结果。字段七槽位不扩展，早期“仅属性登记”记述为历史阶段。原始新增、转换和原始 props 更新不能代替语义处理器。说明不要求读取授权；查询、复制、修改和撤销仍要求真实宿主能力，属性操作继续仅 PC Flow。协议和单一 actions 草稿不变。

来源全集按组件与独立来源键对账208项（富文本68、编号73、运算67）：63项本地完成但外部未接入、137项有意排除、8项当前约定暂缓，未处理0项。语义规则数分别23、27、18，共68；来源键计数同时包含身份、隐藏、运行时和过滤候选，不等同可写面板项数量。8个暂缓来源项为三类各自的functionFormula/defaultValueConfig，以及Calculate的monitoredType/monitoredFields。已有节点name不可写、Calculate被排除公共项、无面板relatedField和内部/派生键均在排除类，不误报为接口暂缓。

## 公共组合与身份

富文本和编号组合15项真实公共语义：字段标题、自定义标题、自定义标题文字、描述信息、描述显示方式、必填、提示内容（必填）、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。`Calculate` 的 meta 明确排除必填、提示内容（必填）、编辑、禁止手工编辑、只读显示，剩余10项；不能因为其他数值组件有这些键就重新开放。

数据库字段名称 `name` 保留身份保护；已有节点不可修改，中文名不能绕过。三类均无 `relatedField` 面板入口，排除该通用配置，不继承全部公共字典。节点 ID、identifiers、componentName、运行时注入、布局单元格和内部样式不作为属性写入。

普通公共规则复用现有定义：标题50字，描述200字，权限通过 access helper；自定义标题文字依赖最终开关，描述显示方式按公共规则不因表单级配置、保存或入库限制局部配置，标题对齐／位置 unset/reset 恢复继承。组件专有项未声明保存锁，不能套用数字组件的小数位数保存锁；宿主明确锁定仍生效。

## RichText：7项面板专有配置与隐藏公式知识

| 语义／存储键 | 面板标准名 | 类型、默认、操作与实际语义 |
| --- | --- | --- |
| placeholder | 占位提示 | 字符串，默认“请输入”，兼容“占位符”；clear 空串，reset 默认 |
| defaultValue | 默认值 | 直接静态 HTML 字符串，默认空串；不使用 mode/value。set/copy 归一空 p/div 段落，clear/reset 空串，unset 拒绝；需静态 HTML 专用 handler 和字符串 schema，不复用模式默认值 handler |
| contentHeight | 内容高度 | 有限数值 >=0，默认300，px；面板没有整数精度或最大值，0及小数合法，不接受CSS字符串 |
| autoHeight | 允许高度自撑 | 布尔默认false；保留内容高度配置，不改正文 |
| autoFocus | 自动获取光标 | 布尔默认false；仅可编辑时请求聚焦，移动浏览器可能限制 |
| pasteConfig | 粘贴设置 | original保留源格式／clean不保留格式／text只粘贴文本；默认original，不改已存正文 |
| enableLinkParser | 识别链接 | 布尔默认true；“解析超链接”为识别别名，纯文本只读展示识别http/https，不修改存储 |

HTML 为真实setter配置值，不执行公式、不从字符串推测节点ID，不请求远程上传。2026-12-02 用户明确选择“安全静态HTML”：默认值现经 `_shared/safe_html.py` 拒绝式校验，危险或不支持内容整批返回 `RICHTEXT_UNSAFE_HTML`，不strip、不改写为纯文本、不交付部分动作。set/copy/reset共用规则；clear使用专用空串，不采纳宿主任意clearValue；不等于服务端审核或运行时渲染链已重构。原空p/div段落归空行为保留，安全非空原字符串原样传递。

安全子集为p/div/span、h1–h6、strong/em/b/i/u/s/strike、ul/ol/li、table/thead/tbody/tfoot/tr/th/td/caption/colgroup/col、blockquote/pre/code、br/hr、a/img、sub/sup；严格嵌套和闭合，void仅br/hr/img/col。属性必须带引号且不得重复，仅全局style/title，加a的href/target/rel、img的src/alt/width/height、单元格colspan/rowspan、ol.start及col.span/width。拒绝on*、脚本／iframe／SVG／表单／未知标签、注释、声明、处理指令、无引号属性及不完整结构。

style仅显式颜色／背景色、对齐、字重／字形／装饰、受控字体族、字号、宽高、行高、垂直对齐、white-space、margin/padding、border-spacing/collapse及有界语法border。长度为非负px/pt/em/rem/%或0（宽高可auto），颜色限定命名集合、hex或合法rgb/rgba；完整精确枚举见safe_html.py。拒绝未知CSS键、重复声明、反斜杠转义、注释、url/expression/变量／@规则等，不让编码绕过属性值校验。

链接href只允许显式http/https/mailto/tel，图片src仅http/https；不允许相对／协议相对、data/javascript/file、URL账户密码、空白控制字符、反斜杠或危险百分号编码。属性先HTML实体解码校验，安全原文不重编码；target仅_blank/_self，rel限noopener/noreferrer/nofollow。该路径仅配置，不访问URL、不保证图片来源授权或链接目的站点安全；文件选择／上传仍按接口约定暂缓。新增静态props不开放默认HTML，不能借原始新增绕过。Renderer 的图片上传需要文件接口与 formId，这是上传阶段依赖，不作为普通静态内容和展示配置前提。默认值 setter 本身只有静态编辑器，没有上传图片菜单；图片来源扩展需真实选择/上传上下文，不能伪造文件凭据。

历史 `defaultValueConfig=formula` 会让共享公式链读取静态默认内容，候选校验明确拒绝这类改写并说明宿主需先处理兼容配置。`defaultValueConfig=undefined` 或 `enableDefaultValue=false` 虽不会阻止富文本运行时读取内容，但真实 `form-schema/src/default-values.ts:sanitizeSchemaDefaultValues` 在保存/导出时会删除该默认值（`designer-form.ts`、`export-utils.ts` 均调用）。这类历史关闭状态下，非空静态默认内容明确拒绝 `RICHTEXT_DEFAULT_SHADOWED`，清空仍允许；Agent不暗改隐藏模式。隐藏 `functionFormula` 由共享运行时扫描，登记知识但按约定暂缓，全部 set/clear/unset/reset/copy 拒绝。默认值公式对象、mode/value 对象和 `__FORMULA__` 标记不能借静态默认值入口绕过。

PC `RichTextField` 编辑、只读和 `RichTextFieldView` 查看均有独立处理；PC `value ?? defaultValue` 对 null 与移动端仅 undefined 回退存在差异；显式空串保持空内容。Agent不修改当前业务值，也不将模板默认值冒充本地 stored。

## SerialNo：11项面板专有配置与隐藏公式知识

| 语义／存储键 | 面板标准名 | 类型、默认与语义 |
| --- | --- | --- |
| numberingOptionType | 编号选项 | serialNo统一编号／option根据选项组件；默认serialNo，option依赖最终有效来源 |
| numberingOptionComponent | 选项组件（编号选项） | 面板原标签为空白、placeholder“请选择选项组件”；字符串name，默认空；仅当前主表SelectSingle或Radio.Group，排除自身/子表，不是远程目录 |
| dateOptionComponent | 日期选项 | systemDate系统日期／dateComponent日期组件，默认systemDate；实际改变时原子删除repeatCycle |
| dateOptionType | 日期组件（日期选项） | 面板原标签为空白、placeholder“请选择日期组件”；字符串name默认空；仅当前主表DatePicker，不接受TimePicker或节点ID，不修改来源必填/格式 |
| dateRuleType | 日期规则 | 空串无日期前缀；year年／yearMonth年月／yearMonthDay年月日；clear/reset空串，实际改变时原子删除repeatCycle |
| repeatCycle | 重复周期 | meta没有默认键；空串停用，缺失的当前有效值由宿主提供；year年／month月／day日；仅系统日期，日期规则年只允许年、年月允许年/月、年月日或空规则允许全部；clear/reset空串 |
| numberOfDigits | 编号位数 | **字符串**1–10，新建模板/重置“5”；历史缺失时两端设计预览实际回退“1”，query保留stored缺失、有效值来源default，不拿模板冒充历史值；变更时原子约束既有startingNumber到1至10^位数-1；非法旧值回到1 |
| startingNumber | 起始编号 | 有限数值>=1且不超过最终位数上限，默认1；面板未声明整数精度，允许小数，设计预览向下取整 |
| connector | 连接符 | 字符串默认“-”；clear空串表示直接拼接，reset“-” |
| prefixConditions | 前缀 | 1–2条有界条件，默认一条空项；顺序保留，需专用handler |
| suffixConditions | 后缀 | 与前缀相同结构和操作 |

前／后缀接受且仅接受 `{type:字符串,value:字符串,label?:字符串}`：常量 type=constant（识别别名“常量”），label只能“常量”或缺省；本地字段项的type为当前主表真实name，value为空，label与真实来源标题一致；空项type/value为空且无标签内容。清空/reset为 `[{type:"",value:""}]`。不截断超限数组，不接任意JSON、脚本、公式、伪造ID或标签。对引用检查类型、唯一性、自身、子表与SerialNo之间的循环；权限读取的是当前完整Schema，不修改来源节点。

来源证据为 `canvas-field-select-setter.tsx` 与 `serial-no-condition-setter.tsx`：都从 `useDesignerStore().schema` 收集当前画布字段，没有接口目录调用。不能把“编号由后端生成”错当本地规则配置需要接口。未发现本组件远程“规则ID选择”属性，不编造此键；隐藏函数公式仍暂缓。

位数、日期选项、日期规则、来源引用、前后缀须真实专用处理器和有界schema；通用 `scalar.v1` 不能完成派生影响。原状态快照分别包含位数+起始值、日期选项/日期规则+重复周期，缺失键不填模板；查询/复制的有效值仍为所选属性标量。候选副本模拟位数→起始值、日期配置→重复周期；同批显式起始值须在位数之后，显式重复周期须在日期配置之后，生成 dependsOn；缺选依赖或逆序被覆盖的显式意图整批拒绝。来源模式依赖同批来源选择，保持真实动作顺序。前后缀保存来源标签，现有hooks无法表达跨节点选择依赖；同批改动来源标题明确拒绝 `SERIAL_REFERENCE_BATCH_CONFLICT`，需先完成标题修改再生成条件提案。

面板 linkage 根据 changedKey 清理周期；Agent 对有效值确实改变的日期操作执行清理，同值动作不制造额外清理。真实宿主接入应与此语义保持一致。只生成配置动作，不生成业务编号，不改已有字段值；PC编辑/只读无值显示“数据创建后生成编号”，PC查看空值“-”；移动设计态预览不要求PC的onChange为空条件。

## Calculate：5项静态专有配置与3项暂缓知识

| 语义／存储键 | 面板标准名 | 类型、选项与依赖 |
| --- | --- | --- |
| precision | 小数位数 | 整数0–15，SelectSetter真实选项0…15，默认0；无本地保存锁 |
| showAmountInUppercase | 金额大写 | 布尔默认false |
| amountInUppercase | 大写显示位置 | inner输入框内／outer输入框外，默认outer；依赖最终金额大写开启 |
| amountInUppercaseInnerMode | 大写在输入框内时 | uppercaseOnly仅展示大写／numberAndUppercase同时展示数字和大写，默认后者；依赖金额大写和最终位置inner，动作依赖保持 |
| thousandsSeparator | 千分位 | 布尔默认false；保留“千位分隔符／千分位分隔符”识别别名 |
| monitoredType | 监控类型 | number数字／date日期，默认number；切换会清理monitoredFields但保留functionFormula，按当前约定监控配置整体暂缓，全部写操作拒绝 |
| monitoredFields | 监控字段 | setter从当前Schema收集数字／日期／子表字段并构造表达式；按用户明确约定暂缓。来源本地不能误报为所有步骤都需要接口，但不因此解除暂缓 |
| functionFormula | 函数公式 | PublicFormulaSelector经getPublicFormulaPage/getPublicFormulaById取公共公式目录和详情；全部写入暂缓，不接受手填ID、公式串或任意JSON |

普通数字结果才使用精度、千分位和金额大写；日期结果按字符串展示；存在非空 functionFormula.formulaContent 时结果原样展示并跳过普通数字格式化。静态展示配置允许在这类节点保存，明确说明当前未生效，不编辑或执行已有公式。PC CalculateFieldView 查看原样字符串，与移动查看保持格式化存在差异。

## 四种端与布局

| 模式 | 真实面板与运行时证据 | Agent操作 |
| --- | --- | --- |
| PC Flow | 三meta均field、Flow/Grid；PC index注册编辑与查看。富文本整行；编号只展示；运算由runtime驱动结果 | 本地语义属性可编译，仍需真实目录/handler/节点授权 |
| PC Grid | GridPreview经renderField调用已注册PC字段；标题由单元格承担，三类的hideTitle/textAlign/labelPosition在面板按full档隐藏 | 全部属性修改/查询/复制/撤销保持Grid拒绝 |
| mobile Flow | components/index、projection、fields、fieldAccess及对应meta接线。移动面板复用PC属性，仅全局隐藏size/readOnlyDisplay；Calculate meta标题为“运算” | 全部属性操作保持mobile拒绝；知识说明可解释已登记规则 |
| mobile Grid | 独立MobileGridRenderer经MobileField使用相同移动组件，单元格独立标题和access路径；不能用projectFlowToMobile拒绝Grid推断独立Grid不存在 | 全部属性操作保持mobile/Grid拒绝；不扩大模式授权 |

2026-08移动映射文档中的“Grid不支持”和部分旧属性白名单说明，反映Flow投影边界，不覆盖当前独立MobileGridRenderer和当前PropertyPanel。以上按现有源码分别核验；外部文件保持只读。

## 本地实现与外部接入

真实 `property-engine-catalog.ts:createPropertyDefinitions()` 当前只登记Input、Input.TextArea、NumberPicker、DatePicker、TimePicker、SelectSingle、SelectMulti；没有本组三类目录，`property-engine.ts` 也没有富文本静态默认值及编号原子/引用处理器。因此本地fixture授权通过只能证明Agent编译、模拟与拒绝，不能证明真实宿主可应用或已部署。需由宿主后续注册语义目录、准确handler、编辑后草稿复验与当前值来源，再按独立应用幂等、撤销、保存契约验证。

隐藏 `functionFormula` 和Calculate监控项在组件hooks拒绝全部写入。三份同名定义以 `DEFERRED_EXTENSION_ACTIONS` 局部声明 `form.set_formula`，通用入口按真实目标调用 `ComponentRules.validate_extension(action)` 并返回 `CONFIGURATION_DEFERRED`。`form.upsert_linkage` 同样拒绝借未登记联动配置暂缓公式/数据来源；SerialNo已实现的本地来源和面板专用联动仍走属性处理器。`form.set_validation` 使用独立 `UNSUPPORTED_EXTENSION_ACTIONS` 声明，因本组没有已核验独立额外规则处理器而返回 `UNSUPPORTED_CAPABILITY`，不归为接口暂缓；Calculate面板另已明确排除人工校验项。声明仅作用本组三组件，旧组件入口不受此声明影响。

针对回归为 `tests/test_rich_number_calculation_conversion.py`：16项公开compile测试覆盖静态项、完整中文名/枚举、非法类型、原状态false/0/空串、历史默认来源、专用handler、日期/位数联动与最终候选、引用/环/子表/来源标题冲突、依赖缺选、保存策略锁、全部暂缓操作、原始props绕过、知识说明、四模式和真实目录缺口。通用公式/联动/额外校验分别覆盖nodeId、fieldId、useSelection、targetFieldId、fieldRef五种目标定位，公式/联动断言 `CONFIGURATION_DEFERRED`、额外校验断言 `UNSUPPORTED_CAPABILITY`，均检查输入无突变。外部测试仅阅读证据，本次不执行外部构建、不改外部仓库、不打包发布。
