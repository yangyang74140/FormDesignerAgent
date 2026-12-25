# FormDesignerAgent

## 项目开发工具

本项目通过 [`.github/mcp.json`](./.github/mcp.json) 提供 Driver AI 的资料和生命周期两个 Streamable HTTP MCP 配置，通过 [二开开发 Skill](./.github/skills/agent-development/SKILL.md) 使用配套流程。原始 1.0.0 工具包的四个文件保存在该 Skill 的 `resources/`，未改写原文和摘要；不放入 `specialized-agent-package/` 上传源码目录。

**本机填写 Token：**打开仓库根目录 `.mcp.json`，找到 `driver-ai-agent-development-lifecycle.headers.Authorization`，仅将 `REPLACE_WITH_YOUR_MANAGEMENT_TOKEN` 替换为平台的账号管理 Token，保留前面的 `Bearer `。Token 从平台“接口文档 → 使用二开能力包”获取，不发到聊天中。该本地文件已加入 `.gitignore`，优先于 `.github/mcp.json`，包含两个 MCP 的完整配置；不要强制提交或分享它。共享配置仍只引用环境变量 `${DRIVER_AI_MANAGEMENT_TOKEN}`，不保存凭证。

填写后，在 Copilot 应用的项目设置中审阅并启用仓库 MCP 配置，在 Customize / Installed 中核对连接；若当前会话未更新，新开本项目会话。资料端无需 Token。新增配置是否已加载，以应用实际显示和工具发现为准。

当前地址 `http://192.168.0.150:8080` 已完成资料端初始化及六项只读工具发现；管理端无凭证返回 HTTP 401。用户明确选择继续按当前内网 HTTP 配置，认证头将通过明文 HTTP 传输；本机 Token 也以明文保存在已忽略的本地配置中，文件权限应限制为当前用户。原包声明协议 `2026-07-28`，资料端实际协商 `2025-11-25`；管理端协议及宿主原生 Elicitation 尚待核验，不能以聊天确认替代敏感写操作审批。

原始 CLI 要求 Python 3.11+，且上传仅接受 HTTPS 或 localhost；本机默认 Python 3.9.6 不满足要求。MCP 连接不依赖这一本地 CLI；当前根目录打包命令也不因此改变。CLI 上传另需配置其环境变量，不能从本地 MCP 配置读取 Token，不将 MCP 配置落盘称为上传或部署已完成。

## 生成上传压缩包

在仓库根目录执行（需要 Python 3）：

```sh
./package_agent.sh
```

如果 `package_agent.sh` 是单独下载的附件，先在终端进入仓库根目录，再用 `sh "/附件目录/package_agent.sh"` 运行。脚本会从仓库根目录找到 Python 入口和插件源码。

脚本只读取 `specialized-agent-package/manifest.yaml` 的 `version`，使用 Python 标准库普通 DEFLATE 压缩，在仓库根目录生成 `specialized-agent-package-<版本>.zip`；例如 `version: "1.3.33"` 对应 `specialized-agent-package-1.3.33.zip`。沿用插件上传目录结构：入口文件直接位于 ZIP 根目录，包含运行源码与规范，不包含测试、缓存或隐藏文件。

文件先以 UTF-8 原文读入内存，再写入无密码 ZIP，并回读确认包内内容一致、没有 ZIP 加密标记或已知加密头／二进制源码；不会修改源文件。压缩或原文核对失败时保留旧 ZIP。除此之外不运行测试、不检查测试缓存、不做 Python 语法／导入校验或全仓库指纹扫描，也不限制 ZIP 大小、不调用 7-Zip 强压缩。测试及上传验收由用户手动完成，打包成功不代表测试通过或平台一定接受该体积。也可直接运行 `python3 -B package_agent.py`。

指定输出文件：

```sh
./package_agent.sh --output /tmp/form-agent.zip
```

脚本支持从其他工作目录通过完整路径调用，默认产物始终写入仓库根目录；`--output` 的相对路径按调用时工作目录解析。

## 核心测试

测试及 fixture 统一放在仓库根目录 `tests/`，与上传源码目录 `specialized-agent-package/` 分离，避免手动压缩插件目录时带入测试。现有打包脚本原本就排除测试，迁移不额外减少脚本生成 ZIP 的体积，也不改变打包时不运行测试的约定。

日常只运行与改动相关的现有测试，例如从仓库根目录执行：

```sh
PYTHONPATH=tests python3 -B -m unittest test_change_contract test_capability_refusal -q
```

测试准入和规模控制见 [AGENTS.md](./AGENTS.md#51-测试代码准入与规模控制)；完整核心回归命令见[包说明](./specialized-agent-package/README.md#校验)，不作为每次开发或打包的默认步骤。

## 逐组件生成流程

当前实现（1.4.0）使用四个固定Pipeline阶段：规划骨架、按真实需求逐项处理、整批校验、唯一最终交付。处理阶段仍是静态串行，不动态注册步骤；它在一个 handler 内按冻结顺序逐个完成真实组件和属性依赖组，不生成预留空槽，也不因组件数量固定上限截断需求。每个真实工作单元完成后保存内部检查点，只有真实业务缺口才等待；恢复复用已完成片段，不重跑已完成模型。组件越多只意味着实际工作更多，不会因为195个槽位不存在而报错。最终 actions、宿主复验、原子应用及独立保存保持原约定；支持范围与验收边界见[包说明](./specialized-agent-package/README.md#140-静态按需串行工作队列当前实现)。1.3.x 的1124／195槽位说明仅保留作历史记录。

## 项目资料

AI 协作请先阅读 [AGENTS.md](./AGENTS.md)，其中说明根目录文件用途、文档权威范围、只读第三方资料及当前已确认的设计约束。

组件转换按[转换规范](./component-conversion.md)执行；暂不能通过 Agent 配置的组件属性、依赖接口而暂缓的配置及后续补齐进展统一记录在[组件属性待办](./component-property-backlog.md)。该清单从已知缺口持续补充，不是全部设计器属性或运行时能力白名单。

表单设计专属 Agent 的能力、宿主输入和单一动作输出契约见[包说明](./specialized-agent-package/README.md)，动作、公共属性和组件族规则见[包内业务规范](./specialized-agent-package/specs/README.md)。进入设计器即已有表单，画布为空也可以直接新增字段。“新建学生表”表示推荐一组学生字段，使用 `shared.form-create-confirm`；局部增删改使用 `shared.form-change-confirm`。两种需求新增同名字段时先询问处理方式。只有空表整表纯新增可用 `replace_empty_form`，其余增量使用 `append`，不覆盖已有画布。

最终 output 为 `{form_proposal: proposal}`；修改提案使用顶层 `mode/actionVersion/actions`，确认展示仅保留注册组件 `kind/title`。ai-chat 编辑并选择同一份 actions 草稿，提交 `{proposal: 最终提案}`，宿主复验后原子应用，保存另行处理。必需能力缺失明确拒绝，不回退旧卡片或版本。查询和撤销保留专用展示语义；属性规则/联动暂无新协议，明确拒绝。

宿主输入使用 `form_context.v2`：一个 `profileRef` 引用包内真实设计器四模式静态能力，不再逐轮传组件／属性操作／处理器及协议目录；可附仅收窄的动态 restrictions。每轮必须携 `snapshotScope=full` 和完整最新画布（含未保存修改）、节点策略及 revision，不以历史会话替代。Agent先分析需求，再按范围读取本地规则，独立完整快照编译。执行定义和能力profile从真实设计器稳定导出，通过 `python3 -B sync_component_contracts.py <导出JSON>` 校验、同步，`--check` 可验证重放一致；完整合同和两个导出命令见[包说明](./specialized-agent-package/README.md#静态能力本地化与按需规则2026-12-04)。

**Agent 实现、指定本地宿主接入与线上部署分别验收。** 各次本地接入及其实际验证范围见[三端协议说明](./doc/ai-chat-property-edit-integration.md)，不能用旧“宿主未修改”或本地测试fixture推断当前目录，也不能把源码接入当作已部署。不提供旧格式兼容、双格式解析或迁移。
