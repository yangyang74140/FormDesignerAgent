# 按钮 `CustomButton` 全量属性转换

2026-12-02 更新：已纳入受控辅助组件创建，静态键见[创建矩阵](./README.md#2026-12-02-受控创建矩阵)，实际接入验证见[接入记录](../../../doc/ai-chat-property-edit-integration.md#2026-12-02-批量组件双授权接入)。下文未新增／目录缺失为此前转换时点。onClick仍为既有EVENT_SCHEMA静态HTTP(S)事件配置，不改成消息字符串，不执行按钮动作；远程事件来源和脚本仍拒绝。CustomButton 移动 Flow 未注册，不能借 PC 创建规则开放。

核验日期：2026-11-30。只读来源为用户指定 `ts-ui-ai-form-frontend`，HEAD `feca92c1eab81ab3c7e159a52e49b3d4a68b5e49`；调查期间仅 `packages/form-designer/package.json` 已有改动，未修改外部项目。来源逐项机器审计为会话文件 `button-conversion-audit.json`。规则在 `form_generation/components/definitions/CustomButton.py`，公共 helper 行为复用 `_shared/helper.py`，当时只登记属性和知识路径，未扩展基础字段、七槽位 IR、选项组件或 Grid 操作；当前创建与属性接入按上段及创建矩阵判断。

## 来源、筛选和默认

直接来源 `packages/form-designer/src/configs/component-metas/helpers/button.meta.ts` 定义 `componentCategory=helper`、`supportedCanvasModes=[flow,grid]`、`fullRow=true`、`valueProperty=value`。`valueProperty` 只是注册信息，按钮没有输入值编辑或默认值面板，不能据此开放值操作。

公共候选来自 `sharedProperties.ts`，筛选前 14 个属性：基础 6 项 `label/enableCustomTitle/customTitle/name/extra/extraType`，布局 8 项 `edit/display/disableManualEdit/hideTitle/readOnlyDisplay/textAlign/labelPosition/size`。按钮实际选择其中 6 项：前三种标题、身份 name、display、hideTitle。其余 8 项不继承；其中公共 size 被按钮自己定义的 size 替代。按钮另有 6 个专有面板项，故实际面板 12 项，包含不可修改身份 name；Agent 组合 11 条语义规则。公共分组“布局属性”是标题，不计作属性。候选、事件子配置、隐藏运行时和内部键独立记账，不能把 11 条注册规则当作来源总数。

| 面板项 | Agent 语义／存储 | 类型、默认与行为 |
| --- | --- | --- |
| 字段标题 | label | 字符串，最多50字符，不可空白；meta默认“按钮”；与按钮文字分开。reset恢复默认 |
| 自定义标题 | enableCustomTitle | 布尔，默认false，关闭保留文字 |
| 自定义标题文字 | customTitle | 字符串，最多50字符，默认空串；非空配置依赖最终开关开启，保留本批action依赖 |
| 数据库字段名称 | name | meta默认空串；已有节点身份禁改。按钮 helper 身份不等于普通数据库字段可重命名 |
| 按钮文字 | buttonText | 字符串，默认“按钮”，空串可存储并显示为空；clear空串，reset“按钮” |
| 按钮类型 | type | primary/normal/text，默认normal；三个图像选项的原始label均空，图像与值同名，不伪造中文选项。Renderer映射primary/default/link；历史secondary仅运行时兼容 |
| 按钮尺寸 | size | small“小”/medium“中”/large“大”，默认large；历史middle仅兼容。不是公共“默认／大／小”，不继承公共medium默认 |
| 按钮状态 | buttonStatus | normal“普通”/disabled“禁用”，默认normal；禁用有真实Renderer证据，不映射edit、readOnly、disabled或禁止手工编辑 |
| 按钮颜色 | buttonColor | ColorSetter输出hex字符串；允许3/4/6/8位hex或空串，默认未配置。normal保持白底、颜色作用于边框；primary/text作用于背景。clear/reset空串恢复无自定义色，不开放CSS、URL、对象 |
| 按钮事件 | onClick | 专用复合值，默认未配置；set/copy接受原有`executeEvent`结构中的有界静态HTTP(S)外链列表，包含名称／启停／顺序／静态参数／打开方式／窗口尺寸；clear/reset为`{executeEvent:[]}`，unset拒绝。配置和清空都不执行事件 |
| 显示 | display → access.visible | 面板复用DISPLAY_PROPERTY带accessKey=visible，PropertyPanel真实读取access并调用applyAccessToggle；缺省true，关闭联动关闭editable/required/forbidManualInput，保留兼容props.required。Renderer还独立读取历史props.display=false；不删除、覆盖该键。开启显示若仍有旧隐藏门禁则澄清 |
| 隐藏标题 | titleHidden → hideTitle | 布尔，缺省false。Flow辅助组件内部控制标题；Grid内部标题总是被抑制，独立标题格不由该属性擅自删去 |

公共字段的描述、描述显示方式、编辑、禁止手工编辑、只读显示、标题对齐与位置不适用于按钮面板；不继承required、requiredMessage、relatedField、placeholder或defaultValue。没有证据的属性请求明确拒绝。

来源审计共72项，已逐项处理72项，未处理0项：14个筛选前共享候选、6个按钮专有面板项、40个事件子配置／分支组、12个隐藏运行时／内部项。分组项保留全部子键映射，不能把组合键数量理解成单个JSON叶子数量。处置中明确区分本地规则完成但宿主未接入、接口暂缓、禁止代码、运行时未实现和有意排除。静态外链使用原有完整值配置，不要求另造事件补丁协议；真实宿主授权仍独立决定可执行提案。

## 事件及所有子配置

来源为 `custom-event-setter/event-setter-panel.tsx`、`ParamsConfig.tsx`、`flowParams.tsx`、`SystemParameters.tsx`、`components/SelectPage/index.tsx`、`SelectMenuTree/index.tsx`、`SelectFlow/index.tsx`，消费者为 `form-renderer/src/fields/CustomButtonField.tsx`。`CustomEventSetter`只适配对象与运行时appId/formId；Renderer另兼容JSON字符串、`{value:string}`包装和运行时函数。这些历史形态可以按读取授权保留快照，不能据此开放任意可写JSON或函数。

| 来源项 | 结构与实际语义 | 本次处置及恢复条件 |
| --- | --- | --- |
| executeEvent列表 | 按数组顺序串行执行，单条失败仍继续；id为事件身份，type区分customize与内置来源，actionType为执行动作，name事件名称最多50字符，entity.isOpen=false跳过；面板可新增、删除、启停、拖动 | 静态外链子集支持完整列表set/copy：增删、改名、启停与排序都在同一onClick值表达；保留真实before。既有ID原样保留，不合成ID；未提供ID时不补。只接受type=customize/actionType=openPage，未知事件或混合禁用脚本仍整批拒绝 |
| 执行动作 | 自定义下拉仅openPage“打开页面”、executeFlow“执行流程”、executeJavaScript“执行JavaScript” | 已逐项核验，没有可独立完成的静态本地消息／重置等事件，不能发明动作 |
| 链接类型 | systemPage“系统页面”、systemMenu“系统菜单”、external“外部链接” | 子配置按下列真实依赖分类 |
| 系统页面 | `systemPage.bindMode=page/formPage/flow`；page.pageId路径；formPage.formId路径、pageType(new新建/edit编辑/detail详情)、params；flow.flowId、flowName、flowTitle、params、extension | 选择页面／表单／流程依赖queryPageForm/queryPageFormTree/getFlowBaseInfoList等接口，按约定暂缓；恢复需用户明确指定、真实目录身份与权限、参数schema及处理器 |
| 系统菜单 | systemMenuId路径、systemMenuTarget.appId/pageId；运行时可再getMenuBindPage解析绑定目标 | 配置调用creatandQueryAll/queryMenuTree等，按约定暂缓；缓存target不是手填ID授权 |
| 外部链接 | external.url、params；参数名customizeField非空且不能含中文，参数值customizeData；运行时还兼容name/key/value旧键 | 本地实现完整静态HTTP(S)公网域名或公网IP及静态自定义参数；相对／协议相对地址、特殊协议、本地／私网／多播／保留IP、账号密码、已知凭据、动态表达式与额外字段拒绝。URL不联网解析，实际访问权限由宿主负责；旧name/key/value只读保留，不转换为可写输入 |
| 打开方式 | current“当前页面”、new“新页面”、modal“弹窗”、drawer“抽屉” | 四种方式均在已授权静态external父事件内配置，不新增游离属性。Renderer当前页导航、新页window.open或iframe为后续真实点击行为，Agent不执行 |
| 弹窗／抽屉尺寸 | width/widthUnit，弹窗另height/heightUnit；单位px/%；setter在modal要求宽高，drawer要求宽；Renderer未配置回退弹窗80vw/80vh、抽屉50vw | 本地使用正数字符串与显式单位，百分比不超过100；弹窗宽高、抽屉仅宽，缺失或空串则澄清。保留setter对隐藏输入输出的空串与单位占位；current/new非空尺寸及drawer非空高度拒绝。不接受CSS字符串或数字类型，不靠运行时缺省掩盖不完整配置 |
| 页面参数行 | id、fieldName（新建目标字段）、isDefaultDataId、valueType、formField、customizeField、customizeData、paramName；“参数名称／参数值”父级下自定义值customize、表单字段formField；旧数据name/key/value兼容 | 表单字段需getFieldListForButtonEventParam；新建页去掉默认数据ID，编辑／详情只规范已有默认ID行且不强制新增。静态external仅接受valueType=customize、customizeField、customizeData与可选id；非空ASCII参数名与ID分别唯一，不接受额外系统／表单参数键，不额外造槽位 |
| 系统参数 | categoryId分类、paramKey真实键、paramName显示名；分类过滤FLOW，选择后存键及展示名 | categoryList/systemParametersList接口依赖，按约定暂缓；不收集凭据或伪造系统参数 |
| 执行流程 | entity.flow.appId/flowDefId/fieldGroups；选择应用和流程调用getEnabledAppInfoList/getEnabledProcessListByAppId；参数资料还getProcessCustomNodeConfig/getBasisValue | 配置依赖接口，按约定暂缓；当前Renderer仅警告executeFlow未实现，不能宣称已执行流程 |
| 流程参数组 | groupId/groupName/basisValue/fieldList；字段id/fieldName/fieldId/fieldType/isArray/required/description/valueType/customizeData/formField/paramName；取值方式主表formField、自定义customize、子表subTable:ID，字段选项getFormField | 配置需流程及表单资料，按约定暂缓；恢复需组与字段身份、类型、来源、必填、主子表引用、最终候选与并发校验 |
| JavaScript | entity.javascriptCode，setter提供CodeMirror并写明可使用window/document/await；Runtime构造AsyncFunction执行。步骤条复用面板另有enableStepBarValues与示例插入入口，按钮meta未开启 | 当前禁止JS/eval/任意公式，不转换为可执行配置；不执行来源脚本 |
| 历史内置动作 | batchDelete批量删除数据、importData导入数据、deleteData删除数据、createAndSave新建保存数据、updateAndSave编辑保存数据、saveAndCreate保存数据并新建、saveAndCopy保存数据并复制 | setter只显示已有标签且不能换动作或事件名，当前Runtime未分发；知识说明保留，新增与执行均拒绝。恢复需真实实现和有界协议，不能将标签当作可执行支持 |

静态子集沿用原有结构，例如：

```json
{
  "executeEvent": [{
    "type": "customize",
    "actionType": "openPage",
    "name": "查看帮助",
    "entity": {
      "isOpen": true,
      "linkType": "external",
      "openMode": "new",
      "external": {
        "url": "https://example.com/help",
        "params": [{"valueType": "customize", "customizeField": "from", "customizeData": "form"}]
      }
    }
  }]
}
```

事件与参数id可选，若提供须为1–100位ASCII字母数字下划线或连字符；不合成事件ID，不改写输入值。参数名称1–100字符，限ASCII字母数字及`_.~-`；参数值须为非空字符串，最长2000字符。事件最多100条，每条参数最多100条，URL最长2048字符，名称最长50字符；名称50来自面板，其余数量／长度／字符范围是本地受控边界，不冒充设计器原始上限。URL原有query与参数行同名时，后续Renderer的`URLSearchParams.set`会用静态参数值覆盖原query；规则保留两者原值，禁止重复参数行产生隐式覆盖。明文／编码控制字符、脚本协议与动态插值、URL用户信息、已知凭据键和凭据标记均拒绝。不联网解析域名，不保证目标可访问，也不执行任何来源URL。

`onClick`仍要求真实宿主`operations`、专用原子handler、节点修改策略、revision和统一变更协商。schema必须递归有界：对象禁止额外字段，数组声明不超过本地上限的maxItems及items，字符串长度不超过本地上限，枚举只能收窄。宿主可只声明maxItems=0以授权清空；该目录不授权非空set/copy。handler不合成名称；测试用`button-static-event.test-only`明确仅为测试授权。set/copy/clear/reset均检查handler；scalar/access、单日期、平面选项、其他默认值等处理器不能授权事件。unset拒绝；包装JSON、额外headers/凭据/公式、系统参数／表单字段／未开放事件等整批拒绝。clear/reset只恢复真实无事件结果；非空宿主default/clearValue与继承reset拒绝，不能借重置注入事件，也不把meta不存在的键描述为已存空配置。

## 四种模式及共享运行时

| 模式 | 面板／设计事实 | 编辑、查看与共享运行时 | Agent操作 |
| --- | --- | --- | --- |
| PC Flow | helper全行；实际12面板项；customTitle依开关 | FieldNode注入design模式，按钮设计态禁用；外壳access.visible控制显示，helper内部props.display另控制旧隐藏门禁。CustomButtonFieldView直接复用同一Renderer，查看不会自行抹掉按钮事件；禁用仍来自buttonStatus。标题先走公共resolveFieldTitle | 11条语义规则与知识；实际修改／查询／复制需真实目录和策略 |
| PC Grid | buttonDef声明grid，Grid档位none，不移除hideTitle；子表按钮只允许内容区 | Grid内部helper不重复标题，标题由单元格承载；事件仍用共用Renderer。Grid签名稳定器剔除onClick仅用于签名，不代表Schema删除事件；并非普通字段Flow等价 | 当前全局属性门禁拒绝Grid，不能仅补devices/layouts开放 |
| Mobile Flow | PropertyPanel复用PC meta并隐藏size；未有CustomButton稳定移动规则、meta注册或支持映射 | `MOBILE_COMPONENT_SUPPORT`无CustomButton，projectFlowToMobile输出unsupported；MobileField无匹配meta终端显示暂不支持。公共移动权限／显示入口存在不等于按钮Renderer实现 | 属性操作拒绝；知识可以解释 |
| Mobile Grid | 独立MobileGridRenderer与Grid投影确实存在，不能用Flow不支持Grid推断此入口不存在 | projectGridSchemaToMobile保留节点及props后仍进入同一移动支持判断；CustomButton无meta与renderer，依旧unsupported，不忽略按钮事件冒称可用 | 属性操作拒绝；知识可以解释 |

通用运行时 `collectDefaultValues()` 能遍历有name/id的任意节点，公式收集也能读取隐藏`defaultValueConfig/defaultValue/functionFormula`；这证明历史Schema可能被公共代码读取，不证明按钮面板支持这些配置。`monitoredFields/monitoredType`只在Calculate/CustomCalculate专门分支读公式，不能推广成按钮监控属性。按钮不产生表单输入值，元数据valueProperty、value、style/className、__designMode/__hideLabel/__canvasLayoutMode等运行时注入、窗口状态/pageId/iframe等内部状态、id/identifiers及name均有明确排除记录。用户请求已知隐藏配置可说明边界，但不增加可写键。

## 授权、操作与验证

实际宿主 `property-engine-catalog.ts#createPropertyDefinitions()`仅七类，无CustomButton条目，不能用本地规则或测试fixture宣称已部署。`create.writableProps`、`properties`独立；本次不开放按钮创建、原始props修改、平面选项或转换新增。`form.property.change`仍编译既有`form.apply_property_change`，固定目标、before、dependsOn、单一actions、Apply和保存分离不变。查询与复制来源按真实读取策略；历史onClick快照可以读取，copy仅接受已校验的完整静态事件或空配置，历史包装／系统事件／脚本不转为可写值。撤销继续独立真实事务历史，不新增按钮专用动作。

普通标量set/copy按真实类型及宿主schema，clear仅具有空值语义的文字／颜色／布尔，枚举状态与尺寸不猜清空值。reset按真实默认；unset仅在真实宿主明确allowUnset且有合法删除语义时允许，身份、权限和事件不通用删键。按钮自身属性没有lockAfterSave；宿主系统／保存／lockedProperties/readOnlyProperties继续生效。自定义标题依赖与重复别名冲突使用现有批次校验，不能将配置按钮禁用与执行事件串用。

持久测试入口：`PYTHONPATH=specialized-agent-package/tests python3 -B -m unittest test_button_conversion -q`，父任务永久登记后实跑19项通过；与媒体、静态内容共享helper引用者合跑46项通过。覆盖独立来源清单及事件fixture、标准中文名、尺寸选项、组合排除、合法非法、清空重置、显式unset授权、保存与节点锁、handler与递归有界schema、静态四种打开方式／名称／启停／顺序／参数／尺寸、列表与字符串边界、特殊地址与凭据／表达式拒绝、混合事件整批拒绝、公共权限及旧门禁、依赖勾选、复制／读取、无读取权的知识、模型可见目录／两条模拟模型流水线、四模式与原始动作绕行。模拟模型证据只覆盖编排和元数据，不代表真实模型、外部应用或部署验收；测试未访问URL、执行事件或调用来源接口。验证结果与来源计数保存在机器审计中。
