# 人员、部门与收发文单位

2026-12-02 更新：三类已纳入受控创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)。下文十种／七槽位／未接入为此前转换时点；本轮实际接入与验证见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。人员审计开关和单位本地树级数不归为目录接口暂缓；默认人员／部门／单位选择等暂缓项及PC Flow门禁保持。“人员类型／人员选择”识别为 PersonSelect，审批人字段不以默认人员或范围为创建前提。

真实组件身份为 `PersonSelect`（人员选择）、`DepartmentSelect`（部门选择）、`CorrespondenceUnit`（收发文单位）。规则位于各同名定义与 `definitions/_shared/organization.py`，此前转换时属性与说明路径限既有契约，基础字段仍十种、七槽位 IR 未扩展；当时真实 AI `property-engine-catalog.ts` 只有七类组件，三类目录与专用 handler 尚未接入。后续批量接入与本轮 profile 授权以开头的当前记录为准。

## 公共子集

三类沿真实 `composeFieldProperties` 组合 label、自定义标题及文字、描述及显示方式、必填及提示、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。`name/id/identifiers` 保持身份保护。必填提示父级为必填；标题文字父级为自定义标题。公共 access 联动、描述继承和 before 存储存在性规则沿用公共规范。

| 来源配置 | 规则与操作 |
| --- | --- |
| placeholder／占位提示 | 字符串；人员默认“请选择人员”、部门“请选择部门”、单位“请输入”；clear 空串，reset 各自模板值 |
| multiple／开启单选 | 三者均反向开关，开启单选提交 false，多选 true；模板默认 true；保存后锁定；set/reset/copy 需本轮授权，clear/unset 拒绝 |
| multipleContentDisplay | 人员、单位面板名“多选内容显示”，部门“多选显示方式”；wrap=换行显示、space=空格分隔显示；默认 space；仅最终多选时配置，依赖同批 multiple；clear/unset 拒绝，reset space |
| allowClear／清除按钮 | 仅人员和部门；默认 false，clear/reset false；只配置 PC 清除入口，不清空业务值或默认对象 |

运行值为真实 ID 字符串数组。人员/部门缺失 multiple 按单选，单位缺失按多选，不能从新模板默认补猜历史当前值。切换到单选若已有多项默认值或节点 value 会造成裁剪，整批澄清；不自动保留首项，不生成真实对象清理。静态模式修改保留所有无关属性及实际业务值。真实表单数据若未在快照提供，仍由宿主最终候选及运行时处理器复验，不宣称 Agent 已检查业务记录。

## 组件差异

- 人员 `enableAuditGroupOrigin` 标准名“审计数据源”，静态布尔默认 false；clear/reset 关闭。切换独立审计选择路径，不删除 personScope/defaultValue。此开关配置不要求先取成员目录，实际成员获取由运行时接口负责。PC 审计编辑器仅把接口成员作为候选，不自动回填全员；移动历史实现可初始化审计成员，二者不能混同。人员“只读显示”由 PC 公共 FormRenderer/FieldNode 与 readonly-view-utils 壳层消费：false 保留锁定 Field 输入框、true 分发独立文本 View；平台/审计控件无需直接消费此键，普通布尔配置完整保留。
- 部门默认值面板存 `defaultValueSetting={type,operatorType,list}` 且同步 `defaultValue` 为 ID 数组；同一 `defaultValue` 语义快照记录两键存在性，不将配置对象当业务提交值。`defaultValueSetting` 作为同义来源键归一为此语义。当前默认值写入全部暂缓。
- 单位 `enableAdd`（开启新增）默认 true，clear false、reset true；仅控制入口，不执行创建单位。`readOnlyDisplay` 覆盖公共默认为 true，PC 编辑只读和独立查看均消费；false 显示输入框、true 显示文本，不改权限。历史缺键编辑回退 input、查看回退 text，查询优先真实宿主 resolvedProperties。`enableDataHyperlink`（数据超链接）面板默认 true，作为静态布尔完整实现，clear false、reset true；当前 PC/移动编辑与查看未消费，保存配置不代表已生成或打开链接。
- 单位树形列表最大级数通过 `treeExpandLevelMode` 一个复合语义成对修改 `treeExpandLevelMode/treeExpandLevel`：set `{mode:"system"}` 恢复 system/2，或 `{mode:"custom",level:非负整数}`；0 仅根节点。clear/reset system/2、unset 拒绝；不得独立写 treeExpandLevel。需要有界 schema 与专用 handler，不能套标量或默认值 handler。该配置本身无需单位目录，正常实现。

## 接口配置暂缓

下表除单独注明已恢复的relatedField外，均登记真实知识，并在组件hooks对set/clear/unset/reset/copy全部拒绝；宿主即使额外授权或提供 remoteMetadataAvailable 也不能恢复配置，不允许手填 ID、动态标记、对象或 JSON 绕过。当前通用公式／联动动作未获真实宿主授权，已整体撤下注册及组件专属扩展声明；未知请求明确未支持。人员、部门的关联字段本轮明确恢复PC Flow已有字段set／改绑／clear，getType.type分别为PersonSelect／DepartmentSelect，见[公共关联规则](../properties.md#选择关联表单字段)，不借其他动作写入；范围及默认对象仍暂缓。单位没有关联字段面板，也不因此新增该语义或开放真实默认单位目录配置。

| 组件 | 来源与面板标准名 | 事实与限制 |
| --- | --- | --- |
| 人员 | defaultValue／默认值 | 自定义=1、当前操作者=2；本人=1、直属上级=2，MYSELF/DIRECT_SUPERVISOR 运行时解析；选择及姓名补全需目录与操作者资料；历史 operatorType=3 不是当前面板选项 |
| 人员 | personScope／人员指定范围 | specified 指定真实人员/部门对象或 departmentField 根据当前部门字段联动；后者当前也随整个范围暂缓，不手填字段身份绕过 |
| 部门 | defaultValueSetting + defaultValue／默认值 | 自定义部门或当前操作者本部门=2、上级部门=3，MY_DEPT/SUPERIOR_DEPARTMENT 运行时解析；自定义选择需部门树；成对同步不可通用合并 |
| 部门 | departmentSelectRange／部门选择范围 | scope=2 真实部门，可带 includeChildren；组织 branch 不可选，不保存展开后的全部子部门 ID |
| 人员、部门 | relatedField／选择关联表单字段 | 此项已恢复已有字段两轮选择／改绑／解除；真实目录、节点／根映射及引用复验仍需，新增及copy/reset/unset不开放。单位无此面板项，不赋予公共关联能力 |
| 单位 | enableDefaultValue／默认值、defaultValue／空白标签子项 | 子项知识消歧“默认单位（默认值）”；真实单位 ID 选择及 batch-detail/history 姓名反显需接口。关闭父开关会清空对象，故父开关亦全部暂缓，不用 reset/clear 清理真实默认配置 |
| 三类 | 隐藏 functionFormula、defaultValueConfig=formula | 共享 runtime 扫描；无直接组件面板，函数资料配置暂缓，不新增公式执行入口；monitoredFields/monitoredType 仅计算组件消费，对本组有意排除 |

## 四种模式事实

| 模式 | 面板与运行时 | Agent 操作 |
| --- | --- | --- |
| PC Flow | 共享与专有面板；人员与部门弹窗、单位选择框；独立查看反显真实名称；权限和必填由共享字段壳/runtime维护 | 本地静态规则完整，仍需真实目录、操作、节点策略、revision 和专用 handler；三类真实目录未接入 |
| PC Grid | meta 均声明 flow/grid；隐藏 hideTitle/textAlign/labelPosition，标题由格子承载；Renderer接收Grid样式 | 全部属性/新增Grid拒绝 |
| 移动 Flow | 同 componentName、独立 meta/Renderer；人员/部门 TsObjectSelect、单位 Popup；size/readOnlyDisplay隐藏；PC清除开关不消费 | 属性修改、查询、复制、撤销拒绝移动；未增加生成范围 |
| 移动 Grid | 独立 MobileGridRenderer 经 MobileField 分发，同移动控件与格子样式；不能以 Flow 投影拒绝Grid而否认独立入口 | 所有Grid操作拒绝 |

单位 PC 自定义树层数是最大可见层级，系统收起后可逐级展开；移动 `resolveMobileCorrespondenceUnitLevels` 当前只决定初始展开、用户仍可展开全部树，并且 system 使用初始2层。此差异已登记，不宣称移动最大可见语义完整。移动单位不开启数据超链接及PC双只读外观。当前 `collectDefaultValues` 收集显式 defaultValue，导出 `sanitizeSchemaDefaultValues` 再按 enableDefaultValue=false/空值删除；不能把导出清理误写为运行时已完成默认门禁。

## 来源与验证

2026-12-01 读取真实设计器 HEAD `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b`、工作区干净；先经 CodeGraph 再补源码。来源包括 advanced 三个同名 meta、`sharedProperties.ts`、`PropertyPanel.tsx`、`gridLayoutPropertyRules.ts`、五类默认/范围 setter、单位树 setter、PC 编辑/查看与审计人员路径、三类移动目录/值helper、公共 MobileGridRenderer/fieldAccess/fields/projection、共享 runtime、Schema默认清理及真实 AI目录。来源清单共223条，人员80、部门74、单位69，全部逐项处置、未处理0；其中71条为面板记录，setter子结构、公共运行时及有意排除项另行计数，不与71条本地语义规则混同。本地规则为人员24、部门23、单位24。逐项来源清单在本次会话 `organization-source-inventory.json`；测试入口 `tests/test_organization_conversion.py`，其期望清单来自源meta和setter独立记录。模型测试使用模拟生成器，仅证明目录名称、IR编排与唯一输出，不代表真实模型或部署验收。
