# 环境变量与 Backend 本地运行手册

## 1. 适用范围

本文适用于 `ckcoral` 的 Backend 与 Admin；消费者 Web 的独立配置和渠道步骤见[消费者 Web 手册](consumer-web.md)。本地 Web 使用 3000，Admin 使用 3001，Backend 使用 18168。

## 2. 配置分层

| 层级 | 模板 | 真实文件 | 使用者 | 职责 |
| --- | --- | --- | --- | --- |
| 部署层 | 根 `.env.example` | 根 `.env` | `compose.prod.yml` | 选择 Backend、Admin 的不可变镜像 |
| Backend | `apps/backend/.env.example` | `apps/backend/.env` | FastAPI 与运维脚本 | 数据库、Redis、认证、安全和文件存储 |
| Admin | `apps/admin/.env.example` | `apps/admin/.env.local` | Umi Max | 本地代理配置 |

真实 `.env`、`.env.local`、Token、密码、证书、生产域名和镜像 digest 不得提交。根 `.env` 只包含 `BACKEND_IMAGE` 与 `ADMIN_IMAGE`，不会自动进入 Backend 容器。

## 3. Backend 本地配置

从模板创建 `apps/backend/.env` 后，至少设置本机 PostgreSQL、Redis 和四个相互不同的浏览器认证密钥。`WEB_ORIGINS` 为消费者网站的显式来源白名单，与 Admin 来源隔离；微信 Bearer 使用另外的独立密钥。

```dotenv
PROJECT_NAME="ckcoral Backend"
ENVIRONMENT=local
DATABASE_URL=postgresql+asyncpg://ckcoral:your_password@localhost:5432/ckcoral_dev
TEST_DATABASE_URL=postgresql+asyncpg://ckcoral_test:your_password@localhost:5432/ckcoral_test
REDIS_MODE=required
REDIS_URL=redis://localhost:6379/0
WEB_ORIGINS=["http://localhost:3000"]
ADMIN_ORIGINS=["http://localhost:3001"]
WEB_JWT_SECRET=<至少32字节且独立的密钥>
ADMIN_JWT_SECRET=<至少32字节且独立的密钥>
WEB_TOKEN_HMAC_KEY=<至少32字节且独立的密钥>
ADMIN_TOKEN_HMAC_KEY=<至少32字节且独立的密钥>
```

`WEB_*` 认证变量用于消费者网站 Cookie 会话，短信登录默认关闭。小程序使用独立 `MINIAPP_*` 认证配置，不与浏览器凭据混用。

## 4. 启动顺序

在仓库根目录启动 Redis：

```powershell
docker compose -f compose.yml up -d redis
```

在 `apps/backend` 执行：

```powershell
uv sync --locked
uv run alembic upgrade head
uv run python -m scripts.sync_permissions --check
uv run uvicorn app.main:app --host 127.0.0.1 --port 18168
```

在仓库根目录启动 Admin：

```powershell
pnpm --filter @ckcoral/admin dev
```

Admin 默认使用 3001。启动后检查 `http://127.0.0.1:18168/health/live` 与 `http://127.0.0.1:18168/health/ready`。实际数据库升级和权限写入会改变本地数据库，只在确认目标环境后执行。

### 4.1 一键启动本地 Backend

仓库根目录提供 `scripts/start-local.ps1`，会启动或等待 Docker Desktop，启动并验证 Redis，执行数据库迁移和权限目录检查，然后启动 Backend：

```powershell
pnpm dev:backend
```

权限目录需要写入本地开发库时，显式追加 `-ApplyPermissions`：

```powershell
pnpm dev:backend -- -ApplyPermissions
```

脚本以前台方式运行 Uvicorn，使用 `Ctrl+C` 停止 Backend；Redis 容器继续由 Docker Desktop 管理。

## 5. 生产配置

生产根 `.env` 仅保存已批准的完整 `@sha256:` 镜像 digest 引用（实际镜像仓库地址按 `ckcoral` 独立发布配置替换）：

```dotenv
BACKEND_IMAGE=ghcr.io/jinmozhe/ckcoral-backend@sha256:<64位十六进制摘要>
ADMIN_IMAGE=ghcr.io/jinmozhe/ckcoral-admin@sha256:<64位十六进制摘要>
```

`apps/backend/.env` 保存生产数据库、Redis、可信主机、Admin 来源和密钥。生产 Compose 通过 `env_file` 注入 Backend 配置，并固定 `LOG_FILE_ENABLED=false`。数据库和 Redis 由 1Panel 的共享基础设施提供，不在项目 Compose 中声明。
