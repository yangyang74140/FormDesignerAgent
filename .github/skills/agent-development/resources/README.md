# 二开 Agent 通用能力包

## 安装前配置

将平台根地址配置为 `DRIVER_AI_PLATFORM_BASE_URL`，例如 `https://platform.example.com`。在平台“接口文档 → 使用二开能力包”中创建并复制账号管理 Token，再由目标宿主自行配置为 `DRIVER_AI_MANAGEMENT_TOKEN`。能力包不保存、读取或代管 Token。

安装包内的 `SKILL.md`，并将 `agent_development_package_cli.py` 放在用户自己的二开 Agent 包工作区中。CLI 仅处理当前工作目录，不接受路径参数。

## Codex

将 `SKILL.md` 安装到 Codex 支持的 Skill 目录，并将两个 MCP 地址分别配置为：

- 资料 MCP：`{DRIVER_AI_PLATFORM_BASE_URL}/mcp/v1/agent-development/docs/`
- 生命周期 MCP：`{DRIVER_AI_PLATFORM_BASE_URL}/mcp/v1/agent-development/lifecycle/`

生命周期 MCP 使用 Bearer 认证，Token 从宿主安全配置读取。启用 Elicitation 交互；缺少 Elicitation 时不得执行敏感写操作。

## ZCode 与 DSH

在宿主的 MCP 设置中按其 Streamable HTTP 配置格式新增以上两个地址。资料 MCP 不配置 Token；生命周期 MCP 配置 `Authorization: Bearer ${DRIVER_AI_MANAGEMENT_TOKEN}`。将 `SKILL.md` 作为该宿主可发现的 Skill 安装。宿主若不支持 MCP 2026-07-28 或 Elicitation，只能使用只读资料工具。

## CLI

在二开包根目录运行：

```bash
python3 agent_development_package_cli.py package-summary
```

由支持 Elicitation 的宿主调用生命周期 MCP 的 `prepare_package_upload`，用户审批后取得 operation ID，再在同一目录运行：

```bash
python3 agent_development_package_cli.py package-upload --operation-id <operation-id>
```

CLI 只显示摘要、大小、operation ID 和状态，不输出 Token、上传票据、源码或本地绝对路径。上传成功只登记候选 revision，不会自动创建员工、更新员工或发布。

## 版本与发布

`update_agent_package` 更新指定员工的代码包，`switch_agent_package_revision` 切换该员工正在使用的代码 revision；两者都不改写对外 Release。发布、下架和 Release 回滚使用独立工具，并分别要求本次 Elicitation 批准。`bind_agent_service` 每次提交一个已发布 `service_id`，按 ClientApp 当前更新时间做 CAS，并替换该 ClientApp 的 service scope。
