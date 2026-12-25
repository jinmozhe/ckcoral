# ckcoral

> 标准电商与多级分销全栈商城平台 | FastAPI + Ant Design Pro + pnpm + Turborepo

`ckcoral` 是独立维护、独立发布的标准自营商城，不包含商家及物业。微信小程序与消费者 Web 共用 Backend 商城业务，Admin 提供自营运营管理；当前阶段、边界与权威入口见[项目索引](PROJECT_INDEX.md)。

## 当前边界

- `apps/web` 是消费者商城，使用腾讯云短信登录和微信 Native/H5 支付，与小程序共享业务；项目没有商家及物业。
- 本地 Backend 使用 18168、Admin 使用 3001、消费者 Web 使用 3000。消费者 Web 配置与渠道边界见[消费者 Web 手册](docs/operations/consumer-web.md)；源码接入不等于渠道已开通或已部署。
- Backend 具备认证、用户、管理员、RBAC、文件资产、系统设置、审计、健康检查、商品、库存、购物车、订单、支付售后和会员分销源码与 OpenAPI 契约；独立数据库初始化、应用动态测试、真实渠道与生产发布链需按专项计划推进。
- Admin 在基础管理能力之上包含商品中心、订单履约、退款审核、支付对账、会员推荐、佣金、钱包与提现查询审核。
- 小程序包含公开浏览、微信身份、手机号绑定、本人交易及支付、履约售后、资料权益和运营内容源码；默认登录与支付渠道关闭，需配置 `ckcoral` 独立 AppID 后开展真机与平台验收。产品范围见 [小程序 PRD](docs/MINIAPP_PRD.md)，本地启动见[开发手册](docs/operations/local-dev-environment.md)。

## 技术栈

- **Backend**：FastAPI、SQLAlchemy 2 async、PostgreSQL、Redis、Alembic、uv
- **Admin**：Ant Design Pro v6、Umi Max、React、TypeScript、ProComponents、TanStack Query
- **小程序**：Taro React、NutUI React-Taro、TanStack Query、TypeScript 与 Sass；版本与工程标准见[工程标准](docs/architecture/miniapp-engineering-standard.md)
- **消费者 Web**：Next.js App Router、React、TanStack Query、同源 BFF、现有样式 tokens 与 lucide-react
- **共享包**：OpenAPI 生成的 TypeScript API Client（`@ckcoral/api-client`）、ESLint 配置（`@ckcoral/eslint-config`）、TypeScript 配置（`@ckcoral/typescript-config`）

## 项目结构

```text
apps/
  backend/              FastAPI 后端
  admin/                Ant Design Pro 管理后台
  miniapp/              微信小程序商城与本人交易服务
  web/                  Next.js 消费者商城与同源 BFF

packages/
  api-client/           自动生成的 TypeScript SDK
  eslint-config/        共享 ESLint 配置
  typescript-config/    共享 TypeScript 配置

docs/                   项目文档
plans/                  全栈实施计划及永久登记
```

## 开发入口

先阅读 [项目索引](PROJECT_INDEX.md) 确认当前阶段和活动计划。环境搭建及 Backend 启动见[本地开发环境手册](docs/operations/local-dev-environment.md)，环境变量分层见[环境变量与 Backend 本地运行手册](docs/operations/environment-variables-and-backend-local-run.md)。

- 根 `pnpm dev` 仅启动 Admin。
- 各应用遵守其目录中的 `AGENTS.md`。
- 公开 API 变化依次执行 Backend 实现、导出 `openapi.json`、运行 `pnpm generate-api`、适配 Admin、小程序和 Web 消费者。
- 小程序使用 `pnpm --filter @ckcoral/miniapp dev:weapp`，产物由微信开发者工具加载；Web 使用 `pnpm --filter @ckcoral/web dev`。沿用根 pnpm workspace 和唯一锁文件。
- 新增跨端能力需创建一份全栈计划，并登记到 [plans/INDEX.md](plans/INDEX.md)。

## 项目资料

- [产品需求基线](docs/PROJECT_REQUIREMENTS.md)：目标、范围、验收边界
- [微信小程序 PRD](docs/MINIAPP_PRD.md)：小程序用户流程、需求编号、交付分组和验收条件
- [小程序架构文档](docs/architecture/miniapp-architecture.md)：目标目录、Feature 分层、请求链路和状态归属
- [小程序工程标准](docs/architecture/miniapp-engineering-standard.md)：已定版技术基线、初始化配置、内容与验证要求
- [小程序 UI 规范](docs/architecture/miniapp-ui-standard.md)：设计 tokens、组件、页面布局与交互状态
- [文档索引](docs/README.md)：架构、运维、ADR 与业务设计入口
- [计划规范](plans/README.md)：计划创建、更新与保护规则
- [变更记录](CHANGELOG.md)：已交付能力与治理变化

## 工程原则

- Backend、Admin、Miniapp、Web 和共享包只能通过明确公开入口协作。
- 失败必须明确传播，禁止假成功、弱默认值和静默降级。
- 根 `openapi.json` 是唯一机器契约，`packages/api-client/src/` 只能由生成链更新。
- 生产发布与部署流水线待按 `ckcoral` 独立环境另行专项接入，并坚持固定镜像 digest 与授权分离原则。
