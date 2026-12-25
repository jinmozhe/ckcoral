# GitHub Actions 工作流说明

## 1. 适用范围

本文说明 `ckcoral` 当前 GitHub Actions 配置。执行事实以 `.github/workflows/` 中的 YAML 为准。Backend 与 Admin 提供业务基础，Web 与小程序消费同一业务契约。

镜像发布和生产部署流水线已按独立初始化边界清理，待后续为 `ckcoral` 单独规划与授权接入。日常 Push、Pull Request 与本地交付不包含任何发布或部署操作。

## 2. 工作流

| 工作流 | 配置文件 | 触发方式 | 当前职责 |
| --- | --- | --- | --- |
| CI - Governance | [ci-governance.yml](../../.github/workflows/ci-governance.yml) | `main` Push、目标为 `main` 的 Pull Request | 文档、工作区、依赖与治理门禁 |
| CI - Backend | [ci-backend.yml](../../.github/workflows/ci-backend.yml) | `main` Push、目标为 `main` 的 Pull Request | Backend 静态、导入边界、应用导入与 OpenAPI 契约检查 |
| CI - Frontend | [ci-frontend.yml](../../.github/workflows/ci-frontend.yml) | `main` Push、目标为 `main` 的 Pull Request | Admin、Miniapp、Web lint/typecheck 与 Web 契约检查 |
| CI - Full Validation | [ci-e2e.yml](../../.github/workflows/ci-e2e.yml) | 人工触发 | Backend pytest、Admin Vitest 和 production build、Admin 浏览器验证 |
| Security | [security.yml](../../.github/workflows/security.yml) | `main` Push、目标为 `main` 的 Pull Request、定时 | 密钥、依赖和静态安全检查 |

## 3. 日常门禁

目标为 `main` 的 Pull Request 和 `main` Push 会独立运行 Governance、Backend、Frontend 和 Security。它们只运行轻量检查，不运行 pytest、Vitest、production build、Playwright、数据库迁移或镜像发布。

Frontend 工作流读取工作区状态。Admin、Miniapp 与 Web 为 `ready` 时运行各自 lint 与 typecheck，不自动编译微信产物、生产构建或运行应用测试。`check:web-profile` 校验 Web 命令、短信登录及商城公开契约并拒绝退役密码接口；Governance CI 同步执行该检查。

Backend 工作流根据工作区状态运行 Ruff、格式、Mypy、导入边界、编译、应用导入及 OpenAPI 契约检查。公开 API 变化还会导出 `openapi.json`、生成 `packages/api-client/src/` 并检查漂移。

## 4. 人工完整验证

`CI - Full Validation` 只能从默认分支人工触发，并要求属于默认分支历史的完整 40 位 Commit SHA。

| 模式 | Backend | Admin | 浏览器 |
| --- | --- | --- | --- |
| `full` | pytest 与隔离 PostgreSQL、Redis | Vitest、production build、Nginx dist | Chromium Playwright，Admin 桌面和移动入口 |
| `smoke` | pytest 与隔离 PostgreSQL、Redis | production build、Nginx dist，Vitest 记录为未执行 | Chromium Playwright，质量页与桌面 Stage C |

两种模式均只启动 Backend 和 Admin。测试环境中的 `WEB_ORIGINS` 使用 `https://miniapp.invalid` 占位，不会启动或暴露 3000 端口。成功后分别生成 `ckcoral-full-validation-v1` 或 `ckcoral-smoke-validation-v1` 证据；smoke 不能代替完整验证证据。

两种模式的 Backend 监听、健康探测与 `E2E_BACKEND_URL` 统一使用 `127.0.0.1:18168`，与 Admin 生产预览及 Nginx 的 `backend:18168` 上游保持一致。`pnpm check:validation-mode` 只检查配置与模式夹具，不启动服务或执行真实 E2E。

## 5. 故障定位

- Governance 失败：根据具体脚本输出处理文档、工作区、依赖或 Compose 配置漂移。
- Backend 失败：处理静态、导入、应用导入或契约问题；不要用跳过检查或手工修改 `openapi.json` 绕过。
- Frontend 失败：区分三个应用的 lint/typecheck 与 Web 契约检查。契约失败时按后端导出、生成客户端、页面适配的顺序修复，禁止恢复旧密码认证或忽略错误。

## 6. 受控 OpenAPI 例外

公开契约的破坏性变化必须先完成关联计划的消费者评估和迁移。确需精确例外时，在 `.oasdiff-exceptions.json` 按脚本要求登记负责人、批准日期、到期日、原因、迁移、上线、回滚与清理边界；计划中保留唯一 `oasdiff-exception` 标记及授权与迁移证据。

每条例外只允许匹配一个 HTTP 方法、完整路径和 oasdiff 原始诊断消息。日期按 UTC 校验，窗口最长三十天，截止日期当天即失效。通过 `pnpm check:openapi-exceptions` 校验后，CI 生成原生忽略文件并继续以 `fail-on: ERR` 拒绝所有未登记破坏性变化。禁止扩大忽略范围或修改门禁等级。

比较基线包含变更后立即清理对应登记，保留原计划；到期不得静默延期。该机制只豁免准确的静态诊断，不授权发布部署，也不替代消费者验证或数据库迁移。
