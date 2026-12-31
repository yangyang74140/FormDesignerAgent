# 尚不能通过 Agent 配置的组件属性

更新时间：本轮跨组件关联字段接入（历史盘点日期保留在各条目）。

2026-12-02 用户已授权批量打通33类组件的创建及已有属性配置；此前“十种基础字段／七槽位／仅属性登记”的条目是历史缺口，最新创建范围以[动作规范](./specialized-agent-package/specs/actions.md)与[组件目录](./specialized-agent-package/specs/components/README.md)为准。各项“宿主未接入”只在取得对应目录、处理器与真实联调证据后关闭，不能因批量授权自动改为全部完成。接口来源、远程资料、公式及监控等暂缓条目不随本轮解除；辅助类别、身份保护、保存锁及端／布局限制仍独立生效。

本文记录组件属性的暂缓项、未实现路径和明确限制，供后续按条目补齐。通用转换流程见 [component-conversion.md](./component-conversion.md)，具体语义以[属性规范](./specialized-agent-package/specs/properties.md)及[组件目录](./specialized-agent-package/specs/components/README.md)为准。本文是维护记录，不是运行时白名单；增加、修改条目不会自动改变 Agent、宿主或 ai-chat。

## 1. 当前范围和使用方式

- 初始记录依据 Agent 源码、包内规范和既有[属性核验清单](./doc/component-property-inventory.md)；2026-11-30 后续按指定设计器源码先全量复核多行文本、数字、时间，再复核单选框、复选框、下拉单选、下拉复选并补充下方具体差异。尚未重新遍历设计器全部组件，也未调用外部接口，因此不是“所有不支持属性”的完整审计结论。历史盘点与当前外部实现有时点差异，后续实施必须按实际项目源码复核。
- 历史基线本地已登记九类属性组件：`Input`、`Input.TextArea`、`NumberPicker`、`DatePicker`、`TimePicker`、`Radio.Group`、`CheckboxGroup`、`SelectSingle`、`SelectMulti`；十种基础字段中仅 `Switch` 暂无属性规则。2026-11-30 四选项组件全量复核新增本地单选框／复选框属性路径，真实宿主仍只有原七类属性目录。未列出的组件或属性不表示已支持，也不根据名称猜测其配置。
- 2026-11-30 本次补入日期区间 `RangePicker`、级联选择 `CascaderSelect`、附件 `Upload`，属性登记增至十二类；日期 `DatePicker` 补齐名称、默认、联动与动态上下界校验。新三类仅属性／知识路径，真实宿主目录未接入，基础字段生成仍为十种，不能借原始 props 动作绕过语义规则。
- 2026-11-30 继续全量复核文本、按钮、分割线、图片上传、开关、描述文本、轮播图、评分，本地属性登记增至二十类、基础字段仍十种；真实宿主原七类目录未自动扩大。辅助组件不继承无依据的全部公共项，开关必填排除、文本内容对齐与评分图标大小分别维护。
- 2026-12-01 继续转换17类组件，本地属性／知识登记共37类，基础字段仍10种；各类具体静态配置、接口暂缓、运行时边界和宿主缺口见第3、4节新增条目及[本次核验](./doc/component-property-inventory.md#2026-12-01-十七类组件属性转换)。未据此扩大真实宿主授权。
- 2026-12-02 按新增审批人请求扩展为36类基础创建（静态级联树暂不新增），仍使用七槽位；每组件显式基础键与本轮 create 取交集，不扩大原始更新／转换、复杂语义处理或暂缓配置。人员选择创建不需要先配人员目录、默认对象或范围。以下“未接入”历史记录不自动覆盖最新基础创建／语义目录，具体剩余项见对应条目。
- 2026-12-03 字段定义及澄清增加受控 properties，按本地组件规则与独立 create.properties 交集支持新增语义配置；历史“七槽位不能表达”不再是全部配置的固定上限。仍需新建1.1／追加v2协商、真实schema／handler／目录版本及整批最终候选验证，不能借已有修改授权、raw白名单或默认模板扩权；接口暂缓不解除。
- 已有属性修改、字段新增、知识说明、当前值查询、复制／撤销分别记录。某属性在新增时不能表达，不代表已有节点一定不能修改；反过来也一样。
- 既定暂缓：选择关联表单字段、监控字段、函数公式等**配置本身需要接口资料或远程校验的属性，默认不实现 Agent 配置**。本轮用户明确要求参照Input继续接入其他真实有此属性的组件，已恢复下方22类已有顶层字段set／改绑／clear，并单独批准多行文本此项；创建关联、copy/reset/unset、清单外组件及公式／监控仍暂缓。各项仍需盘点、解释已知限制并保留待办；一般全量转换不会自动解除暂缓。
- 本文中的“监控字段”“函数公式”为用户原称呼；未在当前资料中唯一核验的面板标准名、组件、键名和接口明确保留待核验，不伪造别名或协议。

后续可直接按条目 ID 提出任务，例如：“按 `related-input` 接入单行文本的选择关联表单字段，设计器路径为……”。一条实现任务仍需遵守目标项目规范和当前能力契约；没有外部项目修改授权时，先交付 Agent 已完成层和外部缺口。

## 2026-12-02 批量接入更新

用户清单33类已登记受控创建，新增及已有属性分别授权；逐类静态键见[创建矩阵](./specialized-agent-package/specs/components/README.md#2026-12-02-受控创建矩阵)。真实宿主当前33类共609条可配置语义，本地知识673条；不再将下面历史“整个组件目录未接入／十种／七槽位”的描述作为永久限制。Agent全套643项、真实context创建33类、HTML共享73例一致性已通过；宿主操作级完整报告1312条按property/operation/stored前后记录，与609目录全部advertised操作逐项闭合、缺失0；最终公共链路及跨端总验收由协调会话汇总。源码接入不表示已安装或部署。

当前差集保持为：接口来源／函数公式／监控／目录及人员部门选择等暂缓项；PC不消费的移动align／multipleContentDisplay；PowerPoint未消费的displayMode／singleImageUpload；SelectMulti独立数量叶子以selectionLimit复合语义替代。关联数据会议时间仅支持已预配置日期的受控本表引用，需跨节点改必填／格式的切换清空仍拒绝，不伪装为接口暂缓或已经实现跨节点协议。新图／文件选择仍暂缓，已有图集处理不删除远程文件。

只读规则说明持续可用，不要求query授权。真实目录本轮未新增readable/query，609条当前值查询实测均明确QUERY_UNSUPPORTED；上下文resolvedProperties不是查询卡授权，copy来源及专用查询／撤销展示不因本轮扩权自动开放。历史未接入条目按本节与[接入记录](./doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)更新，保留原证据和仍有效的暂缓／限制，不直接删除历史。

## 2. 状态口径

| 状态 | 含义 |
| --- | --- |
| 按约定暂缓 | 用户当前决定不实现配置；保留来源、限制和恢复条件，不作为自动实施任务 |
| 待核验（配置暂缓） | 已确定暂缓方向，但组件、标准名、存储键或接口尚未核实；不能猜测后开放 |
| 未实现 | 已确认该路径缺少本地实现，不等于属性面板不存在 |
| 受当前范围限制 | 模式、身份、保存锁、引用检查或现有协议有明确限制；扩展前需要对应设计与验证 |
| 待接入／待验证 | 本地规则已有，但真实目录、处理器、消费端或实际安装产物尚缺接入／验证证据 |
| 已完成 | 指定路径的实现、来源核验和必要验证已完成，明确范围及日期；不自动等于已部署 |

“未实现”变为“已完成”不能只靠添加键名、Markdown、fixture 授权或接口可访问。详细完成门槛见第 7 节，历史条目保留，不直接删除。

## 3. 依赖接口的属性配置：按约定暂缓

### 3.1 选择关联表单字段

已知面板名为“选择关联表单字段”，存储语义为 `relatedField`，还涉及表单 `relatedFields` 同步。历史九类只有条件入口，单／复选框曾明确拒绝，2026-12-01多行文本也曾按24项清单排除。本轮用户要求参照Input接入其他真实具有此属性的组件，并明确批准恢复多行文本此项及同步指定设计器。以下22类现已接入 **PC Flow已有顶层字段set／改绑／clear**，保留上述历史来源但不再将其作为当前拒绝依据。

共享两轮原生澄清、可信目录、节点／根映射、AssociateForm目标ID优先与目录回退、认证及拒绝边界见[公共关联规则](./specialized-agent-package/specs/properties.md#选择关联表单字段)。正式宿主执行定义和四模式profile已同步；22类真实Python→宿主联测均通过set／改绑／clear、独立目录读取、原子应用、幂等、undo／redo及保存分离。配置阶段不回填业务值，不扩新增、copy/reset/unset、端／布局、公式或监控；平台真实模型、业务服务和部署仍未验收。

| ID | 组件 | 属性／存储键 | 当前状态与缺口 | 后续补齐目标 |
| --- | --- | --- | --- | --- |
| related-input | 单行文本 `Input` | 选择关联表单字段／`relatedField` | 已完成首期并保留既有流程；getType.type=Input | 平台网络、真实模型及部署分别验收 |
| related-textarea | 多行文本 `Input.TextArea` | 同上 | 已完成；用户明确恢复原24项清单曾排除此项，getType.type=Input.TextArea；独立计数器叶子／样式不开放 | 同上，保留多行文本其他收口 |
| related-number | 数字 `NumberPicker` | 同上 | 已完成；getType.type=NumberPicker，不在配置阶段取首值回填 | 同上，公式仍暂缓 |
| related-range | 日期区间 `RangePicker` | 同上 | 已完成；getType.type=RangePicker，不改运行时区间数组 | 同上，公式默认值仍暂缓 |
| related-cascader | 级联选择 `CascaderSelect` | 同上 | 已完成；getType.type=CascaderSelect，不伪造树或路径 | 同上，远程数据级联不借此开放 |
| related-switch | 开关 `Switch` | 同上 | 已完成；getType.type=Switch，不转换运行时布尔值 | 同上 |
| related-rating | 评分 `Rating` | 同上 | 已完成；getType.type=Rating，不执行数值回填 | 同上 |
| related-upload | 附件 `Upload` | 同上 | 已完成；getType.type=Upload，配置不上传或回填文件 | 同上，上传目录和新默认附件仍暂缓 |
| related-date | 日期 `DatePicker` | 同上 | 已完成；getType.type=DatePicker，日期格式规则独立保留 | 同上 |
| related-time | 时间 `TimePicker` | 同上 | 已完成；getType.type=TimePicker，不混同本地时间边界引用 | 同上 |
| related-single | 下拉单选 `SelectSingle` | 同上 | 已完成；getType.type=SelectSingle，单选运行时取值不在配置阶段执行 | 同上，知识库目录仍暂缓 |
| related-multi | 下拉复选 `SelectMulti` | 同上 | 已完成；getType.type=SelectMulti，保留既有选项及多值语义 | 同上 |
| related-radio | 单选框 `Radio.Group` | 同上 | 已完成；getType.type=Radio.Group，不转别名或串用下拉目录 | 同上 |
| related-checkbox | 复选框 `CheckboxGroup` | 同上 | 已完成；getType.type=CheckboxGroup，不改运行时多值 | 同上 |
| related-image-upload | 图片上传 `ImageUpload` | 同上 | 已完成；getType.type=ImageUpload，不上传或回填图片 | 同上，上传目录与新默认图仍暂缓 |
| related-area | 国家地区 `AreaCascader` | 同上 | 已完成；getType.type=AreaCascader，不改变本地行政区默认值处理 | 同上，公式仍暂缓 |
| related-progress | 进度条 `CustomProgress` | 同上 | 已完成；getType.type=CustomProgress，不执行数值回填 | 同上，公式仍暂缓 |
| related-person | 人员 `PersonSelect` | 同上 | 已完成；getType.type=PersonSelect，single／multiple运行时适配不在配置时执行 | 同上，默认成员与人员范围仍暂缓 |
| related-department | 部门 `DepartmentSelect` | 同上 | 已完成；getType.type=DepartmentSelect，不伪造部门对象 | 同上，默认部门与范围仍暂缓 |
| related-form | 关联表单 `AssociateForm` | 同上 | 已完成；getType.type=AssociateForm；根bindFormId以真实目标配置优先、所选AssociateForm目录项回退 | 同上，不扩associateForm来源配置 |
| related-document | 关联文档 `AssociateDocument` | 同上 | 已完成；getType.type=AssociateDocument，可用真实AssociateForm目录项回退bindFormId | 同上，文件夹及默认文档仍暂缓 |
| related-process | 关联流程 `AssociateProcess` | 同上 | 已完成；getType.type=AssociateProcess，目标ID不借用来源relatedFormId | 同上，关联流程来源与默认实例仍暂缓 |
| option-association | 单选框／下拉单选 | 选项内关联知识库目录／`associateDirectory` | 按约定暂缓；配置需目录接口，普通选项文字／颜色补丁保留既有目录，不允许手填 ID 或改写关联配置 | 核验目录接口、权限、身份与处理器；本表单静态关联父字段另见 choice-parent-relation，不能混同 |

以上已恢复范围的共同门禁与其他暂缓项未来恢复条件：用户明确要求接入；从真实源码核验所需接口及鉴权／权限、来源表单和字段身份、目录刷新与版本；约定有界配置结构；通过专用处理器原子更新节点绑定和表单关联表，清空也同步处理；复验编辑后的草稿、类型兼容、悬空引用、revision 与并发冲突。Agent 不自行猜字段 ID 或把关联对象当普通 props 合并。

证据入口：[既有属性清单](./doc/component-property-inventory.md#73-关联表单字段)、[共享关联规则](./specialized-agent-package/form_generation/components/definitions/_shared/related_field.py)、[注册处理](./specialized-agent-package/form_generation/components/registry.py)、[文本规则](./specialized-agent-package/specs/components/text.md)。历史设计器 setter 路径为 `packages/form-designer/src/configs/setters/custom-related-fields-setter.tsx`，后续须在实际项目复核。

### 3.2 函数公式／公式默认值

“函数公式”是当前暂缓方向。下表只把已有证据的**默认值公式模式**映射到组件；不把所有同名功能都等同于该结构。普通静态默认值、日期的 systemDate、时间的 systemTime 不因此被暂停。

| ID | 组件 | 已知配置位置 | 当前状态与缺口 | 后续补齐目标 |
| --- | --- | --- | --- | --- |
| formula-input | 单行文本 `Input` | 默认值／`defaultValueConfig=formula` 与 `defaultValue` | 按约定暂缓；本地 defaultValue 不接受公式模式 | 核验公式选择／编辑入口、函数资料接口、字符串结果类型及默认值原子写入 |
| formula-textarea | 多行文本 `Input.TextArea` | 默认值公式模式，同上 | 按约定暂缓；2026-11-30 复核默认值模式与公式 setter；本地只实现静态／无默认值，公式模式明确拒绝 | 同上，独立验证多行文本内容与约束 |
| formula-number | 数字 `NumberPicker` | 默认值公式模式，同上 | 按约定暂缓；2026-11-30 复核模式和公式 setter；静态配置接受有限数字和 0，不开放公式结果配置 | 同上，核验有限数值结果与范围约束 |
| formula-range | 日期区间 `RangePicker` | 默认值／公式编辑器 | 按约定暂缓；本地静态双端数组与 systemDate 已实现，formula 明确拒绝 | 核验双端日期公式返回类型、格式、边界、函数资料与专用处理器 |
| formula-cascader-upload | 级联选择／附件 | 隐藏 `functionFormula/defaultValueConfig` 共享入口 | 按约定暂缓；两组件没有对应可用公式面板，本地不新增可写键；级联存在公式历史时保护默认路径／模式／树修改 | 明确恢复具体组件与入口后核验资料、返回类型、引用和清理语义，不把普通静态配置算作公式 |
| formula-date | 日期 `DatePicker` | 默认值公式模式，同上 | 按约定暂缓；2026-11-30 核验“默认值／公式编辑器”，本地明确拒绝 formula；静态日期及 systemDate 已验证 | 核验日期结果、格式、范围及字段引用 |
| formula-time | 时间 `TimePicker` | 默认值公式模式，同上 | 按约定暂缓；2026-11-30 复核模式与 setter；保留 undefined/custom/systemTime，formula 明确拒绝；系统时间不因此暂缓 | 核验时间结果、格式、范围及字段引用 |
| formula-other-entry | 所属组件／表单级范围待核验 | 用户原称呼“函数公式”；面板标准名、存储键和接口待核验 | 待核验（配置暂缓）；不能推定都属于默认值或所有组件都有该项 | 定位真实面板、setter、函数目录与执行链后再拆分条目 |

后续恢复除真实接口外，还需核验公式结构、参数与返回类型、允许的函数和字段引用、循环依赖、错误语义、模式切换清理、宿主处理器及适用契约。不得透传任意 JavaScript、字符串化公式对象或凭函数名称构造调用。

历史实现曾保留通用 `form.set_formula` 的资源引用检查及17类组件的局部扩展拒绝，不等于默认值公式已支持。2026-12-22 开发期清理已将当前四模式 profile 未授权的通用规则／联动／公式预留动作连同局部扩展声明撤下注册；未知动作明确未支持，各属性自身的暂缓与公式拒绝继续保留。本次没有接入公式能力、远程服务或解除任何暂缓项；未来恢复仍须重新核验真实授权和处理器。

证据入口：[默认值历史结构](./doc/component-property-inventory.md#61-文本--数字--日期--时间)、[文本规则](./specialized-agent-package/specs/components/text.md)、[数字规则](./specialized-agent-package/specs/components/number.md)、[日期时间规则](./specialized-agent-package/specs/components/temporal.md)、[当前动作与未支持扩展边界](./specialized-agent-package/specs/actions.md#表单配置规则与公式)。

### 3.3 监控字段及其他接口属性

| ID | 组件 | 属性／存储键 | 当前状态与缺口 | 后续补齐目标 |
| --- | --- | --- | --- | --- |
| helper-hidden-formula-monitor | 文本CustomText／分割线Divider／描述文本CustomParagraph／轮播图CustomSlider | 历史默认值／functionFormula；监控候选适用性 | 默认值和函数公式的共享扫描未统一排除helper，未有本组件面板入口，公式配置按约定暂缓；readMonitoredFormulaContent仅处理Calculate／CustomCalculate，监控配置对本组不适用，修正早期通用扫描即适用的记录 | 用户明确恢复具体公式入口后核验函数资料、返回类型／引用；不为辅助组件新增计算组件的监控属性 |
| image-hidden-formula | 图片上传ImageUpload相关共享运行时 | 历史defaultValueConfig／functionFormula | 无本组件直接setter，配置按约定暂缓；静态默认图配置与公式来源分开 | 用户明确恢复后核验文件结果类型、来源权限及生命周期；不能复用普通数值／文本公式处理器 |
| switch-rating-hidden-formula-monitor | 开关／评分相关共享运行时 | functionFormula及历史公式默认来源；监控候选适用性 | 两类没有独立公式面板，公式配置按约定暂缓，与静态布尔／数值默认分离；monitoredFields／monitoredType仅由Calculate／CustomCalculate消费，对本组有意排除，修正早期暂缓归类 | 明确恢复具体公式入口后核验函数资料、返回类型、循环和错误语义；不为开关／评分新增计算组件的监控属性 |
| date-hidden-formula-monitor | 日期 `DatePicker` 相关共享运行时 | `functionFormula`（无本组件直接面板项）；监控候选适用性 | 共享函数公式配置按约定暂缓，无新增可写配置；monitoredFields／monitoredType仅由计算组件消费，日期可作为监控来源但不具有该配置，不把隐藏候选当面板标准名 | 用户明确恢复具体公式入口后核验资料和引用，再接专用处理器；监控配置归属Calculate／CustomCalculate |
| upload-directory | 附件 `Upload` | 上传目录／`uploadDirectory` | 2026-12-30 用户确认继续暂缓：`/api/ai-knowledge/v1/knowledge/tree` 的深层嵌套目录尚无经确认可用的 Agent 呈现与选择方式；引导在画布选中附件，通过属性面板“上传目录”手动选择。Agent 不读取目录、不索要ID／路径、不生成目录配置动作；此属性仅选择目录，不执行移动／上传／新建。保留既有目录及格式／大小／数量、关联字段等独立功能 | 用户明确恢复且树选择方式可用后，再核验真实目录身份、失效／权限及专用应用校验；不是永久平台能力判断 |
| upload-default-files | 附件 `Upload` | 默认附件列表中的非空文件配置／`defaultValue` | 按约定暂缓；本地仅清空列表或启停已有配置，非空附件对象／URL／ID／复制不开放；不能把文件服务凭据当props | 核验真实文件选择／上传接口、文件身份／权限与列表规范、并发及清空语义 |
| image-upload-directory | 图片上传 `ImageUpload` | 上传目录／uploadDirectory | 按约定暂缓；配置需getMoveTreeList目录资料与真实ID，不影响静态类型／数量配置和清理既有默认图片 | 用户恢复后接有权目录元数据、失效／权限和应用校验 |
| image-upload-default-source | 图片上传 `ImageUpload` | 默认图片中的新增文件来源／defaultValue | 按约定暂缓；真实setter经uploadFileToDirectory新增，未有静态链接输入；本地可保留／删除真实uid列表和清空，不删除远程文件，不伪造URL／文件对象 | 恢复后核验真实上传／选择、文件权限及uid与元数据规范 |
| related-image-upload | 图片上传 `ImageUpload` | 选择关联表单字段／relatedField | 已按本轮明确要求恢复，当前范围见§3.1同ID记录；历史接口暂缓不再覆盖已有字段set／改绑／clear | 真实平台网络、模型与部署仍待验收，上传目录和默认新文件不开放 |
| slider-image-source | 轮播图 `CustomSlider` | 图片添加中的新增图片来源／images | 按约定暂缓；本地仅按当前图集真实URL保留、删除、排序及改名；最多20张，元数据保留，不凭空新增URL或跨节点复制 | 接真实选择／上传元数据、重复来源／权限和失效处理；静态速度及效果不受上传服务前提限制 |
| button-event-remote-source | 按钮 `CustomButton` | 按钮事件内表单／页面／流程／系统菜单及打印等来源选择 | 按约定暂缓；配置需真实远程资料、ID与权限；本地知识和分原因拒绝，不能手填ID或脚本绕过 | 用户恢复具体事件后核验接口、目标身份、有界schema、参数映射、权限及专用应用处理 |
| monitor-fields | 待核验，不推广到所有组件 | 用户原称呼“监控字段”；面板标准名与通用归属待核验 | 待核验（配置暂缓）；2026-11-30 数字全量核验发现共享隐藏 `monitoredFields/monitoredType`，NumberPicker 无对应面板 setter；不能把它认定为所有“监控字段”请求的标准名或全部协议 | 以 `number-hidden-formula-monitor` 为已核验隐藏来源，其他组件仍需真实面板、来源接口、目标身份与触发／清空语义核验 |
| number-hidden-formula-monitor | `NumberPicker` 相关共享运行时 | `functionFormula/monitoredFields/monitoredType`（隐藏配置，无该组件面板标准名） | 按约定暂缓；2026-11-30 在共享公式／监控链中发现并记录，数字 meta 未提供直接 setter，不新增可写键、IR 或接口请求 | 用户明确恢复具体入口后核验公式资料和监控元数据接口、引用与错误语义；不混同普通静态默认值 |

其他配置过程中依赖接口的属性，调查发现后按实际组件逐项增加，不能把本节当作所有远程属性的封闭名单；也不能仅凭“运行时会调用接口”把普通配置统统移入暂缓。

### 3.4 新17类组件的接口配置（2026-12-01）

以下来源按当前约定暂缓。恢复时须明确具体组件／属性，核验真实远程资料、身份／权限、受控结构、版本与专用处理器；普通静态配置可独立实现，不以其运行时服务为前提。详细来源逐项处置见本次五组组件规范和[核验清单](./doc/component-property-inventory.md#2026-12-01-十七类组件属性转换)。

| ID | 组件／属性 | 已核验的接口依赖与当前处置 | 恢复条件与证据 |
| --- | --- | --- | --- |
| association-process-source | AssociateProcess：关联流程／associateProcess、选择关联表单字段／relatedField、隐藏公式来源 | relatedField已按§3.1恢复已有字段set／改绑／clear；其余流程来源／默认实例仍需接口且全部写操作拒绝；固定12业务列的显示列／排序及常量数据过滤可独立本地配置，不误列接口项 | 恢复后核验来源身份、权限和切换清理；见[关联与项目](./specialized-agent-package/specs/components/associations.md) |
| association-form-source | AssociateForm：关联表单／associateForm、标题栏／titleBar、显示列设置／displayColumnConfig、排序设置／sortConfig、数据过滤／dataFilterConfig、relatedField | relatedField已按§3.1恢复；其余关联表单来源、远程列和过滤配置仍暂缓，全部写操作拒绝；不允许手填字段列或ID | 核验表单目录、字段版本／类型、引用与专用处理器；固定流程列规则不能移用于远程表单列 |
| association-document-folder | AssociateDocument：新增时默认文件夹／defaultFolderWhenAdd、relatedField | relatedField已按§3.1恢复；文件夹仍依赖真实目录接口且全部写操作拒绝，静态预览／显示等独立实施 | 恢复后核验文件夹权限、身份及来源映射，不把显示配置当文件访问授权 |
| association-data-types | AssociateData：数据类型／dataType、类型／optionType | 选项由数据类型／来源资料接口提供，不能臆造枚举或手填对象 | 恢复后核验实际类型目录与消费者、有界结构及失效语义 |
| association-hidden-formula | AssociateProcess／AssociateForm／AssociateDocument／AssociateData／ProjectId：隐藏functionFormula、defaultValueConfig | 共享公式资料依赖接口，无本组件独立可写默认来源模式；不新增公式或直接修改来源键，通用公式／关联扩展按局部声明拒绝 | 恢复具体组件入口后核验公式／来源，静态属性不以执行服务为前提 |
| rich-serial-calculate-formula | RichText／SerialNo／Calculate：functionFormula；Calculate监控类型／monitoredType、监控字段／monitoredFields；隐藏defaultValueConfig | 公式／监控配置依赖字段与函数资料接口，全部写操作拒绝；RichText／SerialNo无直接公式面板，不给它们添加计算监控配置 | 恢复后核验公式结果、引用和监控协议；编号静态规则与真实编号分配服务、富文本静态内容与文件上传分别处理；见[富文本／编号／运算](./specialized-agent-package/specs/components/rich-number-calculation.md) |
| organization-person-source | PersonSelect：默认值／defaultValue、人员指定范围／personScope、选择关联表单字段／relatedField、隐藏functionFormula | relatedField已按§3.1恢复；人员／组织默认对象、角色岗位、范围及公式资料仍须真实接口且全部写操作拒绝，不手填成员ID；静态multiple、显示方式等可独立配置 | 明确恢复具体项后核验身份、权限与范围结构；见[组织选择](./specialized-agent-package/specs/components/organization.md) |
| organization-department-source | DepartmentSelect：默认值／defaultValue（存储defaultValueSetting＋defaultValue）、部门选择范围／departmentSelectRange、relatedField及隐藏functionFormula | relatedField已按§3.1恢复；部门默认对象及范围仍暂缓，全部写操作拒绝，默认开关／模式不得拆开绕行 | 同上，独立核验部门值类型、范围和原子默认处理 |
| organization-unit-source | CorrespondenceUnit：默认值开关／enableDefaultValue、默认单位／defaultValue、隐藏functionFormula | 单位选择依赖单位树资料，关闭开关清空对象也整体暂缓；不新增默认来源对象或URL；静态数据超链接规则可配置但Renderer未消费 | 明确恢复后核验单位树、对象身份、权限及开关联动；见组织选择规范 |
| region-progress-source | AreaCascader／CustomProgress：选择关联表单字段／relatedField、functionFormula | relatedField已按§3.1恢复；公式仍暂缓，写操作和对应通用扩展拒绝。地区本地静态目录的普通默认值、进度条静态默认进度不因此暂停 | 按具体关联／公式项恢复，不能把移动地区运行时接口当PC静态配置前提；见[地区／进度](./specialized-agent-package/specs/components/region-progress-presentation.md) |
| powerpoint-new-images | PowerPoint：图片添加／images中的新本地图及系统图，隐藏functionFormula | 新上传／系统素材选择依赖接口，拒绝猜URL／ID／文件对象；已有本节点本地图允许排序、改名、删除，系统图仅删除；不支持跨节点复制 | 接真实上传／素材权限与身份，保留来源切换及图集原子处理；见幻灯片规范 |
| datasource-cascader-source | CustomDatasourceCascader：关联表单／associateForm、父级ID／parentId、数据标题（label）／selectLabel、数据内容（value）／selectValue、自定义标识／isCustom、条件配置／condition | queryFormTree/getAssociateFormList提供真实应用表单，getUserBackendFormColList提供字段；切表应原子清空五项映射，所有写操作拒绝；customOption为本地JSON，不依赖接口 | 恢复具体来源后核验映射对象、版本与原子清理；见[数据级联](./specialized-agent-package/specs/components/cascade-cycle-reminder.md) |
| cascade-cycle-reminder-formula | CustomDatasourceCascader／RepeatCycle／MessageRemind：隐藏functionFormula、defaultValueConfig来源模式 | 公式资料按约定暂缓，不新增defaultValueConfig独立写语义，保护已有formula；三类通用set_formula拒绝，数据级联另拒绝远程linkage | 明确恢复具体入口；周期整体静态对象与提醒roles本地枚举不以排程／消息服务为配置前提 |


## 4. 其他已知配置缺口与操作限制

本节不是接口暂缓项，保留它们是为了后续区分补实现与改变约定。每项仅陈述当前路径，不代表其他路径全部不可用。

| ID | 组件／范围 | 属性或请求 | 当前状态与边界 | 后续处理方向 |
| --- | --- | --- | --- | --- |
| component-atomic-replacement | 已登记基础创建组件，PC Flow 单层 | 未入库组件切换类型并指定属性 | 2026-12-03 Agent、指定本地设计器和 ai-chat 源码接入单条 convert_component；共享入库判定、防普通删除新增同批绕过、目标属性整批校验及宿主原子替换；真实选项不足先澄清 | 必须 component_replacement.v1/atomic/canConvert 真实授权，持久化字段禁止；有引用拒绝，接口暂缓不解除，构建安装／部署另验收。见[接入记录](./doc/ai-chat-property-edit-integration.md#2026-12-03-未入库组件原子替换) |
| advanced-17-property-host | 本次新增17类属性组件，见组件目录 | 已有节点属性路径 | 12-01 Agent本地规则、标准名、知识与静态／复合校验已完成，真实宿主当时仅七类目录；12-02 基础标题／必填／占位提示按真实面板单独接入，其余专有与复杂处理器仍待补齐，不能用标量handler冒充 | 按各组件规则继续接有界schema、真实handler、编辑后复验与确认回执；接口暂缓不解除，本地测试不证明安装或部署 |
| advanced-17-field-create | 同上17类 | 基础新增与独立转换／属性授权 | 历史仅属性登记；12-02 已核验真实模板并以显式基础键接入 FIELD_COMPONENTS，目录／澄清／编译同步，原始新增仅安全基础键；原始更新、平面options、转换目标未因此开放 | 真实create授权及模式每轮复验，宿主工厂补模板；新产物需构建安装／部署。来源、公式、人员范围与默认对象仍按原条目暂缓 |
| advanced-17-mode-consumers | 同上17类 | 移动端／Grid、确认卡名称与运行时消费差异 | 属性操作仍PC Flow，说明可跨模式；单位数据超链接、移动周期／提醒描述、幻灯片3D效果及地区来源等差异见专属规范，不能从面板有配置推断各端已消费 | 明确外部实施范围后按设计器规约逐项接入验证，不在Agent中模拟控件或扩大模式 |
| area-static-directory | AreaCascader | 本地静态地区目录的58条不可达记录 | 47,458条静态记录中47,400可达，52条缺父、6条自环；保留来源但默认值路径校验拒绝不可达项，不猜补父节点；目录需随真实设计器变更重新核验 | 后续更新地区资料时同步快照、摘要、层级／叶子校验及测试；移动远程地区源不作为PC静态配置前提 |
| range-property-path | 日期区间 `RangePicker` | 全部已有属性语义与默认双端配置 | 本地已完成；12-02基础新增label/name/required及基础语义单独接入；日期格式／双端默认值／星期／范围仍需专有处理器，不能复用单日期 modeled-default/temporal-format/temporal-bound handler | 继续接双端schema和专用原子handler、DatePicker边界引用与最终草稿复验；创建不代表复杂属性已接入 |
| cascader-property-path | 级联选择 `CascaderSelect` | 静态树／默认叶子路径／单多选等 | 12-02 接入真实树目录，12-08 修复 code 等元数据投影及单选路径计数；12-30 以真实 structured-options.v2 支持一条 set 提交最终树／空树，实际变化原子清空默认值；同树不写，复合 before 冻结 options/defaultValue，默认清空授权独立复验。未入库且无受影响引用时可删／换值／换父级／整体重配；已入库保护旧 typed 路径及叶子身份，不再一概锁整棵树 | query/readable、其他级联组件及复杂树新增未因此开放；未知元数据／公式／引用、非法入库值及仅 customOption 历史来源仍拒绝；单动作确认、原子Apply／Undo及保存独立，三端源码验证不表示安装部署 |
| upload-property-path | 附件 `Upload` | 格式／大小／数量／显示设置／默认附件启停等 | 本地已完成；12-02基础新增label/name/required与基础语义单独接入；29条本地规则不要求上传服务作为静态配置前提，显示设置和关闭默认附件清列表仍需原子handler | 继续接真实schema／专用handler和最终草稿应用；原始附件值与文件服务资料不开放，创建空控件不代表上传服务已生效 |
| cascader-mobile-display | 级联选择 `CascaderSelect` | 隐藏 `multipleContentDisplay` | 本地知识已登记，PC Flow写入明确拒绝；移动Renderer消费space/wrap，当前Agent语义属性不支持mobile | 如需移动属性操作，先核验并扩展专用处理器与模式契约，不能仅补devices授权 |
| upload-legacy-default | 附件 `Upload` | 历史 `defaultAttachment` 遮蔽启停 | 相关默认附件请求明确澄清；本地不擅自删除兼容键，非默认请求不受影响 | 宿主按明确迁移需求解决冲突，勿用关闭新开关宣称旧默认已停用 |
| checkbox-property-path | 复选框 `CheckboxGroup` | 已有节点的语义属性配置 | 2026-11-30历史缺口已于2026-12-02批量接入补齐：真实目录21条非暂缓语义、49条实际存储操作验证通过，公共属性、排列、反选、选项／默认值、颜色及静态父关系均有处理器 | 每轮验证真实目录和节点授权；保存锁、身份、引用、接口暂缓及PC Flow保持，未代表部署 |
| radio-property-path | 单选框 `Radio.Group` | 基础生成及已有语义属性 | 历史外部待接入缺口于2026-12-02本地补齐：指定宿主 Flow create 白名单及20条非暂缓 PC Flow 属性、颜色和静态父关系处理器；真实 context→Python→Store 验证，不代表部署 | 使用更新宿主携最新 context 重发；保留保存锁、身份保护、模式与暂缓项，新增按受控创建矩阵独立校验；当前宿主类型检查／构建受既有聊天包 loading 子入口缺失阻断 |
| choice-color-handler | 四种选项组件 | 选项内颜色／`enableColor` 与 `options.isColor` | 2026-12-02已补齐四组件真实目录、有界schema及颜色处理器，set/reset实际存储已验证；2026-12-30已有Radio.Group规划／生成按业务语义和固定调色板补齐缺色，中文基础颜色转十六进制，同批真实选项补丁后开启；本地回归不代表部署。历史数组迁移仍未开放 | 编译器原始缺色仍澄清，不暗中或随机补色；其他组件不随本次扩展，保留双属性授权、显式锁、数字迁移门禁及最终候选复验；见包内单／复选框规范 |
| choice-shared-host | 四种选项组件 | 自定义标题、文字、只读显示、公共名称等 | 2026-12-02四组件适用公共子集均已接入；自定义标题／文字／只读显示及名称按真实目录，实际存储证据已覆盖，不再是整个目录缺失 | 同批依赖、节点授权及消费端安装独立验证；模型补名本身不授予能力 |
| choice-parent-relation | 四种选项组件 | 自定义选项内关联父字段／`options.relatedParentField` | 本表单静态配置，无远程接口依赖；2026-12-02四组件专用目录／handler与set/clear/reset存储验证已完成，不作为接口暂缓 | 保留父子身份、业务值、循环与候选复验；不能表达安全跨节点依赖的改绑先解除再建立，12-03新增语义目录仍未开放父关系，不能从已有属性授权推导创建授权 |
| choice-option-patches | 四种选项组件 | `options` 文字、启停、颜色与默认项 | 2026-12-02四组件真实选项补丁、默认值与颜色路径均已接入，209条属性操作（47＋49＋54＋59）整体存储证据全部通过；query/copy未因此开放 | 不增删选项、不改身份或顺序；默认项与显式停用冲突整批拒绝；原始选项动作不是等价安全路径 |
| button-property-host | 按钮 `CustomButton` | 字段标题、自定义标题、显示、按钮文字／类型／尺寸／状态／颜色与事件 | 本地11条语义已登记，静态HTTP(S)外链及四种打开方式、参数、尺寸、名称、启停、排序已完成有界规则；真实宿主整个组件目录未接入。显示以access.visible为权威，旧props.display遮蔽保留澄清 | 接真实目录及按钮事件递归有界schema／专用原子处理器、旧显示兼容来源和最终草稿复验；不扩新增范围，不把配置视作执行事件 |
| helper-property-host | 文本CustomText／分割线Divider／描述文本CustomParagraph | 全部本地辅助规则、主题与兼容颜色、内容对齐 | 本地24条规则已登记；真实宿主缺目录，需按真实公共子集和专用原子副作用接入；不能把textAlign内容居中当成标题对齐 | 真实目录／schema／handlers及resolvedProperties来源、勾选依赖与候选状态完整复验；保留富文本受控范围 |
| media-property-host | 图片上传ImageUpload／轮播图CustomSlider | 上传类型／数量／默认开关、图集、速度及效果 | 本地23／8条语义已登记；真实宿主整个目录未接入，图片选择来源与静态配置分开 | 真实有界目录／handler、图片身份及清理语义、最终草稿复验；不将静态规则作为上传或文件权限授权 |
| slider-custom-title-renderer | 轮播图CustomSlider | 自定义标题／自定义标题文字 | 面板有配置，PC／移动内部Renderer标题直接消费label；本地保存规则不表示自定义标题已渲染 | 外部按明确需求补齐消费链并验证四模式，当前不擅自改为label或删除配置 |
| media-mode-doc-drift | 图片上传ImageUpload／轮播图CustomSlider | 移动Grid及图片上传类型的旧映射文档 | 旧文档称移动Grid不支持且图片上传类型隐藏；当前独立Grid入口及面板代码不同，本次以当前代码为依据 | 后续外部文档维护时按实际入口修正，不从旧映射推断缺少Renderer |
| button-event-runtime | 按钮 `CustomButton` | 内置删除／导入／保存类事件与执行流程 | 当前Renderer未分发这些内置动作，executeFlow仅警告未实现；本地知识和明确拒绝保留，不能因面板已有名称宣称可用；静态外链已独立完成 | 按用户明确需求先实现真实运行时、有界配置和授权；流程来源选择另受接口配置暂缓约定限制 |
| button-mobile-renderer | 按钮 `CustomButton` | 移动Flow／Grid Renderer | 当前无移动Renderer闭环，本地PC规则不授权移动修改；仅登记知识如实说明 | 若明确要求移动组件实施，遵循设计器自己的转换规约，不能以同名PC组件替代 |
| rating-property-path | 评分 `Rating` | 最大／默认分数、半分、外观、图标大小及公共项 | 本地20条语义已完成、真实宿主未接入；保留面板小数，运行时夹紧取整不重写配置；评分0必填失败；历史缺失默认分数不据新建模板推断，查询／复制需真实resolvedProperties | 真实目录／handler／有效值来源及最终草稿复验；不能把modeled-default当作数值标量默认处理器，移动不消费size |
| switch-rating-legacy-default | 开关／评分 | 隐藏defaultValueConfig／enableDefaultValue | 默认值请求遇undefined/formula或显式停用会明确澄清，不擅删历史键；其他无关配置保留 | 宿主按明确迁移范围解决默认来源遮蔽，并验证保存与运行时一致 |
| switch-property-path | 开关 `Switch` | 已有节点的语义属性配置 | 本地已完成、外部待接入；2026-11-30登记18条语义，含开关类型、默认开启、代称和真实公共子集；必填／必填提示有意排除，历史未实现状态保留于本条。基础字段仍不输出placeholder/options | 真实宿主接入属性目录、布尔默认与权限处理；移动checkbox适配为Switch且不消费PC size，不据本地测试扩大模式 |
| field-create-extra-props | 当前字段生成组件，属性是否适用须逐组件核验 | 组件尺寸、只读显示、小数位数等新增语义配置 | 12-03 已增加受控 properties、独立创建目录、按属性澄清／合并、中文复核与字段配置定位诊断；基础七项不再是全部上限，已有修改目录不授权新增 | 每轮取本地规则与真实 create.properties/schema/handler 交集，并以1.1／v2及目录版本确认；三端源码、安装部署和真实模型分别验收，不能用修改本批新节点绕行 |
| date-weekdays-creation-handler | `DatePicker` | 可选星期／disabledDays 的新增配置 | 12-03 核验宿主目录声明 weekdays.v1，但现执行器没有对应分支，旧标量回退不能证明正确处理；新增目录明确不发布该项。RangePicker 的 structured-disabledDays 是另一组件的真实实现，不能挪作授权 | 补真实星期组合handler及最终format／days验证后再按组件接入；本轮不修改已有节点行为，不以Agent登记代替宿主处理器 |
| property-rule-linkage | 已登记属性组件；具体规则另核验 | 属性规则／条件联动配置 | 受当前范围限制；属性 rule/linkage 尚无约定的新可写协议 | 明确目标协议与处理器；依赖接口的子项仍按第 3 节暂缓，不混用已有通用动作 |
| options-delete-identity | 单选框／复选框／下拉单选／下拉复选 | 增删已有选项、更换业务 value 或关联目录 | 受当前范围限制；当前语义属性路径保留真实身份，拒绝删除已有选项，不等于普通选项文字也不能改 | 需要完整引用检查、身份／默认项迁移与专用宿主支持；已保存字段的选项配置锁仍需遵守 |
| existing-database-name | 有字段身份的既有节点 | 数据库字段名称／`name` 修改 | 受当前范围限制，属于有意保护；新增时可按规则生成，不是待补普通属性 | 除非用户明确修改身份契约，否则保留禁改，不能借中文别名绕过 |
| semantic-property-modes | 已登记属性组件 | 移动端或 Grid 下的语义属性修改／查询／复制／撤销 | 受当前范围限制；现有语义处理器仅 PC Flow | 需单独核验模式与应用处理器，不能只改 devices/layouts 或删除门禁 |
| three-components-shared-host | `Input.TextArea`、`NumberPicker`、`TimePicker`、`DatePicker` | 自定义标题／自定义标题文字／只读显示 | 部分补齐；2026-11-30 真实目录仅 Input 登记，四类本地规则已复核。2026-12-01 经用户授权在指定宿主为 Input.TextArea 复用三项标量定义，真实 context 的目录、节点授权、stored、完整19动作编译与原子应用/撤销已验证；NumberPicker、TimePicker、DatePicker 仍待接入 | 多行文本本地完成，不代表已部署；其余逐组件核验目录、schema／operations、handler、最终候选、确认卡和应用，不自动复制授权。证据见[接入说明](./doc/ai-chat-property-edit-integration.md#2026-12-01-inputtextarea-公共属性宿主接入) |
| time-hour-step-host | `TimePicker` | `hourStep`（无面板标准名） | 本地已完成、外部未接入；默认模板和 PC／移动 Renderer 消费整数 1–23，默认 1；本地规则／说明／拒绝和独立来源测试已补，真实面板与 AI 目录未开放 | 按明确需求接入真实 create.properties／已有属性的 schema／handler／operations；新增properties可承载不等于该项已获授权，不能只在测试fixture增权 |
| grouped-leaf-properties | 多行文本／数字 | 显示计数器存储叶子、最小值／最大值及提示叶子 | 受当前受控语义限制；本地叶子知识与校验已复核，真实目录通过 textLengthLimit／numericRange 成组处理，不授权独立叶子 | 普通配置使用已支持复合操作；不把缺叶子误报为整个功能未实现，不借原始动作拆开复合效果 |
| time-legacy-effective-values | `TimePicker` | `hasClear`／`timeFormat` 历史运行时兼容值 | 已核验；不新增普通写入语义。timeFormat 遮蔽最终 format 时相关请求明确澄清；hasClear 在 allowClear 缺失时由 Renderer 回退，目录标量默认不等于兼容有效值 | 当前值问答应使用真实 resolvedProperties；不把历史兼容键升级为可写属性 |

证据入口：[组件目录](./specialized-agent-package/specs/components/README.md)、[选项规则](./specialized-agent-package/specs/components/choice.md)、[属性规范](./specialized-agent-package/specs/properties.md)、[动作规范](./specialized-agent-package/specs/actions.md)。

前轮复核四种选项组件及日期、日期区间、级联选择和附件，随后复核文本、按钮、分割线、图片上传、开关、描述文本、轮播图和评分；2026-12-01再复核本次17类组件。仍未审计设计器其余全部组件，因此不对未列条目给出“都可配置”的结论。后续发现“本地已登记、宿主未接入”的具体属性时增加对应条目，不沿用过期的 Input 未开放列表。

## 5. 不应误列为暂缓的事项

- `isUnique/uniqueMessage`（不允许重复值／提示内容）只配置字段属性，不要求查重服务；值是否重复由设计器负责。当前 Input PC Flow 的本地接入仍受本轮真实目录及节点授权限制，不能因运行时需要查重就把配置列为接口暂缓。
- `textLengthLimit` 对应显示计数器和输入长度上限，`formatValidation` 对应格式校验的复合语义；没有开放底层叶子不等于整个功能缺失，不能重复记为待新增独立写入。
- 知识说明可以解释已登记的规则与限制；不支持修改不等于没有知识。读取当前值仍走独立授权，不能用本待办替代读取许可。
- 只读显示、自定义标题等已经有本地修复记录的能力，不再沿用早期“完全未支持”的结论；实际范围见当前[属性规范](./specialized-agent-package/specs/properties.md)。本文不把已有本地修复当作线上部署证明。

## 6. 后续新增条目需记录的信息

新增缺口沿用稳定 ID；已存在条目更新原条目，不重复创建一套清单。每个条目至少记录：

| 信息 | 填写要求 |
| --- | --- |
| 组件身份 | Schema componentName 与已核验中文名；未知时明确待核验 |
| 属性身份 | 面板标准中文名、父级位置、语义键和存储键；用户称呼与标准名分开 |
| 受影响路径 | 新增、已有修改、清空／重置、查询、复制、撤销、知识说明分别标明；端、布局、保存锁单独说明 |
| 当前层次 | 本地规则、IR、模型识别、真实宿主目录／handler、消费端和实际产物缺哪层 |
| 具体原因 | 暂缓决定、未实现、接口依赖、协议缺口或有意保护；不统一写成“未转换” |
| 来源证据 | 设计器实际路径、日期、文件／符号及本地规则／测试入口；未重新核验的历史证据注明时点 |
| 接口依赖 | 配置本身需要哪些资料或校验；只记录用途和已确认契约，不记录令牌、账号凭据或猜测 URL |
| 完成条件 | 用户恢复要求、允许范围、真实 handler／schema／权限、必要验证及外部接入证据 |
| 进展与验证 | 最后更新日期、实际完成层、执行的测试与结果；源码、打包、安装、部署分别记录 |

## 7. 补齐与关闭条目的规则

1. 用户明确要求处理具体条目后，重读 [AGENTS.md](./AGENTS.md)、[转换规范](./component-conversion.md)和目标设计器自己的规范；复核当前源码，不能仅使用本文的历史结论。
2. 暂缓项只有用户明确恢复才进入配置实现。记录真实接口需求与授权范围；本地可复用规则集中维护，外部修改按授权执行，不默认开发接口或开启新能力。
3. 按转换规范完成来源双向对账、标准中文名与选项核验、所需 IR／引导、授权、宿主处理器、最终草稿复验及相应回归。配置与运行时执行的依赖分开。
4. 只能关闭本次已完成的组件、属性、模式和操作路径；其余保留原状态。模拟 fixture、知识说明可用或接口可访问不能代替实际配置验证；本地完成也不能标记已部署。
5. 已完成条目保留 ID 和历史，写明完成日期、改动位置、测试证据与仍有限制；如发现回归或宿主变更则重新打开。同步相关组件规范与接入文档，本文只保留缺口及进展摘要，不复制完整规则。

## 8. 更新记录

| 日期 | 变化 | 证据与未完成范围 |
| --- | --- | --- |
| 本轮关联字段扩展 | 参照Input恢复其余21类真实relatedField，明确包括Input.TextArea；同名组件登记共享处理，指定设计器目录及原子Apply同步 | Agent203项核心、设计器302项核心、实际Python→宿主22类、Renderer12项通过，designer类型检查及构建通过；正式合同仅新增21条关联属性，四模式profile同步及--check通过。仅PC Flow已有顶层字段set／改绑／clear，未打包／提交／部署，平台模型及真实业务服务未验收 |
| 2026-12-01 | 转换关联流程、人员、部门、关联表单／文档／数据、富文本、编号、运算、国家地区、进度条、幻灯片、数据级联、项目ID、收发文单位、重复周期、消息提醒；共37类属性登记、仍10种基础字段 | 934条来源均处理，374条本地语义含暂缓知识；静态配置与接口配置、真实宿主目录及运行时分别记录，外部只读；未打包、安装或部署 |
| 2026-12-01 | 数字按用户25项面板清单及其子配置固定公共组合；原始动作限制为既有基础字段键；ai-chat 数字确认补齐八项中文名及复合值摘要 | 保留32条本地语义，数据库字段名称既有禁改，关联字段／公式暂缓，三项公共宿主缺口及PC Flow门禁不变；数值范围仍用复合入口，不宣称已部署 |
| 2026-12-01 | 按用户明确24项面板清单收口多行文本；related-textarea 从内置语义移除，计数器只保留复合入口，内部样式与原始props绕行拒绝 | 数据库字段名称仍仅新增命名；Agent513项、宿主160项、确认投影22项通过，中文确认已本地构建，未打包／安装／部署；完整清单见文本规范 |
| 2026-11-30 | 初建待办；登记关联字段、公式默认值、监控字段和本地已知操作限制；记录接口属性配置暂缓决定 | 当时仅核对本仓库规范与相关源码，未全量审计外部组件、未调用接口、未修改运行时限制或宿主代码 |
| 2026-11-30 | 全量复核多行文本、数字、时间；更新具体暂缓项、公共目录缺口和新增 IR 边界 | 依据用户指定设计器当前磁盘源码，见[来源对账](./doc/component-property-inventory.md#2026-11-30-三组件全量转换复核)与对应族规范；本次仅改 Agent，未调用接口、未扩张 IR／模式、未安装或部署 |
| 2026-11-30 | 继续全量转换单选框、复选框、下拉单选、下拉复选；关闭 checkbox-property-path 本地缺口、登记 Radio.Group 生成／属性链路；补选项补丁、默认、颜色和本表单静态父关系 | 真实宿主 create 白名单及属性目录仍缺单／复选框；颜色开关、父关系与公共目录缺口保留。关联父字段无接口依赖，不能误列接口暂缓；完整来源与验证见[四选项复核](./doc/component-property-inventory.md#2026-11-30-四选项组件全量转换复核) |
| 2026-11-30 | 完成日期、日期区间、级联选择、附件来源对账及本地规则；继续完成文本、按钮、分割线、图片上传、开关、描述文本、轮播图、评分，补按钮静态外链有界事件及组件有效值来源 | 两批来源208＋358条均处理、未处理0，第二批104条语义；最终全量509项通过。监控配置仅适用于计算组件，已修正相关候选归类。接口配置暂缓、真实宿主目录／handler、按钮移动及未实现事件运行时分别保留；外部只读，未打包或部署 |
