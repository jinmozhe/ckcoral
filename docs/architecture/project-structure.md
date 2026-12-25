# 仓库文件结构说明

> 文档归属：`docs/architecture/project-structure.md`
> 适用仓库：`ckcoral`
> 最后更新：2026-12-07

## 1. 当前结构

ckcoral 是独立维护的自营电商 pnpm Monorepo。消费者使用 Web 与微信小程序，Backend 与 Admin 提供统一业务和运营能力，不包含商家及物业。详细交付与验证范围以源码、计划和项目索引为准。

```text
.
├── apps/
│   ├── backend/       FastAPI 模块化单体、Alembic、uv.lock
│   ├── admin/         Umi Max 与 Ant Design Pro 管理后台
│   ├── miniapp/       Taro React 微信工程、公开商品浏览与详情分包
│   └── web/           Next.js 消费者商城、同源 BFF 与短信登录
├── packages/
│   ├── api-client/    由根 openapi.json 自动生成的客户端
│   ├── eslint-config/ 共享 ESLint 配置
│   └── typescript-config/ 共享 TypeScript 配置
├── docs/
│   ├── adr/           架构决策
│   ├── architecture/  当前架构机制
│   ├── blueprints/    后续商城业务蓝图
│   ├── design/        页面设计图与后续离线原型；小程序资产集中于 miniapp/
│   └── operations/    本地开发、发布和恢复步骤
├── plans/             永久保留的实施计划及索引
├── scripts/
│   ├── ci/            本地与 CI 治理门禁
│   └── e2e/           Admin 验证启动器
├── compose.prod.yml   Backend、可选日志消费者和 Admin 的生产编排
├── openapi.json       Backend 导出的唯一 OpenAPI 契约
├── PROJECT_INDEX.md   项目身份、阶段和活动计划导航
└── AGENTS.md          全仓库长期规则
```

`.git`、`.venv`、`node_modules`、缓存、构建产物、真实 `.env`、日志、上传和运行数据不属于版本化项目结构。

## 2. 应用边界

| 范围 | 职责 | 当前状态 |
| --- | --- | --- |
| `apps/backend` | FastAPI API、领域模型、认证授权、数据访问、迁移和 OpenAPI 导出 | 当前开发重点 |
| `apps/admin` | 运营管理、权限、系统设置与安全审计 | 当前开发重点 |
| `apps/web` | Next.js 消费者网站及同源 BFF | 公开浏览、短信身份和本人交易已有源码，渠道与生产验收未执行 |
| `apps/miniapp` | 面向消费者的微信商城交互 | 浏览、微信身份、本人交易与运营内容已有源码，真实渠道验收未执行 |

Backend 与 Admin 不得相互直接引用。跨应用共享只能经由 `packages/` 中的公共包，详细依赖规则以[模块边界](module-boundaries.md)为准。

小程序的已实现目录与后续目标链路见[小程序目录与应用架构](miniapp-architecture.md)，版本与执行要求见[工程标准](miniapp-engineering-standard.md)，视觉见[UI 规范](miniapp-ui-standard.md)，产品范围见[微信小程序 PRD](../MINIAPP_PRD.md)。按实际功能创建文件，不为目录示例增加空占位工程。

消费者 Web 的规则由根 [AGENTS.md](../../AGENTS.md)、`apps/web/AGENTS.md` 与 [ADR 0021](../adr/0021-自营商城多客户端与网页渠道决策.md)定义：

- `apps/web` 消费同一 OpenAPI 与生成客户端，BFF 只转发精确白名单和本端 Cookie。
- typecheck、lint 和 `check:web-profile` 纳入默认轻量检查；测试、构建和动态验收仍需专项授权。
- 现有 `compose.prod.yml` 和生产容器编排仅包含 Backend/Admin，Web 生产发布链尚未接入。
- 旧冻结脚本不再是当前门禁，历史决策和计划保留追溯。

## 3. 配置分层

| 层级 | 文件位置 | 职责 |
| --- | --- | --- |
| 部署层 | 根 `.env.example` | `BACKEND_IMAGE`、`ADMIN_IMAGE` 的完整 `@sha256:` 镜像 digest 引用 |
| 后端层 | `apps/backend/.env.example` | 数据库、Redis、运行环境、微信小程序与 Admin Origin、认证密钥 |
| Admin 层 | `apps/admin/.env.example` | 可选 API 地址，默认经同域 `/api/v1` 代理 |
| Web 层 | `apps/web/.env.example` | Backend 内网地址、公开 Origin、资源来源和可信代理开关 |

真实 `.env`、密钥、密码和生产数据不进入版本控制。生产 Compose 只读取根镜像变量和 `apps/backend/.env` 中的运行配置，具体步骤见[环境变量分层与 Backend 本地运行手册](../operations/environment-variables-and-backend-local-run.md)。

## 4. 契约与共享包

```text
apps/backend 源码
        ↓
scripts/export_openapi.py
        ↓
根 openapi.json（禁止手工修改）
        ↓
pnpm generate-api
        ↓
packages/api-client/src/（禁止手工修改）
        ↓
apps/admin、apps/web 与 apps/miniapp 消费者
```

公开 API 变更必须按“后端实现、导出 OpenAPI、生成客户端、适配消费者”的顺序完成。生成链路及边界门禁禁止维护另一份 DTO 或手工客户端副本。

## 5. 文档与计划

| 文件或目录 | 权威职责 |
| --- | --- |
| `PROJECT_INDEX.md` | 项目身份、阶段、活动计划和权威入口 |
| `docs/PROJECT_REQUIREMENTS.md` | 商城目标用户、能力、非目标和验收边界 |
| `docs/adr/` | 长期架构决策 |
| `docs/architecture/` | 当前架构机制和边界 |
| `docs/operations/` | 开发、发布、部署、恢复步骤 |
| `plans/README.md` | 计划创建、状态和保护规则 |
| `plans/INDEX.md` | 全部计划的永久登记 |
| `CHANGELOG.md` | 已交付变化 |

计划按完整业务能力或工程目标组织，不按应用建立互不关联的计划目录。计划文件和登记都是商城项目资产，AI 不得删除、移动、重命名或替换。

## 6. 运行与交付

本地开发使用 `uv` 管理 Backend Python 依赖，使用根 `pnpm-lock.yaml` 管理 Admin、Web、Miniapp 及公共包 Node 依赖。生产容器默认只交付 Backend 与 Admin 两张不可变镜像，并须使用 `ckcoral` 专属镜像命名空间与独立凭据。

这些本地模板不证明远端仓库、命名空间、Secret 或部署环境已经创建。实际发布与部署必须按[GitHub Actions 工作流说明](../operations/github-actions-workflows.md)和[发布与回滚手册](../operations/release-and-rollback.md)获取独立授权并完成远端核验。
