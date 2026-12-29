# 级联选择 CascaderSelect

2026-12-02 更新：已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)，实际接入验证见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文仅属性／七槽位／目录缺失为此前时点；本地树和默认路径不属接口暂缓，但创建不直接传复杂树／默认，已有属性走专用语义。

2026-11-30 按指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 当前磁盘源码核验，HEAD 为 `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`，仅 `packages/form-designer/package.json` 有原有未提交改动。外部项目保持只读。真实身份是 `CascaderSelect`，不是 `AreaCascader` 或远程树组件 `CustomDatasourceCascader`。

规则在 [CascaderSelect.py](../../form_generation/components/definitions/CascaderSelect.py)；历史独立来源回归已收敛至根目录核心测试，当前真实profile与关联回归见 [test_capability_profile.py](../../../tests/test_capability_profile.py) 和 [test_property_integration.py](../../../tests/test_property_integration.py)。本次登记属性和知识说明，保持已有 `FLOW_COMPONENTS` 与七槽位字段 IR；没有新增字段生成或平面选项注册。

## 来源与范围

主要来源：

- `packages/form-designer/src/configs/component-metas/basic/cascader-select.meta.ts`：身份、Flow/Grid、默认模板及7项专有面板配置。
- `packages/form-designer/src/modules/property-panel/sharedProperties.ts`：公共标题、描述、校验和布局；组件筛选前的其他公共候选也逐项审计。
- `packages/form-designer/src/configs/setters/cascader-options-setter.tsx`：静态 `{dataSource:[树节点]}`，节点保存 `label/value/children`，保留附加节点元数据；不依赖远程选项接口。
- `packages/form-designer/src/configs/setters/custom-cascader-default-setter.tsx`、`custom-cascader-default-tree.ts`：单路径／多路径提交、真实数据源 value 类型、默认值始终只允许叶子；空选择提交 null。
- `packages/form-renderer/src/fields/CascaderSelectField.tsx`、`CascaderSelectFieldView.tsx`、`cascader-option-utils.ts`：PC 编辑／查看、树读取与路径展示。
- `packages/mobile-renderer/src/components/cascader-select/`、`components/index.ts`、`projection.ts`、`fields.tsx`、`fieldAccess.ts`、`index.tsx`、`MobileGridRenderer.tsx`：移动注册、Flow/Grid 公共链路和权限。
- `packages/form-runtime/src/index.ts`、`validation.ts`，`packages/form-renderer/src/related-fields.ts`：默认值、必填、隐藏公式与关联填充。
- `packages/form-designer/src/modules/left-panel/ai/{designer-capabilities,property-engine-catalog,property-engine,component-prop-adapters}.ts`：真实 AI 创建白名单、七类语义目录和处理器边界。

组件面板合成23项，其中数据库字段名称为保护身份；另外登记3项隐藏知识，共25个 Agent 语义。完整来源清单还包括树内键、兼容键、身份、运行时项及被组件过滤的公共候选：来源47项，已处理47项，未处理0项；已有复核16、本地完成外部未接入14、接口暂缓3、知识与拒绝验证1、有意排除13。暂缓3项为 relatedField、functionFormula、defaultValueConfig 公式模式，最后一项只记录隐藏来源且不新增独立可写语义。逐项依据见会话来源审计 `cascader-conversion-audit.json`，不能以25个目标规则代替来源全集。

## 公共和专有规则

PC Flow 全部公共规则都有实际来源，不排除 `size/readOnlyDisplay/relatedField`；移动端面板隐藏某项不代表 PC 不适用。公共规则、名称及权限联动见 [公共属性规范](../properties.md)。本组件显式登记共享relatedField规则，本轮恢复PC Flow已有字段set／改绑／clear，见[公共关联规则](../properties.md#选择关联表单字段)，其他接口项仍暂缓。

| 语义键 | 面板标准名与存储 | 值与边界 |
| --- | --- | --- |
| placeholder | 占位提示 | 字符串，默认“请选择”；清空写空串 |
| showSearch | 显示搜索 | 布尔，默认 false；不能沿用下拉组件“可搜索”作为本组件标准名 |
| allowClear | 清除按钮 | 布尔，默认 true；PC 控制运行时清除，不清空默认值配置；当前移动组件不消费该键 |
| multiple | 开启单选 | BoolSetter 使用 `inverseValue=true`：**false=开启单选，true=关闭单选（多选）**；不新增 singleSelect 键。模板默认 true，历史缺键 Renderer 按单选；因此缺键当前值不猜成模板默认，需宿主 resolvedProperties 才能回答有效模式。reset 明确恢复模板 true |
| options | 数据源 | 静态嵌套树对象，需要专用树 handler 和有界 schema，不能使用平面 option-patches.v1 |
| defaultValue | 默认值 | 单选完整叶子路径，多选唯一叶子路径数组；保留字符串／有限数字的真实 value 类型，不接受叶值、标签或下标替代；clear=null，reset=[] |
| relatedField | 选择关联表单字段 | PC Flow已有字段set／改绑／clear，两轮原生澄清使用getType.type=CascaderSelect及真实目录，节点／根映射原子同步；新增及copy/reset/unset不开放 |
| changeOnSelect | 允许选择中间节点（隐藏配置的宿主语义目录中文名） | 隐藏布尔，模板默认 false；确认卡使用中文名，不宣称新增面板项；PC／移动 Renderer 消费，中间节点选择仅属运行时交互，不放宽默认值 setter 的叶子限制 |
| multipleContentDisplay | 无本组件面板标准名，保留真实键 | 移动端隐藏展示键，space 为常规可展开展示，wrap 逐项换行；PC CascaderSelect 不消费，当前 PC Flow 配置明确拒绝；登记说明不授予移动属性操作 |
| functionFormula | 无本组件面板标准名，保留真实键 | 共享运行时隐藏公式项，配置资料依赖接口，当前暂缓；不把它当本组件静态默认值 |

树节点以每一级的真实 `value` 路径定位，没有平面选择组件的 `primaryKey/activeKey/nextValueSeed`。Agent 限16层、1000节点，同级 value 按运行时字符串匹配去重（数字1与字符串“1”冲突）。默认值要求精确原类型，避免数字转字符串改变提交值。跨分支同名叶子可通过完整路径区分。

设置数据源的执行载荷接受 `{dataSource:[{label,value,children?,disabled?}]}`；已有节点可修改文案／启停，必须保留原路径、value 类型和未知元数据（例如模板 code），以及原 options 容器附加键。2026-12-08 修复与真实 `structured-options.v1` 的表示差异：IR 可包含与当前快照完全一致的节点／容器元数据，也可只提供可编辑结构；编译器核对后只将可编辑结构提交给封闭执行 schema，元数据由 Agent 候选模拟与宿主处理器分别从各自完整快照恢复，`before` 仍保留原始值。省略元数据不表示删除；修改、注入元数据或给新节点夹带未知键仍拒绝，不靠扩大 schema 或删掉存储中的 code 绕过。可新增有界静态节点；不接受新增节点夹带远程配置或任意未知键。删除、改 value、移动已有节点需额外引用检查，当前明确拒绝。历史 options 数组和 customOption 可读取为树来源；设置按真实 setter 规范写 options 对象，不改写 customOption。setter 的 `dataSource/dataOrigin` 回退多于 Renderer，不能仅凭默认值面板回显就让 Agent 信任 Renderer 不读的来源。

默认值配置不修改 `activeKey/defaultValueConfig`；静态值由共享运行时收集。已有公式模式会阻止默认值、模式或数据源变更。单多选切换已有非空默认值时要求先单独清空；数据源修改若使旧默认路径失效也同样要求先清空，保证用户勾选子集不隐式截断、重写或丢失旧默认值。默认值动作依赖同批 options/multiple，缺选依赖明确拒绝。2026-12-08 指定设计器同步修复通用单选候选检查：CascaderSelect 单选的数组是逐级路径，不按数组长度认定多个默认项，仍由专用处理器校验真实 value、完整叶子、重复路径和切换前非空默认值保护。真实 meta（含三层 code）→完整 context→Python 编译22项→宿主 preview／Apply／幂等／一步撤销链路加入回归；源码验证不表示已安装或部署。

2026-12-08 确认卡中文展示：`changeOnSelect` 使用真实宿主结构目录的“允许选择中间节点”；数据源与默认值分别提供通用 `tree-options`／`tree-default` 展示描述。ai-chat 沿原三列表格按真实 label 展示“父级 → 叶子”路径，多条以分号分隔，禁用路径注明禁用，null／空默认值显示“无”。默认路径变更前只读原树，变更后使用同批最终树；不能按真实 value 类型唯一匹配的整值回退，不猜中文、不展示 code 等内部元数据。描述不携带具体树或中文摘要副本，唯一 payload、before、依赖与提交类型不变；Agent 和 ai-chat 需分别加载更新产物，历史提案不自动补元数据，未部署。

## 操作分层

| 路径 | 本地结果 | 真实宿主现状 |
| --- | --- | --- |
| 知识说明 | 支持组件和全部25项语义，使用 label/aliases/options/description；不读取当前值，不依赖 query 权限 | 属性规则登记不表示远程模型或已部署产物验收 |
| 字段新增 | 保持现有范围，本组件未加入生成／选项目录；七槽位没有高级静态树／默认路径配置 | `VERIFIED_CREATION_COMPONENTS` 未列 CascaderSelect，树专用创建适配器不存在 |
| 标量已有修改 | 本地 set/reset，字符串可 clear；其余操作须实际目录逐项授权 | 真实 `createPropertyDefinitions()` 仅原七类，无整个组件条目 |
| 数据源修改 | 有界专用 schema/handler；set 保留已有身份，保存字段有锁；clear/unset/reset 无通用删除或猜测默认树 | 真实语义树 handler 尚缺；原始 options adapter 只支持平面四组件，不能绕行 |
| 默认路径 | 有界专用 schema/handler；set/copy/clear/reset，依赖与候选校验 | 真实专用路径 handler 尚缺，复杂默认值原始 adapter 同样拒绝 |
| 数据源复制 | 明确拒绝跨字段整体搬运节点身份 | 不合成兼容授权 |
| 当前值查询 | 本地现有 query 路径，仍需实际 catalog、query/readable、节点读取策略和 revision | 当前无真实 CascaderSelect 目录，测试 fixture 不代表已接入 |
| 撤销 | 沿现有真实事务／revision 检查，不新增组件专用事务协议 | 无本次宿主应用事务证据 |
| 应用与保存 | 本地模拟只验证副本，不应用真实画布 | 当前外部未接入，本次未部署；应用和保存分别处理 |

“数据源”是本组件本地静态树，不属于依赖接口暂缓。远程级联来源属于另一个组件 `CustomDatasourceCascader`，不能为它创建假规则；用户明确指定后另行转换。选择关联表单字段本轮已恢复受控已有字段配置，仍须 `getRelatedFieldTypeList` 真实目录与原子relatedFields同步；公式依赖函数资料并继续明确拒绝。上方历史审计中的3项暂缓现仅此关联项按用户要求恢复，不开放公式模式。监控相关 `monitoredFields/monitoredType` 在共享运行时仅对 Calculate／CustomCalculate 收集，本组件不套用。

## 四种模式

| 端／布局 | 面板 | 真实运行时 | Agent 属性操作 |
| --- | --- | --- | --- |
| PC Flow | 23项合成面板；customTitle 随开关、requiredMessage 随必填显隐；name 保存后保护 | 编辑 Cascader，查看路径，readonly 按公共 readOnlyDisplay 选择禁用输入壳或 View；权限使用 access helper | 本地已实现，仍需真实目录／handler／节点授权；当前外部目录缺失 |
| PC Grid | meta 声明 grid；隐藏 hideTitle/textAlign/labelPosition，由单元格承载标题及样式 | 同组件 Renderer 与 Grid 预览样式入口，查看路径保持树身份 | 现有语义处理器拒绝 Grid |
| 移动 Flow | size/readOnlyDisplay 全局隐藏；相关字段白名单允许面板入口 | 注册 meta→公共 MobileField→树形抽屉；搜索始终可见，showSearch 被忽略；当前触发器没有消费 allowClear；叶子/多选路径，readonly 保留禁用壳，view 走共用可展开路径展示 | 现有处理器拒绝 mobile；不能从面板存在推导可写 |
| 移动 Grid | 与移动隐藏相同；picker 标题/对齐还受 Grid 白名单筛选 | 独立 MobileGridRenderer→MobileField，传 cellStyle；多值展示支持 wrap；未借 Flow 投影拒绝断言 Grid 不存在 | 拒绝 mobile/Grid，展示事实不扩张操作 |

既有移动映射 Markdown 声称 allowClear 自绘按钮、view 顿号拼接，与当前源码有差异：实际当前组件未读取 allowClear，fields.tsx 的查看态改为 `renderMobileCascaderViewValue` 可展开清单。本次按磁盘消费者记录，不修改外部文档。PC 默认值 setter 与 Renderer 也有兼容回退差异，已保留边界。

## 验证口径

`test_cascader_conversion.py` 使用明确标记的测试授权，验证来源规则与名称、反向单选枚举、静态树身份和元数据、默认路径、依赖、清空／重置差异、保存锁、授权／handler 缺失、接口拒绝、知识与当前值读取隔离，以及三种范围外模式拒绝。测试 schema/handler 名使用 `test.*`，不伪装真实宿主目录。公共入口测试由正式属性注册验证；不得用本地 fixture 的 ready 宣称三端已接入、真实模型已通过或插件已部署。
