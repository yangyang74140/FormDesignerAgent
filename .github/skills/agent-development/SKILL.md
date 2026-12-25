---
name: agent-development
description: 使用 Driver AI 平台开发和管理二开 Agent。涉及平台能力发现、Builder SDK、官方开发资料、Agent 包上传、员工代码 revision、ClientApp、服务发布、下架或回滚时使用；通过本项目资料与生命周期 MCP 工作，写操作必须等待宿主原生 Elicitation 审批。
---

# 二开 Agent 开发与发布

先读取 [原始工具包 Skill](resources/SKILL.md)，按需读取 [原始安装说明](resources/README.md)。`resources/` 内四个文件为用户提供的 1.0.0 原包，保持原文及摘要一致；不要给原文件补元数据、单独复制 CLI 后丢失配套文件，或修改摘要来绕过校验。

## 项目连接

共享 MCP 配置位于仓库根目录 `.github/mcp.json`；本机完整覆盖配置 `.mcp.json` 已加入 `.gitignore`，优先于共享配置，不得提交或分享。

- `driver-ai-agent-development-docs`：公开资料，只读，不传管理 Token。
- `driver-ai-agent-development-lifecycle`：生命周期管理。用户在本机 `.mcp.json` 的 `headers.Authorization` 中将 `REPLACE_WITH_YOUR_MANAGEMENT_TOKEN` 替换为账号管理 Token，保留 `Bearer ` 前缀；由宿主读取，不要读取、回显或把该文件用于日志和附件。共享配置仅引用宿主环境变量 `DRIVER_AI_MANAGEMENT_TOKEN`。

当前平台根地址为 `http://192.168.0.150:8080`。用户明确要求按当前内网 HTTP 配好，已说明 HTTP 认证头及本地配置均为明文；不再把 HTTPS 设置为 MCP 配置前提，也不把 CLI 的 HTTPS 校验套用于 MCP。不要主动提取 Token 或用通用 HTTP 请求代替宿主管理工具。占位符不代表已配置认证，以宿主实际连接、工具发现及 operation 查询结果为准；宿主未加载 MCP 时如实说明缺口。

## 资料和审批边界

业务开发先通过资料 MCP 的 `discover_by_need` 查找依据，再按需读取详情、SDK 和文档章节；分页保留真实 publication ID 与 cursor。平台资料不扩大本仓库已有动作契约、宿主授权或组件支持范围。

每次创建、更新、绑定、建 Key、切换 revision、上传审批、发布、下架或回滚，都必须使用生命周期 MCP 对应工具并完成该次宿主原生 Elicitation。聊天中的“同意”、工具参数里的确认字段、环境变量或普通问答不能替代。未核验宿主支持、用户取消或结果未知时，不执行或重试写操作，只查询原 operation。

包声明的 MCP 协议版本为 `2026-07-28`；初次资料端探测实际协商为 `2025-11-25`，管理端无凭证返回 HTTP 401。不能据此声称管理端版本及原生审批已通过；不宣称已安装配置等于当前会话工具已加载。

## 本地包与上传

原始 CLI 位于 `resources/agent_development_package_cli.py`，配套 `README.md`、`SKILL.md` 和 `package_manifest.json` 必须保留在其同目录。CLI 按当前工作目录识别 Agent 包，不接受包路径参数；在用户指定的包根目录以 CLI 文件路径调用，不向上传源码目录复制工具文件。

运行前确认 Python 3.11+。本项目的包根为 `specialized-agent-package/`，以下命令从仓库根目录使用；若解释器名不同，用已核验的 3.11+ 解释器路径替换：

```sh
(cd specialized-agent-package && python3.11 -B ../.github/skills/agent-development/resources/agent_development_package_cli.py package-summary)
```

摘要仅用于用户要求的生命周期上传，不替代或修改根目录 `package_agent.py` / `package_agent.sh` 的既有普通 ZIP 流程，也不自动运行测试。摘要交给 `prepare_package_upload` 并通过原生审批后，按原包要求由用户在同一包根目录运行 `package-upload --operation-id <id>`。仅当 operation 成功且返回 revision ID 才继续后续管理。

CLI 上传另需由用户在本机配置 `DRIVER_AI_PLATFORM_BASE_URL` 和 `DRIVER_AI_MANAGEMENT_TOKEN`；当前原始 CLI 不接受上述内网 HTTP 根地址，不修改或绕过其 HTTPS / localhost 校验。MCP 与 CLI 的连接限制分开判断。
