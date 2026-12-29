# 下拉单选与下拉复选

本规范记录 `SelectSingle`（下拉单选）和 `SelectMulti`（下拉复选）的专有语义。公共权限、标题、描述、尺寸及 PC Flow 属性操作边界复用[属性规范](../properties.md)，选项身份及实际共用处理复用[选项族规范](./choice.md)。标准名依据 2026-11-30 指定设计器当前磁盘源码；宿主可执行目录独立授权。旧资料的“下拉多选”只可用作识别别名，当前面板标准组件名是“下拉复选”。

## 当前接入状态（2026-12-02）

指定本地宿主已为下拉单选接入23条非暂缓属性语义／54条实际存储操作，下拉复选为25条／59条，全部操作证据已通过。包括适用公共自定义标题、文字、只读显示，以及颜色和本表静态父关系；此前缺少处理器的结论已被本轮补齐。数量仍只走 `selectionLimit` 复合语义，不开放三个底层叶子。创建与已有属性分别按本轮授权校验；query／copy未因写入接入而开放，接口暂缓、2026-12-07确认的三项保存锁例外及PC Flow边界分别适用。完整证据见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。

## 来源与盘点口径

以下为2026-11-30转换时的来源记录，不是当前未接入结论。只读来源根目录为 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend`，核验提交 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`；当时仅 `packages/form-designer/package.json` 有既有用户改动，本轮未修改、构建外部设计器。源码位置以下均相对此根目录。逐项路径、符号、行号和处置放在会话 `files/dropdown-conversion-audit.json`。

- `packages/form-designer/src/configs/component-metas/basic/select-single.meta.ts`：6 个专有键，公共 16 个，合计 22 个唯一面板键。
- `packages/form-designer/src/configs/component-metas/basic/select-multi.meta.ts`：7 个专有键；`sharedProperties.ts` 的 `buildValidationFields()` 额外提供 3 个数量校验键，公共 16 个，合计 26 个唯一面板键。
- 公共 16 项包括身份键 `name`；它不成为普通可写属性。公共 16 项为 `label/enableCustomTitle/customTitle/name/extra/extraType/required/requiredMessage/edit/display/disableManualEdit/hideTitle/readOnlyDisplay/textAlign/labelPosition/size`。
- `custom-complex-option-setter.tsx` 在空白 `options` 面板项内提供“自定义选项”标题。动态配置按存储语义计数：颜色开关、选项名称、设为默认、逐项颜色、状态、关联父字段、父子选项对应；单选额外有“关联目录”，分别为 8／7 项。添加、删除、排序、添加其他、批量编辑是操作入口，不混入属性计数。
- 运行时／隐藏来源另按功能组记录，不与面板键、存储键或 Agent 语义数量相加。新增或修改的规则必须反向指向来源，不能从本地白名单证明完整。

## 专有属性与准确名称

| 组件 | 语义键 | 真实面板名称、位置 | 类型、默认与副作用 |
| --- | --- | --- | --- |
| 两者 | `placeholder` | 占位提示 | 字符串，默认“请选择”；空串为主动清空，不回退默认；reset 恢复默认 |
| 单选 | `allowClear` | 清除按钮 | 布尔，默认 true；只影响可编辑且已有值时的清除入口，运行时清除为 undefined；只读壳层关闭清除 |
| 两者 | `popupMatchSelectWidth` | 下拉菜单宽度限制 | 布尔，meta 与 semantic 目录默认 false；PC Renderer 历史缺失／null 使用 `!== false`，实际回退 true；不能将其误作存储默认 |
| 两者 | `showSearch` | 可搜索 | 布尔，默认 false；按选项 label 搜索；“允许进行搜索”是识别别名；PC 使用布尔化，移动只接受严格 true；不把历史 truthy 值当作普通可写值 |
| 复选 | `selectAll` | 全选功能 | 布尔，默认 false；PC 全选启用且未联动禁用的选项，结果仍受数量校验；不修改默认配置 |
| 复选 | `supportReverseSelect` | 支持反选 | 布尔，默认 true；PC 历史缺失值按 false 合并旧值，移动缺失值按 true；reset 显式写 true。开启允许取消已选项，并在全选菜单提供清空 |
| 两者 | `options` | meta label 为两个空格，setter 内标题“自定义选项” | 保留真实 primaryKey/value、未知键、关联目录与父关系；真实 semantic 目录接收按 primaryKey 的补丁数组，不是完整 options 对象 |
| 两者 | `defaultValue` | “自定义选项”内“设为默认”；目录名称“默认值” | 单选字符串／复选唯一字符串数组，使用业务 value；不能以 label 或序号替代。设置默认自动启用所选项并同步 activeKey；仅同步已存在的 defaultValueConfig |
| 两者 | `enableColor` | 自定义选项／颜色 | 原子同步 `options.isColor` 与顶层 `enableColor`；关闭逐项 color=null；开启须已有明确色值或同批明确补丁，不由 Agent 生成随机色；指定本地宿主已接入专用 handler |
| 两者 | `relatedParentField` | 自定义选项／关联父字段 | 本表既有四类顶层选项字段的静态关系；专用处理器绑定真实父节点 ID/name 与父子业务 value，clear/reset/null 删除关系，未知选项配置保持；指定本地宿主已接入专用 handler |
| 两者 | `relatedField` | 选择关联表单字段 | 本轮恢复PC Flow已有字段set／改绑／clear，getType.type分别为SelectSingle／SelectMulti；复用[两轮真实目录与原子关联](../properties.md#选择关联表单字段)，不在配置阶段执行单选／多选值回填，新增及copy/reset/unset不开放 |

`options` 的“选项名称／状态／颜色”通过同一个 patch 语义修改，`activeKey` 通过默认值语义修改；不开放任意数组路径。真实 semantic 目录每项 patch 仅允许 `primaryKey` 与至少一个 `label/disabled/color`，最多 1000 项；label 非空且不全为空白，最长 200；color 字符串最长 50。新增、删除、改业务 value、重建 primaryKey、迁移关联关系均不由此入口授权。当前写入只接受真实有界补丁数组，旧完整 dataSource 对象修改分支已移除；实际 Schema 对象存储仍读取并保留，不能据此覆盖真实补丁目录。

## 最多选择数

`sharedProperties.ts:512–540` 中开关 `maxCountEnable` 和数字 `maxTagCount` 的面板 label 均为“最多选择数”；数字项并非空白 label，且只在开关开启时显示。`maxCountMessage` 为其下“提示内容”。Agent 用父级／类型消歧为“最多选择数开关”“最多选择数数值”“提示内容（最多选择数）”；不改变存储键。普通“最多选择数”固定映射复合 `selectionLimit`。

- `selectionLimit`：`{count:1–1000整数,message?:最多200字字符串}`；set 同时开启开关并写数量，缺省 message 删除旧提示。clear/reset 不带 value，关闭开关并删除数量／提示，语义快照为 null。unset 拒绝。
- 确认草稿由 Agent 提供 `valueFormat.kind=selection-limit` 和同源中文文案，ai-chat 在现有差异表投影为“是否开启／最多选择数量／提示内容”三行，不修改样式。三行仍对应同一 actionId、一个勾选单位和一次成组提交，不复制动作或目标值。对象表示开启，null 表示关闭；缺失、缺少提示与空提示分别保留未设置和空字符串区别，非法 `{}` 或未知结构原值回退，不猜为关闭。clear/reset 展示关闭及清理数量／提示的结果，实际 payload 仍不带 value。
- 面板底层数字 setter 仅有 min=1，无默认值；对应本地叶子保留有限数值规则，真实复合目录将其收窄为 1–1000 整数。叶子没有本轮目录授权时不能独立操作；reset 无明确数量默认则拒绝，不猜阈值。
- 不能仅开启开关而缺少最终有效数量。默认数组长度及已激活默认项数均不得超过最终上限。默认动作依赖同批选项、复合数量或数量叶子变更；缺选依赖明确阻止。
- 真实宿主 `property-engine.ts` 的数量快照以 maxCountEnable/maxTagCount 是否存在判定，孤立 maxCountMessage 不冒充已存在的数量语义；缺失、false、null 和空字符串须保留 stored 区别。
- `packages/form-renderer/src/validators.ts:130–140` 在 PC 校验选中数组长度，缺少非空自定义提示回退“最多只能选择 N 项”。`maxTagCount` 在组件内的同名局部变量用于标签测量折叠，与此校验属性无关。
- 当前 `packages/form-runtime/src/validation.ts` 没有 SelectMulti 数量分支，移动 Flow/Grid 公共运行时不能据此宣称已有同等数量校验。Agent 属性路径继续仅限 PC Flow。

## 操作与候选状态

| 语义 | set／copy | clear | unset | reset | query |
| --- | --- | --- | --- | --- | --- |
| 单选默认值 | 真实 value 字符串，空串为无默认；copy 需来源读权限及目标选项 | 写空串并清空 activeKey | 拒绝 | 写空串并清空 activeKey | 按本轮读取授权，保留本地存储与有效值区别 |
| 复选默认值 | 唯一 value 数组，空数组为无默认；目标选项与最终数量必须有效 | 写 [] 并清空 activeKey | 拒绝 | 写 [] 并清空 activeKey | 同上 |
| 占位提示 | 字符串 | 写空串 | 仅宿主明确 allowUnset 才允许 | “请选择” | 同上 |
| 清除／搜索／宽度／全选／反选 | 严格布尔 | 仅目录授权时写 false | 仅宿主明确 allowUnset | 清除与反选为 true，其余 false | 同上 |
| 选项补丁 | 真实目录仅 set；不把来源整对象复制为补丁 | 真实目录未开放 | 未开放 | 真实目录未开放 | 真实目录未开放 query，不合成读取授权 |
| 颜色开关 | 需要有界 schema、专用 handler 和明确色值 | 关闭并清空颜色，仅目录授权 | 拒绝无原子同步的删除 | false，原子清色，仅目录授权 | 独立读取授权 |
| 数量复合 | 有界 count/message；copy 需独立授权 | null，关闭并清理 | 拒绝 | null，关闭并清理 | 独立读取授权 |
| 关联父字段 | 本表真实父节点 ID/name 与父子 value；copy 按目标现有选项复验，不迁移 value | 删除 options.relatedParentField | 拒绝，即使 allowUnset=true | null 语义，实际删除关系 | 独立授权；missing/null/false 原快照不合并 |

真实目录默认值 clear/reset 与 meta 都使用单选空串、复选空数组；手工 setter 的单选“取消设为默认”会产生 undefined，二者来源不同。Agent 对本次 semantic 路径采用真实 handler 语义，不将 undefined 持久化或把 null/false 当作缺失。历史 options 原始数组与对象快照均保留形态；颜色迁移需要专用处理，不能擅自把数组改造成对象。

2026-12-07 用户确认下拉单选和下拉复选的自定义选项（options）、颜色（enableColor）、关联父字段（relatedParentField）保存或入库后仍可按既有语义修改；不因 saved、disabledName 或 sourceFieldId 拒绝。显式节点属性锁、节点可写策略、本轮宿主能力与处理器仍须通过。默认值、搜索、全选等不受本次调整影响。默认值设置会同步 disabled=false；选项 patch 明确停用同批默认项时必须拒绝，不能让执行顺序覆盖另一个用户意图。至少保留一个启用选项，默认项不能禁用。候选状态在整批完成后验证，用户确认编辑后的草稿仍须宿主复验。

## 四模式事实

| 模式 | 面板／Renderer 实际行为 | Agent 范围与真实宿主 |
| --- | --- | --- |
| PC Flow | meta 注册编辑 Renderer，`form-renderer/src/index.ts` 另注册 view；标题、描述、只读输入壳层／文本、尺寸、颜色、默认项、父子过滤均有消费 | 语义属性只在本模式；每项仍需目录、节点和 handler 授权。新增允许基础槽位及显式有界 props，两下拉可写交集仍为 label/name/required/placeholder/options |
| PC Grid | 两 meta 均声明 flow/grid，`GridPreview.tsx` 复用 renderField；网格承载标题与单元格样式，面板隐藏 hideTitle/textAlign/labelPosition | Agent Grid 字段与属性操作拒绝；meta 可渲染不扩大授权 |
| 移动 Flow | 两 meta 在 components/index.ts 注册；projection 声明 picker；fields.tsx 分发组件与查看态，index.tsx 创建运行时。抽屉搜索／清除／全选／反选作交互适配；popupMatchSelectWidth 忽略，size/readOnlyDisplay 面板隐藏且只读形式不完整对应 | 字段新增仍需组件与本轮 create 的端／布局授权，限两下拉受控静态键；语义属性修改／查询／复制／撤销拒绝 |
| 移动 Grid | 独立 `MobileGridRenderer.tsx` 将单元格节点交给相同 MobileField 与 meta，保留二维布局／标题／样式；不能用 Flow 投影拒绝 Grid 推断组件不存在 | Agent Grid 拒绝；真实 AI create 目录也不开放 mobile/grid |

PC 单选编辑过滤 disabled，移动单选显示禁用行；PC/移动复选编辑均过滤禁用项，查看保留真实选项文案。移动不消费 linkageDisabled。PC 默认收集 `field-runtime-default.ts` 会在空默认值时回退 activeKey；移动 `collectDefaultValues()` 直接收集非公式 props.defaultValue，不解析 activeKey。PC width 缺失回退、反选缺失回退与 meta 默认不同，须解释历史值，不能改写默认授权。

旧 `docs/agent-rules/pc-to-mobile/components/SelectSingle.md` 宣称移动不支持 Grid，与当前独立 Grid 入口不一致；两组件旧文档称移动无公式执行链也已过时。当前 `mobile-renderer/src/index.tsx` 已接 `function-formula.ts` executor；执行本身依赖真实上下文及接口，Agent 配置仍暂缓。本轮只读记录这些差异。

## 动态、隐藏及接口边界

- “关联目录”只在 radio 形态的单选 setter 内出现，需 DesignerFileAPI 目录接口；保留已有 associateDirectory，配置按约定暂缓。复选不提供此项。
- “关联父字段”从当前 schema.fields 收集 SelectSingle/SelectMulti/Radio.Group/CheckboxGroup，排除自身，输出 parentFieldName/parentFieldLabel/parentComponentId 与 relations。它是当前画布静态配置，无需接口；`_shared/choice_relations.py` 已实现有界 schema、快照、原子模拟、真实父子引用与循环检查，仍需真实宿主专用 handler 授权，不能修改 options patch 夹带关系绕行。
- `relatedParentField` 的对象字段只取真实 `RelatedParentFieldValue`：`parentFieldName/parentFieldLabel?/parentComponentId/relations`；每行仅含 `parentOptionValue/parentOptionLabel/childOptionValues`。本地安全收窄要求 ID/name/relations 完整且 ID 与 name 唯一同指原始快照中既有、本表顶层的四类选项节点。禁止自引用、悬空、重名、循环、嵌套和本批新节点；没有“父字段必须排在前面”的条件。interface 的业务值类型为 string/number，但当前选项处理器只接受真实、唯一的非空字符串身份，历史数字值不进行猜测或字符串化迁移。
- 每个父业务 value 最多一行，每行子 value 唯一且来自当前子选项；标签只用于展示，不按标签猜 value。copy 保留关系内容并对目标实际选项重新校验。关系更改依赖同节点同批 options 动作，缺选拒绝；若新关系只有依赖另一节点本批解除旧关系才能无环，返回 `RELATED_PARENT_DEPENDENCY`，必须先应用解除再建立，不输出无法表示的跨节点隐式依赖。
- 关系设置或删除保留 options 外层未知键、每项身份与未知配置，并按 setter 的 activeKey 同步默认值、启用默认项及已有 defaultValueConfig；颜色按原 options.isColor 同步 enableColor，关闭清空逐项颜色，开启缺明确颜色时澄清且不随机补色。原始数组形态不隐式迁移为复杂对象。即使保存或入库，仍可通过此语义路径修改；显式节点属性锁与宿主能力检查不变。clear/reset/null 都删除关系，快照由存在变为不存在；reset 的 null 内部状态通过专用 matches 与删除后快照等价，不把 null 持久化。
- 新增、删除、添加其他、排序和批量删除涉及身份与引用；setter 有 checkFieldValueUsage 接口和失败保护。现有 semantic patch 仅更新已有项，不开放这些操作，不把 value/primaryKey/nextValueSeed 作为普通配置。
- `functionFormula` 与公式 defaultValue 是共享隐藏执行入口，无下拉 meta 面板；按配置接口依赖暂缓。`monitoredFields/monitoredType` 的本地监控计算仅用于 Calculate/CustomCalculate（`readMonitoredFormulaContent()`），对这两个下拉不适用，不伪造“监控字段”下拉面板。
- 历史 `customOption`、`options.options`、`linkageDisabled`、只读字符串兼容值、内部 value/disabled/readOnly/readonly、style/class 与 Grid presentation 为读取兼容或内部运行态；不新增任意属性写入。
- 移动复选隐藏 `multipleContentDisplay` 只在移动标签工具消费，`wrap` 与其他值回退 `space`；PC 下拉 meta／Renderer 没有该配置，当前 PC Flow 属性范围不开放。

## 接入与验证边界

真实 `property-engine-catalog.ts` 已有 placeholder/showSearch/popupMatchSelectWidth/options/defaultValue，单选另有 allowClear，复选另有 selectAll/supportReverseSelect/selectionLimit。options handler 为 `option-patches.v1`，default handler 为 `select-default.v1`，数量 handler 为 `selection-limit.v1`。2026-12-02批量接入已补齐公共 custom title/readOnlyDisplay、颜色及父子关系，数量底层叶子仍仅由复合语义替代，不单独开放。本地规则存在仍不能合成其他宿主的授权。

真实 create 在 `designer-capabilities.ts` 对两下拉开放面板交集 label/name/required/placeholder/options；当前字段IR支持基础槽位及组件显式有界props，仍不能通过高级已有属性授权扩大新增键、模式、输出协议或动作名。当前值查询与复制按真实 operations，本轮未新增 query／copy授权；真实context→Python→预览／应用／幂等／撤销／Store及逐操作证据见批量接入记录，不把本地 fixture 或源码接入当作真实模型或部署证明。应用、撤销、保存遵循既有单一 actions 契约。

`tests/test_dropdown_conversion.py` 以手写源面板清单验证公共／专有映射、准确名称、公开编译、model_context、reference、补丁身份保留、单选空串与复选空数组、缺失/null/false、默认自动启用、保存后属性修改与其余节点／能力锁、数量最终依赖和四模式拒绝。`tests/test_choice_relation_conversion.py` 另外从真实 interface 手写字段全集，验证四组件的关联父字段名称、知识、公开编译、原子副作用、clear/reset/unset/copy/query、缺 handler／保存锁、父子身份、循环、嵌套与缺选依赖。两下拉本地语义数分别为 24／29，包含此前暂缓、本轮明确恢复的 relatedField 和仅 fixture 授权项，不能解释为真实目录全部已部署；面板来源数仍为 22／26。测试授权与真实目录差异显式区分。
