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

## 静态数据源重配（2026-12-30）

设置数据源的执行载荷为 `{dataSource:[{label,value,children?,disabled?}]}`，一条 `options set` 表达最终树，`{dataSource:[]}` 即清空；整体重配直接提交目标树，不先清空再新增，不新增 `options.clear` 操作。静态数据源不需要接口，也不使用平面选择组件的数字编码或 primaryKey 补丁。

- 文案、启停、同级排序、追加不破坏旧路径的节点可编辑，不因入库状态一概锁树。删除、改业务 value／值类型、换父级、旧叶子变分支等破坏旧 typed 路径或叶子身份的变化，仅未入库且无受影响引用时允许；已入库明确拒绝，不迁移已填写／已保存的业务记录。入库只认真实 `props.sourceFieldId`，非法值仍拒绝，不信任其他保存标记。
- 已有完整父级路径和真实 value 类型均未改变的节点保留 code 等未知元数据，原 options 容器附加键保留。IR 可以省略元数据或原样回传，核对后执行载荷只含可编辑结构；省略不等于删除。元数据改写／注入、新节点未知键或接口配置拒绝，不将静态 code 误称为接口依赖。换值类型或换父级不继承旧元数据。
- 仅破坏性变化触发完整快照引用扫描：表单根 props/grid/扩展、所有其他节点、目标字段未知配置，以及上下文 rules/linkages。标量与对象键严格同类型匹配目标 id/name/sourceFieldId；公式字符串按有边界别名匹配，`__FORMULA__` 前缀先剥离。自身 name/label/sourceFieldId/options/defaultValue/value 不是外部引用，其他字段的默认值不豁免。未知位置命中保守拒绝，最终候选再复验，不查询未经授权的引用接口。
- 历史 options 数组或含 dataSource 数组的对象可正常读取，同树保留原形。若 options 不是这两种形状且 customOption 非 null，`options.set` 返回 `INVALID_SNAPSHOT`：该来源不在两键快照内，不能静默规范化、覆盖或假报 no_change。setter 的其他回退不等于 Renderer 或 Agent 已获支持。

### 模型固定填空与程序构树

模型只按意图填写固定槽位，**不直接生成最终数据源JSON**；硬编码的是结构与构造规则，不是省市等业务数据。模型输入格式如下，仅供内部能力调用，用户仍回答自然语言业务问题：

```json
{"entries":[{"label":"广东省","value":"guangdong","parent":null},{"label":"珠海市","value":"zhuhai","parent":0}]}
```

- 顶层只允许 `entries`；每项必填 `label/value/parent`，可选布尔 `disabled`。名称是字符串或有限数字，保存值是非空字符串或有限数字，均保留真实类型，不接受布尔替代。模型不填写元数据、`dataSource/children`、接口或执行指令。
- `parent` 为从0开始的父项序号，根项为null，非根必须是当前项之前的整数序号；不接受布尔、浮点、自引用、前向引用或悬空引用。父项先出现，同级按列表顺序组装；最多16层、1000项，同级保存值按真实运行时字符串匹配去重，不套平面数字编码。
- 规划使用 `item.cascader_options`，不再让模型在 `confirmed.options` 放树；已有属性生成／回答使用 `form.property.change.slots.value`；转换使用 `slots.payload.props.options`。草稿续改的数据源动作更新使用 `payload.value`，级联转换更新使用 `payload.props.options`，均填同一槽位。模型菜单及当前属性规则视图同步投影为填空Schema，真实宿主完整快照不改写。
- `CascaderSelect.py` 的固定模板生成 `{dataSource:[{label,value,children?,disabled?}]}`，随后核验真实节点、组件／属性／操作授权、处理器及原树规则。只有通过校验的正式树进入规划冻结、片段接纳和检查点；模型专用 `cascader_options/entries/parent` 不进入最终actions。原有可信本地直构仍按内部树合同复验，不重新调用模型。
- 已有真实级联字段的规划填空经上述校验及规划冻结后，Python仅将 `options` 登记到内部 `resolvedPlanProperties`，不强设整项 `configuration_complete`，模型也不能提交该内部标记。`structured_entries` 同时检查真实节点／组件、已组装值、整组完成状态和值、冻结操作一致性及无未解决引用，然后构造固定 `node_id/property=options/operation=set/value=已组装树` 的 `form.property.change` 字典。走 `compile_fragment(..., direct=True)`，不再调用组件模型复述IR、不重新按entries解释树；后续授权、锁、入库／引用／公式、默认值副作用及整批编译全部保留。
- 本次直构不开放普通选择组件options补丁或组件转换；混合组缺项、依赖未满足及引用未明仍沿原补齐／拒绝路径。规划与缺值补充仍可能调用模型，不能将减少已知值的冗余调用说成保证所有模型JSON合法。
- 清空填 `{"entries":[]}`，由程序生成 `{"dataSource":[]}`，仍是一条 `options set`。已有同路径、同值类型的元数据及容器附加键由原编译器保留；原空 `children:[]` 的存在性由程序保真，避免同树误触发清默认。

### 片段校验与结构修复

模型填空先经固定Schema及父项关系校验，再由Python构树；正式属性 IR 仍为 `property="options"`、`value={dataSource:[...]}`。**只有程序构造的树使用 `children`，不把节点子级改名为 `options`。** 不兼容模型直接输出完整树或纯树数组，即使空 `dataSource` 不含children也拒绝。

- 同一次Native调用的规划、生成、回答或续改compiler修复，以真实节点和操作种类固定填空基准。首次可定位填空中已合法的 `label/value/parent/disabled`、数量和顺序不能改写；非法父项序号可修正，不能借修复替换“珠海市”、改码、增删或重排业务项，也不能补入未要求的disabled。规划形状校验之前就被拒绝的值不冒充已建立基准。
- 构树后继续保留既有 `protect_property_repairs`、真实值Schema、同级去重及快照元数据核验。新节点仅含登记静态键，元数据由程序保留；不能注入接口配置。定向缺项修复只补当前组遗漏属性，Python合回此前合法数据源，不要求重新生成树。
- 填空错误返回 `INVALID_CASCADER_FILL`；修复改写已明确选项返回 `CASCADER_REPAIR_CHANGED`。诊断保留受控位置及原因，既有脱敏追踪不记录业务树或凭据。无法无损修复时不交付可执行动作。
- 汇总用完整宿主快照整批编译，不重新让模型改写树；真实授权、入库路径、引用、默认值清空和最终确认不变。`completed` 只表示步骤／工作流结束，不能据此宣称配置成功、已应用或已保存。

本地回归覆盖三省九市及“珠海市”的内容／顺序保真、规划和回答修复保护、空树与空children、元数据和值类型，以及已有属性／级联转换草稿的规划→串行处理→整批交付。模型替身和真实本地compiler通过不等于实际平台模型、SDK修复、附件装配或部署验收。

### Native Capability 的children边界

当前不再设置级联专属 `forbidden_fields` 放行children，所有模型输出禁止children及完整数据源树；固定填空通过默认禁止名单，Python在compiler内构造嵌套结构。旧按调用放行方案仅作[历史排查记录](../../README.md#2026-12-30-native-capability-children-插件侧修复)。

构树后仍由 `native_option_children` 依据本轮真实授权和原树合同核验精确子选项路径；顶层、slots、元数据、组件树及其他组件／属性的children仍拒绝，不能用模型标记自授权。普通新增复杂树不开放，不修改平台API、真实执行定义或profile指纹。详见[当前实现说明](../../README.md#级联数据源固定填空与程序构树)。

### 默认值清空与复合快照

**数据源可编辑内容实际变化时，无论原默认路径是否仍有效，都在同一动作内将 `defaultValue` 清为 null。** 文案、禁用、顺序、层级或 value 改变都算变化；仅省略已有元数据、完全相同的树不写数据源，不清默认，不产生事务。变化动作的 `display.effects` 说明清默认影响，不复制执行值，不拆成可独立勾选的第二条动作。

真实执行定义为 `handlerId=structured-options.v2`、`storageKeys=["options","defaultValue"]`、`clearsDefaultOnOptionsChange=true`。旧 v1 不承接新副作用。before 沿宿主多键 raw 惯例：

```json
{"exists":true,"value":{"options":{"dataSource":[]},"defaultValue":null}}
```

两个成员仅在原 props 真实存在时出现；两者均缺失为 `{exists:false}`。缺失、null、空数组和原数组／对象形状不得混同。宿主 resolved stored 必须与当前完整 Schema 一致；Apply 同时核对两个键，默认值并发改变也拒绝。

实际变化另复验 defaultValue.clear 的真实全局操作／属性目录授权、节点 allowedProperties、显式只读／锁和处理器。公式模式不允许借副作用清空。同批不得另设非空默认路径，不依动作顺序保留或覆盖旧值；正常生成只输出一条 options 动作。默认值独立配置仍用真实完整叶子路径；clear=null、reset=[]，不修改 activeKey/defaultValueConfig。单多选切换前非空默认值仍要求先单独清空，该保护未放宽。

宿主在候选副本复验最终树、默认值、引用、revision、before 和实际权限，全部通过才原子提交；一个动作形成一步撤销，同时恢复原树与原默认值（含原始缺失状态），保存另行处理。真实执行定义及四模式 profile 从指定设计器正式导出，再由根同步工具生成包内基线，不手改指纹。源码和本地编译／Apply 回归不等于已安装、平台模型验收或部署。

2026-12-08 确认卡中文展示：`changeOnSelect` 使用真实宿主结构目录的“允许选择中间节点”；数据源与默认值分别提供通用 `tree-options`／`tree-default` 展示描述。ai-chat 沿原三列表格按真实 label 展示“父级 → 叶子”路径，多条以分号分隔，禁用路径注明禁用，null／空默认值显示“无”。默认路径变更前只读原树，变更后使用同批最终树；不能按真实 value 类型唯一匹配的整值回退，不猜中文、不展示 code 等内部元数据。描述不携带具体树或中文摘要副本，唯一 payload、before、依赖与提交类型不变；Agent 和 ai-chat 需分别加载更新产物，历史提案不自动补元数据，未部署。

## 其他字段转换为级联选择（2026-12-30）

PC Flow 未入库顶层字段可在真实目标创建资格、`component_replacement.v1/atomic`、节点 `canConvert`、引用及当前完整快照校验通过时，以一条 `form.convert_component` 配置级联树。目标不再错误使用旧平面字段目录判断；不改基础新增矩阵或能力profile。模型只生成当前配置，冻结节点和目标由Python填入并拒绝显式冲突。

模型转换的 `props.options` 只填非空entries固定槽位；Python构造正式执行 `props.options` 的非空 `{dataSource:[{label,value,children?,disabled?}]}`，复用本组件树规则、真实schema及structured-options.v2；节点／层级类型、同级重复和未知键返回精确数组路径。不能将合法 `children` 改成 `cities`，不使用四类平面选项编码、旧Radio选项或工厂树替代明确要求。空／缺数据进入业务补齐；旧平面默认值不能猜成新路径，非null时原生澄清不设置默认值或稍后更新。新树在候选副本原子清默认为null，显式非null默认冲突仍拒绝；options和派生defaultValue的真实授权、显式锁均保留。

选择类源组件仍须原生转换确认；最终只产出待应用提案，不调用画布Apply。指定设计器将树分流到既有目标语义处理器、从空树初始化避免模板混入，并传递转换批次的逐属性权限回调；确认后原子提交、一步撤销、保存独立。一般新增复杂树、其他级联组件、已入库替换及不支持模式不开放。回归覆盖三省九市的规划澄清／检查点恢复、正式与计划参数、错误身份／冲突、层级诊断和失败不变更；本地测试不代表真实模型或部署验收。

## 操作分层

以下为2026-12-30当前范围，覆盖前文11-30目录缺失的历史基线；仍须本轮真实profile及动态授权，不将本地接入视为部署。

| 路径 | 本地结果 | 真实宿主现状 |
| --- | --- | --- |
| 知识说明 | 支持已登记语义，使用 label/aliases/options/description；不读取当前值，不依赖 query 权限 | 属性规则登记不表示远程模型或已部署产物验收 |
| 字段新增 | 按当前基础创建矩阵与真实create授权；不直接携带复杂静态树／默认路径 | 模板初值不等于本轮已配置数据源，不借已有属性路径修改本批clientRef |
| 标量已有修改 | 逐项受本地规则、真实目录、节点及操作授权限制 | PC Flow已接入对应真实标量处理器，其他模式不开放 |
| 数据源修改 | structured-options.v2；最终树set、空树清空、实际变化同动作清默认；旧路径身份／引用保护 | 指定设计器已接入复合快照、双属性授权、原子Apply与最终候选复验；clear/unset/reset不因空树而开放 |
| 默认路径 | 专用叶子路径schema/handler；set/copy/clear/reset须实际授权，依赖及候选校验 | 已有专用路径处理器，单选完整数组不按平面默认项计数 |
| 数据源复制 | 明确拒绝跨字段整体搬运节点身份 | 不合成兼容授权 |
| 当前值查询 | 仍需实际query/readable、节点读取策略和revision | 本轮树重配不增加读取授权 |
| 撤销 | 宿主真实事务／revision检查，不构造反向补丁 | 一步恢复原树与原默认值；已纳入preview/Apply/幂等/Undo本地联测 |
| 应用与保存 | Agent只编译候选和待确认草稿，不应用真实画布 | 用户确认后原子应用，保存独立；已安装旧SDK及线上部署须分别更新验收 |

“数据源”是本组件本地静态树，不属于依赖接口暂缓。远程级联来源属于另一个组件 `CustomDatasourceCascader`，不能为它创建假规则；用户明确指定后另行转换。选择关联表单字段本轮已恢复受控已有字段配置，仍须 `getRelatedFieldTypeList` 真实目录与原子relatedFields同步；公式依赖函数资料并继续明确拒绝。上方历史审计中的3项暂缓现仅此关联项按用户要求恢复，不开放公式模式。监控相关 `monitoredFields/monitoredType` 在共享运行时仅对 Calculate／CustomCalculate 收集，本组件不套用。

## 四种模式

| 端／布局 | 面板 | 真实运行时 | Agent 属性操作 |
| --- | --- | --- | --- |
| PC Flow | 23项合成面板；customTitle 随开关、requiredMessage 随必填显隐；name 保存后保护 | 编辑 Cascader，查看路径，readonly 按公共 readOnlyDisplay 选择禁用输入壳或 View；权限使用 access helper | 已接入真实目录／专用handler，仍逐项检查本轮及节点授权；不代表部署 |
| PC Grid | meta 声明 grid；隐藏 hideTitle/textAlign/labelPosition，由单元格承载标题及样式 | 同组件 Renderer 与 Grid 预览样式入口，查看路径保持树身份 | 现有语义处理器拒绝 Grid |
| 移动 Flow | size/readOnlyDisplay 全局隐藏；相关字段白名单允许面板入口 | 注册 meta→公共 MobileField→树形抽屉；搜索始终可见，showSearch 被忽略；当前触发器没有消费 allowClear；叶子/多选路径，readonly 保留禁用壳，view 走共用可展开路径展示 | 现有处理器拒绝 mobile；不能从面板存在推导可写 |
| 移动 Grid | 与移动隐藏相同；picker 标题/对齐还受 Grid 白名单筛选 | 独立 MobileGridRenderer→MobileField，传 cellStyle；多值展示支持 wrap；未借 Flow 投影拒绝断言 Grid 不存在 | 拒绝 mobile/Grid，展示事实不扩张操作 |

既有移动映射 Markdown 声称 allowClear 自绘按钮、view 顿号拼接，与当前源码有差异：实际当前组件未读取 allowClear，fields.tsx 的查看态改为 `renderMobileCascaderViewValue` 可展开清单。本次按磁盘消费者记录，不修改外部文档。PC 默认值 setter 与 Renderer 也有兼容回退差异，已保留边界。

## 验证口径

当前核心测试位于 `test_capability_profile.py` 的真实profile编译回归及 `test_property_integration.py` 的注册工作流冒烟，覆盖元数据、3省×3市替换／空树、原子默认清空、入库破坏性保护、引用、授权、公式、旧handler及历史来源拒绝。根 `test_properties.py` 保护共享编译契约。指定设计器另对真实Agent输出验证preview、Apply、幂等、Undo与复合before并发拒绝；ai-chat验证通用树投影及唯一动作原样提交。早期独立来源测试已收敛，不再使用已移除文件名作为当前验证入口。本地测试不证明平台模型自然语言生成、已安装产物或线上部署通过。
