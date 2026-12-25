# apps/backend

FastAPI 商城后端，提供认证、授权、审计、运行基础设施和按阶段建设的电商领域。

## 技术栈

- FastAPI + SQLAlchemy 2.0 async + Alembic
- PostgreSQL + Redis
- Pydantic v2 + Loguru
- uv 包管理

## 本地启动

```powershell
uv python install 3.14
uv python pin 3.14
uv sync --locked
uv run python -c "import sys; assert sys.version_info[:2] == (3, 14); print(sys.version)"
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 18168
```

本项目使用 uv 管理 Python 版本、项目 `.venv`、依赖和命令运行，不要求激活 Conda 环境。环境变量职责、VS Code 工作区和后端启动顺序见[环境变量分层与 Backend 本地运行手册](../../docs/operations/environment-variables-and-backend-local-run.md)，完整的 Windows 环境、PostgreSQL 和 Docker Desktop Redis 初始化见[本地开发环境手册](../../docs/operations/local-dev-environment.md)。

## 环境变量

复制 `apps/backend/.env.example` 为 `apps/backend/.env` 并填入本地配置。真实 `.env` 不得提交到仓库。

## 当前范围

当前已实现配置、请求上下文、统一错误响应、数据库会话与事务、Redis 生命周期、Alembic、健康探针和 `system` 状态接口，以及小程序微信 Bearer、消费者 Web 短信 Cookie、Admin Cookie 三套独立 Profile、用户、管理员、RBAC、Session/Refresh、CSRF、限流、安全事件、审计和可选请求元数据管道。

商城 M1 至 M4 与 Admin 运营接口已有商品、稳定 SKU、库存、会员价格与平台统一运费、地址、购物车、幂等下单、库存占用释放、履约售后、分佣、双钱包和提现审核源码。旧运费模板可独立维护和试算，不参与订单结算。自动确认收货使用 `uv run python -m scripts.auto_confirm_fulfillments --confirm-database <数据库名>` 预览，显式追加 `--apply` 才会写入。

微信支付适配器已有小程序支付、Native/H5、通知验签、查关单、退款及恢复源码，未启用渠道明确不可用；真实收退款、提现渠道、常驻任务及生产尚未验收。消费者业务共用领域接口，按小程序 Bearer 或 Web Cookie 校验身份和本人资源。旧密码认证保持退役，短信登录默认关闭。

源码迁移头为 `20261208_01`（覆盖 73 张业务表与 109 项权限目录）；`ckcoral` 独立开发库、测试库与生产库须按对应专项计划初始化、迁移并核验。领域设计见[商城后端设计](../../docs/architecture/commerce-backend.md)，渠道配置见[消费者 Web 手册](../../docs/operations/consumer-web.md)和[微信支付手册](../../docs/operations/wechat-pay.md)。

## 质量检查

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run lint-imports
uv run python -m compileall -q app alembic scripts
uv run python -c "from app.main import app; app.openapi()"
uv run python -m scripts.verify_target_model
```

公开接口变化后运行 `uv run python -m scripts.export_openapi`，再在仓库根运行 `pnpm generate-api`。待付款超时处理使用 `uv run python -m scripts.expire_pending_orders --confirm-database <数据库名>` 预览，只有显式追加 `--apply` 才修改订单与库存。持久任务执行器使用 `uv run python -m scripts.run_durable_tasks --confirm-database <数据库名>` 预览，显式追加 `--apply` 才领取并执行一轮有界任务；它不替代常驻调度、告警或渠道适配器。任何 pytest 与真实数据库迁移仅在当前任务明确点名授权后执行；数据库集成测试必须显式配置独立的 `TEST_DATABASE_URL` 和 `TEST_REDIS_URL`，数据库名以 `_test` 结尾。
