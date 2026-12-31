# 单选框与复选框

本文描述 `Radio.Group`（单选框）与 `CheckboxGroup`（复选框）的本地 Agent 规则，依据指定设计器 2026-11-30 当前源码核验。组件身份保持 Schema 原值；`RadioGroup` 只是 Python 文件名，不是 Schema 类型。两者为内联选项组，不能按下拉组件复制占位提示、搜索、菜单宽度、全选、选择数量限制或卡片样式。

## 2026-12-02 Radio.Group 本地宿主接入

经用户授权，指定设计器已接入 `Radio.Group` 基础 Flow 创建及20条非暂缓 PC Flow 属性（公共15条、排列方向、选项补丁、单选默认值、颜色、静态关联父字段）。同日后续批量接入也已补齐 `CheckboxGroup`：21条非暂缓属性、49条实际存储操作；单选框47条操作，两组均有真实目录、节点授权和专用处理器，不再是“整个组件目录未接入”。以下2026-11-30来源记录仅保留历史时点。2026-12-07 用户确认自定义选项、颜色、关联父字段保存或入库后仍可按既有语义修改；本地不再对此三项施加 saved／disabledName／sourceFieldId 锁。唯一身份、before、依赖、最终候选和原子应用不放宽；显式节点属性锁、本轮能力与处理器授权仍生效。已有 options 仅语义补丁，原始普通修改不重建选项，删除被父关系引用的字段拒绝。父关系使用本表真实唯一字段及业务值，无接口依赖；颜色不随机生成或迁移历史数组。接口暂缓仍保留；新增按[受控创建矩阵](./README.md#2026-12-02-受控创建矩阵)独立校验，不以已有属性授权补权。

真实 context→Python→Store、预览／应用／幂等／撤销及不保存回归见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-radiogroup-宿主授权接入)。需加载更新宿主并发最新 context；未部署，当前完整类型检查和构建受既有聊天包 loading 子入口缺失阻断，不把单项通过当作可发布构建。

## 来源与接入边界

> 本节的2026-11-30来源核验记录不是当前授权结论。2026-12-02批量接入后两组均已接入；当前已有属性语义数分别为20／21，实际存储操作47／49条全部通过。每轮请求仍须验证真实 capabilities 和节点策略；历史未接入不构成一律拒绝的依据，本地验证也不代表线上部署。

只读来源根目录为 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend`，当前提交 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`；调查开始时仅 `packages/form-designer/package.json` 已有未提交改动。本次未写入或构建设计器。

- `packages/form-designer/src/configs/component-metas/basic/radio-group.meta.ts` 的 `radioGroupDef` 与 `checkbox-group.meta.ts` 的 `checkboxGroupDef`：身份、中文名、默认模板和 Flow/Grid 声明。
- `modules/property-panel/sharedProperties.ts` 的 `composeFieldProperties`：完整来源有公共 16 个面板键（BASE 6、LAYOUT 8、适用校验 2）。单选框另 3 个键 `direction/options/relatedField`，复选框另 4 个键（再有 `supportReverseSelect`），合计 19／20 个唯一面板键。隐藏或条件项仍计入。
- `configs/setters/custom-complex-option-setter.tsx` 的 `resolveComponentType/emitItems/changeColor/RelatedParentField`：动态颜色、默认值、选项身份、关联目录及父子关系；面板 `options` 的 label 实际为空白，setter 中的标准分组标题是“自定义选项”，颜色子项为“颜色”。默认项勾选属于该 setter，没有独立默认值面板行。
- `packages/form-renderer/src/fields/{RadioGroupField,CheckboxGroupField}*.tsx`、`optionUtils.ts`、`field-runtime-default.ts`：PC 编辑、只读、查看、选项过滤和默认值。
- `packages/mobile-renderer/src/components/{radio-group,checkbox-group}/`、`components/index.ts`、`projection.ts`、`fields.tsx`、`index.tsx`、`MobileGridRenderer.tsx` 及 `packages/mobile-preview/src/MobilePreviewRenderer.tsx`：移动注册、公共分发、Flow 与独立 Grid 入口。
- `packages/form-runtime/src/index.ts` 与 `validation.ts`：静态默认值、必填、公式与计算配置的范围。
- **历史快照（2026-11-30）**：当时创建和属性目录均未登记两组。**当前（2026-12-02批量接入后）**指定本地宿主已分别为两组登记创建、属性及专用处理器；证据见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。不能由通用适配器、历史结论或测试 fixture 代替每轮真实授权。

来源逐项对账保存在本会话 `files/choice-groups-conversion-audit.json`；独立回归 `tests/test_choice_group_conversion.py` 的面板全集直接转录来源，不由 `property_names()` 生成预期。测试 fixture 明确只授权本地规则验证，不表示真实目录支持或已经部署。当前本地语义登记数量为单选框 21、复选框 22；面板 `name` 有意保护，动态默认值、颜色和关联父字段各有独立语义，数量口径不同。

## 公共属性与专有规则

公共标题、描述、权限、必填提示、尺寸、只读显示、标题位置与对齐复用[公共属性规则](../properties.md)。数据库字段名称仅在新增时按命名规则表达，已有字段的 `name/id/identifiers` 不可普通修改。描述／自定义标题等依赖不因组件登记放宽。

| 属性／标准中文名 | 单选框 | 复选框 |
| --- | --- | --- |
| `direction`／排列方向 | `horizontal` 横向排列、`vertical` 纵向排列；默认 horizontal | 相同 |
| `options`／自定义选项 | 按真实 primaryKey 修改文字、启用状态、颜色；保存后仍须专用 schema/handler | 相同 |
| `defaultValue`／默认值 | 真实业务 value 字符串，空串表示无默认项 | 唯一字符串 value 数组，空数组表示无默认项 |
| `enableColor`／颜色 | 专用处理器成组同步 `options.isColor/enableColor`，默认 false | 相同；meta 顶层虽未直接给值，默认复杂选项 isColor=false，Renderer 回退 false |
| `supportReverseSelect`／支持反选 | 无此属性 | 布尔，默认 true；false 时用户交互只能追加选择，不能取消 |
| `relatedParentField`／关联父字段 | 从当前真实 Schema 选择父字段并配置父子 value 关系；专用有界 schema/handler | 相同，不属于远程关联字段配置 |

排列方向只写现代 `direction`。PC 与移动 Renderer 先看 direction=vertical，再兼容 `radioGroupItemDirection/checkboxGroupItemDirection/itemDirection=ver`。因此遗留 ver 会遮蔽新 horizontal；本地 set/reset/copy 的最终候选明确澄清 `DIRECTION_SHADOWED`，不删除未知历史配置或交付无效动作。遗留键不成为新的可写语义。

反选是取消已选值的行为开关，不是“全选”或“反向选中全部”；本地只接受真实布尔，不沿用 Renderer 对旧字符串／数字的宽松回退作为新写入类型。

## 选项、默认项与颜色

选项主体复用 `_shared/choice.py`，两组件只显式选用真实适用的规则。指定本地宿主已为两组接入 `option-patches.v1`，使用 `[{primaryKey,label?,disabled?,color?}]`；默认值、颜色、父关系分别走真实专用处理器。其他宿主仍需单独声明两组能力，不能因为下拉 handler 存在就合成分组授权。

- options 快照支持真实数组或 `dataSource` 对象，保持原形态、顺序、`primaryKey/value`、未知键、`nextValueSeed` 和关系数据。补丁只引用已存在的唯一 primaryKey，不新增／删除选项；数字编码迁移只按[option-patches.v2](./choice.md#生成与修改的选项形态)的真实授权与完整校验执行。当前写入只接受有界补丁数组，旧完整对象修改分支已移除，存储对象形态不授予整包覆盖权限。历史 `customOption/options.options` 虽被 Renderer 读取，本地属性处理器缺少安全快照时明确拒绝，不自动迁移。
- 设置默认值仅接受真实业务 value，不以标签、序号或猜测 ID 代替。选中项同步 `activeKey=true` 和 `disabled=false`，其余项清激活；仅当快照原有 `defaultValueConfig` 时同步 custom/undefined。单选最多一项；多选不重复；不能停用默认项或把所有选项停用。
- 单选 clear/reset 删除局部 defaultValue，并清空激活项；复选 clear/reset 写 `[]`，并清空激活项。unset 不适用；set/copy 新值只在 payload.value，clear/reset 不带 value。
- `enableColor` 需要 handler/schema，保存后仍可按语义修改。标准 `dataSource` 对象开启时保留已有合法色值；编译器仍对缺色返回 `OPTION_COLORS_REQUIRED`，不复制设计器随机配色行为。2026-12-30已有单选框的规划／生成可按下节确定性补齐缺色并先提交同批 options 补丁，复选框不因此扩权；颜色动作依赖补丁，用户缺选依赖时阻止。关闭同步两个开关且逐项 color=null。历史数组迁移缺专用处理器时拒绝。
- 默认值、颜色和关联父字段均依赖同批 options。最终候选、勾选依赖、before 与 sourceSnapshot 都由公开编译链校验。复制默认值仍需目标真实 value 与来源读取权限；知识说明不需要读取当前值许可。

自定义选项、颜色和关联父字段在字段保存或入库后仍可按语义修改；本轮宿主授权、节点显式属性锁和专用校验仍生效。新增保留基础槽位并允许各组件显式有界 props：单选框附加 options，复选框附加 direction、supportReverseSelect、options，两个分组不使用 placeholder。颜色、默认值及父关系未开放为新增 props，不在新增后追加修改新节点绕行；完整键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)。通用原始动作的能力不能冒充完整语义处理器的保存锁或引用检查。

## 单选框配色生成与中文颜色（2026-12-30）

本次仅调整**已有 `Radio.Group`** 的需求规划／逐组件生成，不改变 `option-patches.v1/v2`、`choice-color.v1`、profile／指纹或最终动作。开关处理器本身仍要求每项已有明确色值，不能依靠模拟器暗中补色；原始仅开关输入缺色时照常 `OPTION_COLORS_REQUIRED`。新增、其他选择组件、历史数组迁移和动态条件着色不因本次开放。

1. **仅开启**：先保留已有合法颜色，只为缺失、null或空白颜色项按下列规则补齐。缺色建议是静态提案，不是运行时规则。用户要求重新配色时，模型对全部真实选项生成明确颜色补丁；用户指定的颜色或业务规则始终优先。未完成的其他选项编辑先生成，再据实际候选补齐，不冻结或覆盖尚未解释的文案要求。
2. **业务语义优先**：对已登记常见状态完整名称匹配，不用“通过”等子串误配“不通过”。成功、通过、完成、合格、正常、批准及对应已完成状态为 `#52C41A`；失败、拒绝、驳回、不通过、未通过、异常、错误、不合格为 `#FF4D4F`；待处理、处理中、待审批、审批中、待审核、审核中、待办、进行中、待完成为 `#FAAD14`。
3. **顺序回退**：没有上述完整状态语义时，按本轮真实选项的原始零基下标循环 `#1677FF / #52C41A / #FAAD14 / #722ED1 / #13C2C2 / #EB2F96 / #FA8C16 / #2F54EB`，无随机数。业务规则需要语义解释时模型保留要求并产生明确补丁；不擅自改选项标题、编码、顺序或默认项。
4. **中文转色值**：精确的基础名称（可带“色”）确定性映射。红 `#FF0000`、绿 `#008000`、蓝 `#0000FF`、黄 `#FFFF00`、橙／橘 `#FFA500`、紫 `#800080`、粉 `#FFC0CB`、黑 `#000000`、白 `#FFFFFF`、灰 `#808080`、棕／褐 `#A52A2A`、青 `#00FFFF`、天蓝 `#87CEEB`、浅蓝 `#ADD8E6`、深蓝 `#00008B`、浅绿 `#90EE90`、深绿 `#006400`、深红 `#8B0000`、浅灰 `#D3D3D3`、深灰 `#A9A9A9`、金 `#FFD700`、银 `#C0C0C0`。明确合法 `#RGB / #RRGGBB / #RRGGBBAA` 原串保留。模糊色调先业务澄清，不猜测具体色值；未知名称、非法色值不得直接进入可执行提案。
5. **同批依赖**：明确给选项配色而未要求关闭时，在规划范围加入 `enableColor=true`；实际颜色只在 `options` 的真实 `primaryKey` 补丁中。Python已确定的补丁在模型遗漏时可补回，模型提供冲突值仍拒绝；补丁先于开关，开关依赖补丁，缺选依赖不能应用。只关闭则沿原 set false／clear／reset，不生成补色；关闭与明确颜色补丁冲突仍拒绝。

编译保留 `options` 和 `enableColor` 的本轮独立授权、节点显式锁、合法补丁、前置快照、数字编码／入库迁移保护、原始未知配置、关系及整批候选；不使用原始整包更新绕行。用户仍须确认应用，宿主复验、原子提交、撤销和独立保存不变。现有核心回归覆盖注册链规划→串行任务→整批交付、语义与顺序配色、中文转换、已存色保留、真实身份及依赖、授权与迁移拒绝。本地Mock不等于真实模型、宿主Apply或部署验收。

## 四种端与布局组合

| 模式 | 面板与设计／运行事实 | 当前 Agent 操作范围 |
| --- | --- | --- |
| PC Flow | 19／20 个完整面板键；自定义标题文字依赖开关，必填提示依赖必填；编辑过滤 disabled 选项，脏值剔除；只读／查看可显示保留值的文案和色标；方向和反选生效 | 本地生成／语义规则已登记；指定宿主两组均已接入创建和已有属性，非暂缓语义分别为20／21条；每轮仍校验目录、节点和处理器。 |
| PC Grid | meta 声明 flow/grid，Grid 单元格复用 PC Renderer／ViewRenderer；标题格承载标题。面板隐藏 hideTitle/textAlign/labelPosition，选项及专有方向仍存在 | 字段 IR、原始生命周期、语义修改／查询／复制／撤销仍明确拒绝 Grid |
| mobile Flow | 独立 meta 注册同一 componentName，projectFlowToMobile 分发内联 Renderer，公共 MobileField 处理权限、描述、错误和查看。面板隐藏 size/readOnlyDisplay；真实 relatedField 白名单目前放行两组。方向和复选反选已适配 | 本地基本字段生成按实际能力；语义操作仍只 PC Flow，不据移动可渲染开放修改 |
| mobile Grid | 直接 Flow 投影拒绝 Grid，但存在独立 MobilePreviewRenderer → projectGridSchemaToMobile → MobileGridRenderer → MobileField → 同名 meta Renderer；二维标题／内容格、对齐、描述独立管理 | 明确拒绝 Grid 生成和语义操作；独立 Renderer 不构成 AI 应用能力 |

移动旧组件映射文档仍写“Grid 不支持”，与当前独立 Grid 预览入口有时点差异；本次按当前源码记录独立路径，未修改外部文档，也未声称执行过外部测试。移动查看按全选项解析文案，PC ViewRenderer 经父字段过滤；移动不消费 PC `linkageDisabled`，也不消费 size/readOnlyDisplay 的 PC 变体。

PC `field-runtime-default.ts` 对两组空 defaultValue 回退启用的 activeKey。复选 PC 编辑还保留清空抑制回退状态。移动公共 runtime 只收集显式 defaultValue，明确 `[]` 不回退激活项；移动复选值未初始化时可回退非空 schema 默认值。不能从 PC 默认项回退推广移动等价性。

## 暂缓、保护与隐藏来源

- `relatedField`／选择关联表单字段：本轮用户恢复PC Flow已有字段set／改绑／clear，getType.type分别为原始 `Radio.Group`／`CheckboxGroup`，不转别名。共享两轮原生澄清、可信目录与节点／根relatedFields原子同步，见[公共关联规则](../properties.md#选择关联表单字段)。新增、copy/reset/unset仍拒绝；fixture远程标记不构成真实目录证据。
- `options[].associateDirectory`：单选 setter 可关联知识库目录，配置经 `DesignerFileAPI.getMoveTreeList`；复选 setter 不提供该入口。按接口依赖约定暂缓新增配置，既有值保持不变。
- `relatedParentField`／关联父字段：本地通过共享 choice 规则独立实现，存储在 `options.relatedParentField`。setter 从当前 schema 收集四种选项组件，排除自身，配置不依赖远程接口；普通 `relatedField` 的远程来源选择与本表 `relatedParentField` 是独立语义，前者本轮恢复不改变后者权限或处理器。本地复验真实父节点、唯一字段身份、父子 option value、循环引用、默认项与最终候选；`clear` 删除局部关系，`reset` 的 null 和显式 set null 也归一为删除，保留 before 的真实存在性。仍需宿主为两个分组分别开放专用有界 schema/handler 与操作；2026-12-02指定本地宿主已为两组分别接入并验证 set/clear/reset，未因此新增 query/copy 授权。既有关系在其他选项补丁中原样保留，不通过完整 options 对象夹带修改。
- `defaultValueConfig=formula`、`functionFormula`：两个组件没有独立公式面板行；共享 runtime 可扫描公式配置。公式对象不是单选 value 或多选数组，按用户决定暂缓配置，不新增任意 JSON／脚本入口。移动旧映射文档的“没有公式执行链”不代表当前公共 runtime 完全没有公式 executor。
- `monitoredFields/monitoredType`：共享 runtime 的 readMonitoredFormulaContent 仅 Calculate/CustomCalculate 使用；两组无对应面板 setter，是不适用来源，不把“监控字段”猜成分组可写属性。
- `primaryKey/value/name/id/identifiers` 为身份，`nextValueSeed` 为宿主分配内部状态，`linkageDisabled` 是运行时联动标记；CSS/class/style、Grid 注入键、当前 value/disabled/readOnly/onChange 等运行时参数有意排除。标准 `direction`、选项颜色、默认项仍有本地规则，不因外部缺目录而跳过。
- 两组没有远程搜索／分页／remote options 的普通面板与组件实现。若用户要求新增远程来源、卡片样式、全选或选择数量上限，明确拒绝，不能把其他组件属性拼进可执行批次。

知识说明复用全部已登记属性的名称、枚举、默认和限制；当前值读取、复制来源与撤销仍需原有权限、revision、事务和 PC Flow 门禁。输出继续采用单一顶层 actions 及既有动作／确认契约；本地验证不等于三端接入、真实模型或部署验收。
