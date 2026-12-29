# 关联组件与项目ID

2026-12-02 更新：本组已纳入用户授权的受控创建，逐类静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)。下文“不登记新增／真实目录未接入”为2026-12-01转换时点；当前本地宿主目录与实际验证见[批量接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。远程来源暂缓、PC Flow属性、会议日期跨节点协议限制及身份保护保持，不因批量授权抹去限制。

2026-12-01 按指定设计器 `/Users/mac1/company/project/drive-flow-openspec-coding/frontend/ts-ui-ai-form-frontend` 的当前磁盘源码核验，HEAD `10a34790c2ea09e7b54e8f7eb1f82280b20c1a6b`，读取时工作区干净。外部项目只读，未调用来源接口。本组身份如下，均为 `componentCategory=field`，meta 声明 Flow/Grid：

| Schema 名 | 面板名 | Agent 属性语义数 | 基础字段生成 |
| --- | --- | --- | --- |
| `AssociateProcess` | 关联流程 | 27（含移动专有 align 的知识与写入拒绝） | label/name/required |
| `AssociateForm` | 关联表单 | 28 | label/name/required |
| `AssociateDocument` | 关联文档 | 23 | label/name/required |
| `AssociateData` | 关联数据 | 28 | label/name/required/placeholder |
| `ProjectId` | 项目ID | 9 | label/name |

定义位于各同名 `definitions/*.py`，相同默认值开关、清空及静态展示复用 `_shared/association.py`。2026-12-02 基础新增目录 `FIELD_COMPONENTS` 按上表接入，不扩展七槽位或原始更新／转换目录 `FLOW_COMPONENTS`；来源仍未配置时仅生成真实模板和空态，不虚构来源或声称业务候选已经可用。下文12-01“未登记新增”的记录为历史基线。本地规则、知识说明和真实宿主授权分开；属性修改、查询、复制、撤销仍限 PC Flow。

## 来源与独立对账

五个来源 meta 位于 `packages/form-designer/src/configs/component-metas/advanced/` 的 `associate-process.meta.ts`、`associate-form.meta.ts`、`associate-document.meta.ts`、`associate-data.meta.ts`、`project-id.meta.ts`。前四个使用 `composeFieldProperties()`；项目ID明确使用自己的一组基础／布局面板，不继承描述、校验、编辑或只读显示。

会话产物 `association-source-inventory.json` 独立转录来源面板、setter 动态子项、隐藏兼容／运行时键及四模式事实，不从 Agent 注册表反向生成。来源主面板119项（包含五个受保护 name），流程移动端动态增加1项 align；模态窗口子配置另计8项，隐藏／运行时来源逐项关联。合计187项，已处理187项，未处理0项；其中119项主面板、1项移动动态面板、8项模态子配置、59项隐藏／运行时来源。逐组件为流程48、表单43、文档32、数据47、项目ID17项。接口暂缓和外部接入缺口均保留明确结论，不算静态配置已开放。

实际证据包括公共 `modules/property-panel/sharedProperties.ts`、`PropertyPanel.tsx`、`gridLayoutPropertyRules.ts`、`mobileAssociateProcessProperties.ts`；各专用 setter；`form-renderer/src/fields/` 的编辑／查看控件；`mobile-renderer/src/components/<组件>/`、公共注册、`projection.ts`、`fields.tsx`、`fieldAccess.ts`、独立 `MobileGridRenderer.tsx`；`form-runtime/src/index.ts` 与 `form-schema/src/default-values.ts`；真实 `modules/left-panel/ai/property-engine-catalog.ts`。

## 公共配置的实际子集

四个关联组件组合字段标题、自定义标题／文字、数据库字段名称、描述信息／描述显示方式、必填／提示内容、编辑、显示、禁止手工编辑、隐藏标题、只读显示、文字对齐方式、字段标题位置、组件尺寸。`name` 只解释身份保护，不进入已有可写属性。它们不因复用公共面板而得到 Input 的唯一性、格式校验、文本默认值或选项能力。

项目ID仅组合字段标题、自定义标题／文字、数据库字段名称、显示、隐藏标题、文字对齐方式、字段标题位置、组件尺寸，另有专有审计组ID。没有描述、必填、编辑、禁止手工编辑、只读显示、默认值或关联字段面板；即使宿主额外授权也不开放。

通用标题、描述、access helper、before 存在性、继承及 customTitle/requiredMessage 依赖遵守[公共规则](../properties.md)。关联数据 meta 覆写 `readOnlyDisplay=true`，与其他关联组件默认 false 分开。项目ID的 `textAlign` 还被 `ProjectIdField` 用于系统ID正文，已在该组件的 `titleAlign` 规则覆盖说明；不能把正文对齐说成只改标题。

## 选择模式与普通开关

| 组件／属性 | 真实语义与操作 | 条件与副作用 |
| --- | --- | --- |
| 流程、表单、数据 `multiple`／开启单选 | 反向面板开关：false 开启单选、true 关闭，默认 true；set/clear/reset/copy 仍需本轮授权；保存锁 | 不截断业务值、默认项或远程记录；多项默认存在时拒绝切换单选，可先清空或同批明确清空并保留依赖 |
| 文档 `single`／开启单选 | 正向布尔：true 开启、false 关闭，默认 false；无该属性的保存锁 | 历史 multiple=false 仅由 Renderer 兼容读取，不开放第二个写入口；通用 unset 拒绝 |
| 四关联 `multipleContentDisplay`／多选内容显示 | `wrap` 换行显示、`space` 空格分隔显示，默认 space；set/reset，copy 需真实来源 | 最终必须多选；单选时保留隐藏配置，不能修改后声称生效；动作依赖同批模式变更 |
| 流程、表单 `enableCreate`；文档、数据 `enableAdd`／开启新增 | 布尔静态入口配置；流程／表单／文档默认 true，数据默认 false | 不创建任何远程资料；数据当前 PC Renderer 仅公文 `dataType=OFFICIAL_DOCUMENT` 消费该配置，其余类型明确说明当前不生效 |
| 四关联 `enableDataHyperlink`／数据超链接 | 流程／表单／文档默认 true，数据默认 false；布尔静态配置 | 不发起跳转或鉴权。流程／表单 PC 真实详情路径及设计／权限限制继续由宿主执行；数据查看主要呈现链接样式。文档当前 PC 编辑／查看／共享控制及移动控件没有读取此键，规则说明明确保留消费者缺口，不承诺链接生效 |

静态入口开关不以来源接口或服务在线为配置前提。没有远程来源的开启配置也不代表可以实际新建或跳转。开启会议室使用情况需要单选的情况见下节，不使用派生副作用绕过 `multiple` 的保存锁和节点策略。

## 默认值开关、清空与来源选择

标准面板名“默认值”对应 `enableDefaultValue` 布尔开关；空白标签的子配置展示为“默认值内容（默认值）”，对应 `defaultValue`。本组件优先归一化该中文名，避免公共别名把开关误作内容。内部键、标准名、查询与复制共享同一映射。

- `enableDefaultValue` 默认 false；true 仅启用已有默认配置，不构造或选择远程资料。false/clear/reset 原子清空本组件默认内容及必要缓存，保留运行时业务值。需要专用 handler 和有界 schema，不接受 scalar、access、文本／选项默认值等其他处理器。
- `defaultValue` 仅 set 空数组、clear、reset：清理静态默认资料，不删除远程文档、记录或实例，不改变开关。非空 ID、记录对象、URL、任意 JSON 以及 copy 全部明确拒绝，原因是选择／验证资料本身需要接口。不能用宿主 default/clearValue 或允许 unset 绕过。
- 流程默认 selector 正常保存 ID 数组、`defaultValueRows` 标题快照和 `defaultValueConfig`。清空内容写空 ID 数组、空行缓存与模式 undefined；关闭开关则移除 ID 与行缓存、写模式 undefined。表单单选默认可为记录对象、多选为记录数组；清空／关闭同样按真实 setter 的单多选结构与模式处理。文档和数据清空写 `[]`。流程／表单 `before` 以复合存储快照保留原默认内容、模式及流程行缓存，不能只比较 ID 而漏掉并发缓存变化。
- 当前默认模式为 formula，或存在 functionFormula 时，改写、清空或启用相关默认配置明确拒绝；不让清空路径顺带篡改暂缓公式。
- 当前值查询仍可在独立 query/read 权限下返回真实历史原结构；本地空数组写入 schema 不缩减真实 stored，也不授权复制资料。静态默认由共享 runtime 收集，显式业务空数组／null 不等同于未赋值；本次不直接执行默认回填或保存序列化。

## 本地复合配置

### 关联表单新建弹框

`modalProps`／新建弹框显示设置使用本地完整有界对象 `width/widthUnit/height/heightUnit`。单位均为 px 或 %，像素为 >=1 数值、写入向下取整；百分比 1–100，分别相对视口宽高。setter 默认1440px／70%，高度含标题栏与底部操作区。历史无高度的 Schema 保留运行时自适应高度，不把默认有效值冒充 stored。

不接受 title、脚本、任意其他 Modal props；真实 setter 也不提供标题配置。clear 删除局部对象，reset 仅在宿主明确继承重置时删除局部覆盖；对象配置需专用 handler。面板在 `enableCreate=true` 时显示，最终候选及同批开关依赖均校验；这组本地尺寸配置无需远程字段目录。

### 关联数据浏览弹框

`modalProps`／浏览弹框显示设置使用 `title/width/widthUnit/height`，默认空标题、1000px 宽、560px 内容区高度。title 是普通字符串，空白时运行时回退“选择关联数据”；width >=1，单位 px／%；height 为正整数 px，指不含标题栏45px与底栏54px的内容区。与表单整窗尺寸不同，不接受 heightUnit。clear 删除局部对象，reset 恢复明确默认对象；有界 schema 和专用 handler 在所有写操作中必需。

### 关联流程固定列、排序与常量过滤

`CustomAssociateFormDisplayColumnSetter`、`CustomAssociateFormSortSetter` 在 `context.componentName=AssociateProcess` 时直接使用 `ASSOCIATE_PROCESS_FIELD_OPTIONS`，不调用表单字段列接口。流程数据过滤也由 `buildAssociateProcessFilterFields()` 从这些固定列构造。不能把这三项误列为关联表单的远程配置暂缓。

固定12项：flowName 流程名称、flowTitle 流程标题、flowState 流程状态、flowNo 流程编号、startUser 发起人、startTime 发起时间、startUserDept 发起人部门、endTime 结束时间、currentNodeName 当前节点、currentNodeOperator 当前节点操作人、currentNodeCcOperator 当前节点抄送人、appName 所属应用。配置需要已有真实关联流程来源，但不重新获取或允许手填来源ID。

- `displayColumnConfig`／显示列设置为 `{columns:[{fieldId,tableName:"",tableType:""}]}`，仅以上固定键、无重复、保留数组顺序。显式空 columns 为无列；clear/unset/继承reset 删除局部配置，runtime 回退全部默认固定列。
- `sortConfig`／排序设置最多5项 `{fieldId,sortOrder,sortOrderBy}`，fieldId 唯一，sortOrder 为数组从0连续下标，sortOrderBy 为 ASC／DESC（升序／降序）。clear/reset空数组；不开放任意后端字段。这里 fieldId 是固定业务列键，不是画布节点ID；在严格组件校验后不能再套用通用节点引用扫描。
- `dataFilterConfig`／数据过滤为 `{conditions:"AND"|"OR",items:[{name,type,conditionType,operator,value,valueSourceType:"constant"}]}`，不带面板临时 id 或 appId。字段名必须属于最终显示列，数据过滤动作依赖同批显示列变更；不能用未勾选列配置使过滤失效。文本常量支持等于／不等于／包含／不包含；日期支持等于／不等于／大于／小于／大于等于／小于等于／区间，日期须有效且区间有序；流程状态 code 为字符串 -4…8，支持等于／不等于／属于／不属于。各类还支持为空／不为空，value 必须 null。条件类型／布局类型必须与真实固定列匹配。
- 人员、部门值选择需要真实资料，当前只允许其为空／不为空常量；非空来源明确暂缓。自定义系统参数需要接口，变量面板预留禁用；SQL 没有本项目约定的受控执行协议，明确拒绝。旧 designerFilter 优先于 dataFilterConfig，存在遮蔽时拒绝修改相关配置，要求宿主先处理兼容状态；不改写隐藏旧键。

## 关联数据会议配置

`dataType`／数据类型、`optionType`／类型来自接口目录，保存后锁定；配置暂缓。会议室配置仅对已经存在的 `optionType=MEETING_ROOM` 生效，不因能识别常量就允许手填 optionType 绕过。

`meetingRoomUsage`／会议室使用情况为本地布尔，默认 false；开启要求最终 multiple=false，可同批显式修改 multiple 并保留依赖、保存锁和节点授权。不会隐式改写另一个未授权属性。运行时会议室可用性接口不是此普通开关配置的前提。移动关联数据当前没有对应会议室消费者。

`meetingStartTime`／会议开始时间、`meetingEndTime`／会议结束时间是本地主表 DatePicker 的真实 name 引用，与对方互斥，**不是接口暂缓项**。真实 `CanvasFieldSelectSetter` 绑定后会跨节点开启必填、设格式 `YYYY-MM-DD HH:mm` 与占位“年-月-日 时:分”，切换／清空会关闭旧日期必填且保留格式。现有单节点属性协议没有被影响日期节点的 before、节点策略和动作依赖，Agent 不能模拟跨节点修改来伪装已授权。

当前本地实现仅接受原始及最终快照均已预配置为上述要求的唯一日期节点；同批改被引用日期而使绑定依赖其他节点动作时拒绝。已有绑定切换／清空／unset／reset 因须撤销旧节点必填而明确返回 `ASSOCIATION_CROSS_NODE_REQUIRED`，不是接口依赖。完整自动同步需后续扩展明确的跨节点授权与前置协议，真实宿主也仍缺组件处理器。

## 接口暂缓、内部键与通用扩展

本轮用户明确恢复 AssociateForm／AssociateDocument／AssociateProcess 已有顶层字段的relatedField set／改绑／clear，getType.type分别使用各自原始组件名；共享两轮原生澄清、真实目录与原子映射见[公共关联规则](../properties.md#选择关联表单字段)。AssociateForm目标绑定ID优先于所选AssociateForm目录项回退；缺失时不造ID，不把来源relatedFormId当目标bindFormId。此项不在配置阶段回填引用值，也不开放新增关联或copy/reset/unset。下表其余来源、默认对象和公式继续暂缓。

| 组件 | 按当前约定暂缓的真实配置 |
| --- | --- |
| 关联流程 | associateProcess 关联流程来源、非空默认实例；过滤中的远程人员／部门／自定义参数资料 |
| 关联表单 | associateForm 关联表单来源、titleBar 标题栏、displayColumnConfig 显示列设置、sortConfig 排序设置、dataFilterConfig 数据过滤、非空默认记录 |
| 关联文档 | defaultFolderWhenAdd 新增时默认文件夹（getMoveTreeList目录）、非空默认文档选择 |
| 关联数据 | dataType 数据类型、optionType 类型、非空默认数据选择；远程 appId 与候选缓存为派生状态 |
| 项目ID | 无来源选择配置面板；只允许静态 isAuditGroup，实际上下文ID值不开放写入 |

上述暂缓来源属性在 `validate_handler/normalize_set/clear/normalize_copy/simulate/validate_candidate` 等实际路径明确拒绝，包含 reset、unset、copy，含不支持项的批次不返回部分动作。不会因提供 remoteMetadataAvailable、手填ID或声明通用处理器而开放。

`defaultValueRows`、`defaultValueConfig`、bindFormId/dataFormId/流程定义兼容别名、designerFilter、hasOptionTypes/optionTypeOptions、appId、运行时 value、__designMode/__runtimeContext 等仅按真实消费者解释，不作为独立可写属性。项目ID已有 name/id/identifiers 永远保留。共享 functionFormula 的历史扫描不等于面板入口，按当前公式暂缓处理；monitoredFields/monitoredType 只由 Calculate/CustomCalculate 执行，不给本组添加监控属性。

当前通用公式／联动预留动作未获真实宿主授权，已整体撤下注册及组件专属扩展声明；未知动作明确未支持。接口暂缓公式、系统上下文ID和关联来源仍由各属性自身规则拒绝，不能借其他入口绕过；relatedField仅走上方专用受控原子路径，其他关联来源不借此开放。已有本地静态属性仍用语义处理器，不改动作名或确认卡。

## 四种模式与外部差异

| 模式 | 来源面板与运行时事实 | Agent |
| --- | --- | --- |
| PC Flow | 四关联完整公共／专有面板，项目ID专用子集；PC 编辑及查看均已注册；来源选择、运行时资料与入口各依实际服务条件 | 本地静态语义可编译，真实目录、handler、节点授权、before、修订和契约仍须齐全 |
| PC Grid | 五个 meta 均声明 grid；公共关联面板通过 Grid helper 隐藏 hideTitle/textAlign/labelPosition，内容／标题由单元格承载；ProjectId 专用面板未走 compose/helper，不能臆称它自动隐藏同项 | 属性修改／查询／复制／撤销全部明确拒绝 |
| 移动 Flow | 五个 mobile meta、注册、Flow投影和 MobileField 入口存在；四关联使用选择页／抽屉及标签显示适配，项目ID自绘文本；全局隐藏 size/readOnlyDisplay，流程动态增加 align且新增／超链接保留禁用；文档 relatedField 不在移动允许名单 | 仅知识说明；属性操作明确拒绝 |
| 移动 Grid | 独立 MobileGridRenderer 进入公共 MobileField，与 Flow 投影入口拒绝Grid是不同路径；格内标题／内容对齐与值显示适配 | 仅知识说明；属性操作明确拒绝 |

已确认的外部差异：

- 真实 `createPropertyDefinitions()` 仍只有原七类组件，没有本组五种属性目录或专用 handler；本次 fixture 是测试授权。现有字段IR仍10种，没有新增本组组件。Agent ready、本地测试与知识说明不证明宿主已接入、安装或部署。
- 关联流程稳定移动文档称 PC 新增尚无入口，但当前源码已有 workflowCreate hook 与新建按钮；关联表单文档默认 enableCreate=false，而当前 meta 为 true，PC 已有真实新建入口。文档仍称隐藏表单新增／超链接，当前通用面板仅全局隐藏 size/readOnlyDisplay 并对流程两项禁用。以当前消费者为准，外部文档未修改。
- ProjectId PC 服务支持 isAuditGroup 读取同级 auditGroupId，移动 `projectId.ts` 仅解析 currentProject.projectId；不能声称移动开关已生效。PC/移动设计态均不请求，移动查看态也不请求；已有非空值优先，切换来源不主动清空业务ID。
- 关联文档数据超链接元数据缺运行时消费者；关联数据 PC 会议时间、会议室使用情况、弹框尺寸／超链接没有相同移动消费者。面板存在、可序列化和运行时消费分别说明。

## 验证边界

正式注册后运行 `PYTHONPATH=specialized-agent-package/tests python3 -B -m unittest test_association_conversion -q`，17项通过。`tests/test_association_conversion.py` 从独立来源清单核对115条规则、中文名及反向单选选项，经公开 `compile_form_proposal()` 验证合法／非法值、before、输入无副作用、默认原子清空、复制／当前值权限、候选依赖、保存锁、真实来源缺失、四模式拒绝、知识隐私、通用扩展目标别名及原始动作／字段IR绕过。模型模拟还覆盖准备→引导→最终output；只证明当前编排和目录进入编译，不代表真实模型自然语言、远程来源接口、宿主应用、事务撤销执行、外部构建或部署验收。撤销仍依赖宿主真实可撤销事务，保存独立。
