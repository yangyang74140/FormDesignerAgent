# 表单设计器 Agent 业务规范

本目录是本 Agent 的业务契约入口，与运行时代码一起维护。平台 SDK 与事件机制仍以仓库根目录的第三方开发指南和平台接口参考为准。

## 按问题阅读

| 问题 | 规范 | 运行时位置 |
| --- | --- | --- |
| 动作名称、payload、定位、顺序与失败 | [表单动作](./actions.md) | `form_generation/action_rules/` |
| 字段移动、已有纯移动实时执行、新增待应用及真实回执 | [字段位置移动](./actions.md#字段位置移动) | `action_rules/component.py`、`proposal.py`、`component_workflow.py`、消费端及宿主 |
| 未应用提案续改、基准、快照与保留动作 | [续改契约](./actions.md#未应用提案续改1311) | `proposal_revision.py`、`component_workflow.py` 规划及共享工作步骤、提案编译入口 |
| 组件列表、组件属性与单项规则知识说明 | [说明查询契约](./properties.md#组件与属性知识说明2026-11-30) | `form_generation/reference.py`、组件注册规则 |
| 公共属性、面板标准中文名、语义值、授权、清空与依赖 | [属性规则](./properties.md) | `form_generation/components/common.py`、`registry.py`、`properties.py` |
| 组件默认值模式、内容类型与内部无损归一 | [默认值规则](./properties.md#组件默认值模式与内部需求归一) | 组件及共享族规则、`components/registry.py`、`component_workflow.py` |
| 哪些组件支持生成或属性修改 | [组件目录](./components/README.md) | `form_generation/components/` |
| 如何从真实设计器转换组件或属性到 Agent | [组件与属性转换规范](../../component-conversion.md) | `components/`、`host.py`、`modes.py` 与对应编译入口；按用户指定路径核验宿主 |
| 文本、数字、日期时间、选项的特殊规则 | 组件目录中的各族规范 | `components/definitions/<组件名>.py`；复用处理在 `_shared/` |
| 22类已有组件关联字段、两轮来源／字段选择与真实目录 | [公共关联规则](./properties.md#选择关联表单字段)、[三端接入](../../doc/ai-chat-property-edit-integration.md#单行文本关联字段两轮澄清接入) | `related_fields.py`、`definitions/_shared/related_field.py`、同名组件显式登记、`component_workflow.py`及宿主专用处理器 |
| 已有单选框开启颜色、业务语义与固定调色板、中文颜色转十六进制 | [单选框配色](./components/choice-groups.md#单选框配色生成与中文颜色2026-12-30) | `definitions/RadioGroup.py`、`components/registry.py`、`component_workflow.py`及`property_generation.py` |
| 级联静态树重配、实际变化原子清默认、入库路径及引用保护 | [级联数据源](./components/cascader.md#静态数据源重配2026-12-30) | `definitions/CascaderSelect.py`、属性编译器、真实宿主structured-options.v2及ai-chat树投影 |
| 级联模型固定填空、Python模板构树、不放开Native children禁键 | [填空边界](./components/cascader.md#模型固定填空与程序构树)、[实现说明](../README.md#级联数据源固定填空与程序构树) | `CascaderSelect.py`填空Schema／构树器及`component_workflow.py`规划／生成／回答／续改compiler |
| 显示计数器执行规划、默认200／自定义问答及一次普通漏项修复 | [计数器流程](../README.md#显示计数器的规划补值与片段修复)、[文本规则](./components/text.md#默认值长度与复合格式) | 文本共享规则、`components/registry.py`、`component_workflow.py` |
| form_context.v2、本地静态能力profile、完整最新画布与按需规则 | [属性输入合同](./properties.md#静态能力profile合同2026-12-04)、[Agent README](../README.md) | `capability_profile.py`、`context_contract.py`、`requirements.py`、`model_context.py`、根目录`sync_component_contracts.py` |
| 宿主输入与最终提案外层 | [Agent README](../README.md) | `proposal.py`、`agent_definition.py` |
| 三端展示、确认、应用与保存 | [接入说明](../../doc/ai-chat-property-edit-integration.md) | 消费端与设计器宿主另行实现 |
| 新增字段扩展配置、属性澄清及定位诊断 | [新增语义属性](./actions.md#新增组件语义属性2026-12-03) | `creation.py`、`field_property_questions.py`、字段编译与澄清入口 |
| 组件转换、同名属性迁移与转换前业务确认 | [转换迁移与澄清](./actions.md#转换属性迁移与问题澄清) | `conversion.py`、`conversion_guidance.py` |
| XLSX 字段说明表／数据表转新增字段 | [附件需求转换](./actions.md#xlsx-需求材料转换1270) | `requirements.py`、`excel_requirements.py`、现有字段补齐与编译 |
| 表单容器属性、背景及边框 | [表单容器配置](./properties.md#表单容器配置1271) | `form_config.py`、`requirements.py`、`model_context.py`、原始／混合动作编译 |

## 2026-12-02 创建与属性批量接入

用户已选择33类组件同时打通新增与已有属性配置。历史“十种／七槽位／仅属性登记”记录按其日期理解；当前创建目录、静态props与类别规则以[动作规范](./actions.md)及[组件目录](./components/README.md)为准。创建与已有属性分别授权，不用属性登记扩大create，不用create扩大原始修改／转换；接口配置暂缓、身份／保存锁、整批候选及PC Flow属性门禁不变。原 Input、Input.TextArea、NumberPicker 收口保持。本地实现、真实宿主集成和实际部署须分别提供证据。

## 代码结构

```text
form_generation/
├── proposal.py          # 统一编译入口、字段动作编译与顺序
├── component_workflow.py # 稳定骨架、按需静态串行工作阶段、当前缺口澄清与整批汇总
├── properties.py        # 属性提案编排、宿主授权、批次依赖
├── drafts.py            # 单一动作草稿、动作 ID 与依赖结构校验
├── completion.py        # 生成结构缺口的冻结 IR、原生补齐与整批复验
├── guidance.py          # 场景推荐校验、宿主指纹及共享回答工具
├── field_conflicts.py   # 新增及草稿续改的同名检查、原生题组和自定义回答
├── field_questions.py   # 简短业务标题、自定义字段同题表单与确定性回答解析
├── field_property_questions.py # 新增属性的枚举、数字、布尔和复合业务子题
├── creation.py          # 独立创建语义授权、版本、组件规则及字段配置诊断
├── field_clarification.py # 部分字段结构、当前新增候选与共享业务解析
├── host.py              # 宿主目录和节点身份读取
├── persistence.py       # 真实入库证据、替换资格与原始存储写入保护
├── conversion.py        # 单动作原子替换授权、迁移及目标属性整批验证
├── conversion_guidance.py # 整批转换冻结、原生引导确认、属性补齐与延期
├── modes.py             # 规范端/布局、默认值、冲突与能力范围
├── capability_profile.py # 已核验静态能力引用、仅收窄限制与完整快照契约
├── context_contract.py  # 内部已解析授权与包内执行定义解析
├── requirements.py      # 当前按需规则范围及草稿续改IR范围校验
├── model_context.py     # 轻量索引与第二阶段按需模型视图
├── reference.py         # 已登记组件／属性知识说明，不读取画布当前值
├── action_rules/
│   ├── __init__.py      # 动作名称、能力声明与校验分派
│   ├── component.py     # 新增、修改、选项、移动、删除、转换
│   └── extensions.py    # 当前已开放的表单容器配置校验
└── components/
    ├── __init__.py      # 组件规则公开入口
    ├── registry.py      # 显式注册，组合公共与组件规则
    ├── common.py        # 公共属性与权限语义
    ├── validation.py    # 共享结构校验与拒绝诊断
    └── definitions/
        ├── __init__.py  # 空包标记，不重复注册
        ├── Input.py
        ├── InputTextArea.py  # 对应 Input.TextArea
        ├── NumberPicker.py
        ├── DatePicker.py
        ├── RangePicker.py
        ├── CascaderSelect.py
        ├── Upload.py
        ├── CustomText.py
        ├── CustomButton.py
        ├── Divider.py
        ├── ImageUpload.py
        ├── Switch.py
        ├── CustomParagraph.py
        ├── CustomSlider.py
        ├── Rating.py
        ├── TimePicker.py
        ├── AssociateProcess.py
        ├── AssociateForm.py
        ├── AssociateDocument.py
        ├── AssociateData.py
        ├── ProjectId.py
        ├── PersonSelect.py
        ├── DepartmentSelect.py
        ├── CorrespondenceUnit.py
        ├── RichText.py
        ├── SerialNo.py
        ├── Calculate.py
        ├── AreaCascader.py
        ├── CustomProgress.py
        ├── PowerPoint.py
        ├── CustomDatasourceCascader.py
        ├── RepeatCycle.py
        ├── MessageRemind.py
        ├── SelectSingle.py
        ├── SelectMulti.py
        └── _shared/
            ├── __init__.py
            ├── text.py      # 文本默认值、长度限制等共享处理
            ├── temporal.py  # 日期时间默认值、范围等共享处理
            ├── helper.py    # 辅助组件真实公共子集与共享行为
            ├── association.py # 关联组件真实共享静态规则与暂缓处理
            ├── organization.py # 组织选择真实共享规则与来源限制
            └── choice.py    # 选项身份、默认项等共享处理
```

日期、日期区间、级联选择和附件的来源规则分别见[日期时间](./components/temporal.md)、[日期区间](./components/date-range.md)、[级联选择](./components/cascader.md)、[附件](./components/attachment.md)。本次新增三类只登记属性和知识说明，基础字段生成范围保持十种；说明索引与生成目录分别管理。随后八类转换见[静态内容](./components/static-content.md)、[按钮](./components/button.md)、[图片／轮播图](./components/media.md)、[开关／评分](./components/switch-rating.md)。2026-12-01 继续转换17种组件，见[关联与项目](./components/associations.md)、[人员／部门／单位](./components/organization.md)、[富文本／编号／运算](./components/rich-number-calculation.md)、[国家地区／进度条／幻灯片](./components/region-progress-presentation.md)、[数据级联／重复周期／消息提醒](./components/cascade-cycle-reminder.md)；共三十七类属性登记，基础字段仍十种。各组件以真实公共子集组合，接口依赖配置继续暂缓，新增登记不代表真实宿主已接入。

对外继续使用 `compile_form_proposal()`。内部通过 `action_rules.validate_action()` 校验动作，通过 `components.get_component_rules(componentName)` 获取已组合的规则；`property_names(componentName)` 提供属性集合。注册表返回的规则用于读取快照、操作语义、校验、模拟和依赖处理，宿主授权仍由属性编排层验证。

## PC 双确认补充

PC 双确认按意图选择：整表推荐 `shared.form-create-confirm`；局部字段或属性变更 `shared.form-change-confirm`。空表也能直接新增字段，非空整表推荐使用增量协议，遇到[同名字段](./actions.md#空表单与同名字段)先澄清。新增 `form_changes` IR 路由；`contracts.py` 管协商，`proposal.py` 管有序混合及重叠拒绝。所有可写路径均要求当前新能力，缺失明确拒绝；属性规则与联动暂不支持。详见[动作规范](./actions.md#2026-11-25-pc-双确认与统一变更)。单一 actions 和宿主复验边界保持不变。

## 单一动作输出契约与实施边界

最终 output 为 `{form_proposal: proposal}`。修改提案以顶层 `mode/actionVersion/actions` 为唯一执行草稿；每条动作包含 `actionId/action/payload/dependsOn/display`，普通确认的 `presentation` 仅含注册 `kind/title`。属性变更的原状态在 `preconditions.before`，新值仅在 payload；不输出 result、validation、after 或重复字段/属性清单。查询仍是只读 `component_property_query` 的 items，无动作；撤销使用 `component_property_undo` 专用展示及顶层动作。

ai-chat 按 actionId 勾选并直接编辑唯一草稿，提交 `{proposal: 最终已编辑且已选择的提案}`，宿主独立接收 Apply 幂等键。依赖缺选不能静默代选；字段下标相关子集必须复验，只有整批纯新增、显式 root index 连续且可证明独立的序列可重算位置，其他复杂位置子集拒绝。名称、payload、前置条件与错误语义以[动作规范](./actions.md)和[属性规则](./properties.md)为准。

protocol、动作名称及模型输入 IR 保持不变；contractVersion 按当前新建、变更或专用查询/撤销契约确定；schemaVersion 是可选画布元数据。此次结构调整不增加旧格式解析、迁移、v1/v2 分流或 FormSchema 版本门禁。平台事件和最终 output 通道沿用真实既有机制。

2026-11-23 指定本地设计器已接入 PC Flow 既有属性处理器的新契约；其他能力仍须逐项核验。**规范存在、本地测试通过或 Agent 返回 ready 均不证明宿主已经部署或具备其他执行能力。**区分以下事实：

- **Agent 实现**：以本地编译器和回归测试验证的行为为准。
- **宿主授权**：每轮真实 capabilities、节点策略、处理器与修订信息共同决定能力；本地注册不授予执行能力。
- **三端联调**：ai-chat 同期调整，宿主解析、编辑后复验、原子应用、幂等、撤销和保存仍须按[接入说明](../../doc/ai-chat-property-edit-integration.md)完成并验收。

2026-12-02 基础新增从旧十类扩为36类，显式创建规则、模型候选、自定义类型与编译器共用 `FIELD_COMPONENTS`，并取本轮真实宿主 create 授权交集；人员类型／人员选择归一为 PersonSelect。新增七槽位、原始更新／转换和属性语义范围分别维护，静态级联示例树不开放新增，详情见[当前组件新增目录](./components/README.md#基础新增范围2026-12-02)。此前按日期记录的“仅属性登记”描述历史阶段，不覆盖此次基础新增；复杂属性与接口暂缓仍独立保留。

## 维护规则

新增动作时更新动作规范、动作注册表、对应校验器和编译入口测试。新增组件或属性必须先从宿主真实源码、已核验资料及 capabilities 确认，不能根据组件名或常见控件经验猜测。确认后在 `components/definitions/` 新增同名文件（点号组件名使用无点号文件名并在注册表显式映射），复用公共与已有共享规则、维护具体组件差异，并同时定义类型、适用范围、默认/清空/继承、条件、锁定和复杂处理。只在实际复用时提取 `_shared/`，不为尚未开放属性路径的组件创建空文件。缺少证据时标记待核验；不要只增加属性名称白名单。

业务规范不写入第三方开发指南；根目录 AGENTS.md 维护约束与导航，包 README 维护支持范围，三端接入文档维护接入流程。跨文件引用同一事实时以链接为主，避免维护多份完整属性表。Markdown 用于说明契约，不会在运行时自动注册能力或被模型自动读取。
