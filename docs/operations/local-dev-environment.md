# Windows 本地开发环境手册

> 文档归属：`docs/operations/local-dev-environment.md`
> 适用仓库：`ckcoral`
> 架构决策：[ADR 0003：本地开发环境架构决策](../adr/0003-本地开发环境架构决策.md)
> 延伸阅读：[uv 使用指南](uv使用指南.md)；[pnpm 使用指南](pnpm使用指南.md)

根与 Backend、Admin `.env` 的职责和 Backend 的标准启动顺序见[环境变量分层与 Backend 本地运行手册](environment-variables-and-backend-local-run.md)。

## 一、最终方案

本地开发采用“本机应用进程 + 本机 PostgreSQL + Docker Desktop Redis”：

```text
Windows 本机
├── Backend：uv + 标准 CPython 3.14 + 项目 .venv，端口 18168
├── Admin：pnpm + Umi Max，端口 3001
├── 小程序端：Taro React watch + 微信开发者工具（工程及公开浏览已实现）
└── PostgreSQL：本机服务，端口 5432
消费者 Web 已恢复本地工程，使用 3000 端口；短信和网页支付配置见[消费者 Web 手册](consumer-web.md)。

Docker Desktop
└── Redis 8.10.0：根目录 compose.yml，宿主机映射 127.0.0.1:6383 -> 6379
```

Anaconda 或 Miniconda 不属于本项目的前置依赖。日常后端命令统一使用 `uv sync` 和 `uv run`，不要在主流程中混用 Conda 环境。

## 二、本地与生产环境区别

生产服务器为 Linux x86_64，由 1Panel 管理 Compose 和 OpenResty：

```text
1Panel
├── OpenResty
│   ├── api.yourdomain.com   → 127.0.0.1:18168
│   └── admin.yourdomain.com → 127.0.0.1:3001
├── 共享 PostgreSQL 18.4：每项目独立数据库、角色和密码
├── 共享 Redis 8.10.0：每项目独立逻辑库编号；高隔离场景使用独立 ACL 用户
└── 项目 Compose：backend、admin 和可选日志消费者（尚未接入 Web 生产服务）
```

| 维度 | 本地开发 | 生产环境 |
| --- | --- | --- |
| 应用运行方式 | Windows 本机进程 | Docker 应用容器 |
| PostgreSQL | 本机安装，`127.0.0.1:5432` | 1Panel 共享 PostgreSQL 18.4，通过外部网络访问 |
| Redis | Docker Desktop，`127.0.0.1:6383` | 1Panel 共享 Redis 8.10.0，通过外部网络访问 |
| HTTP 入口 | 直接访问 `127.0.0.1` | OpenResty 域名反向代理 |
| TLS | 不启用 | 1Panel 自动管理证书 |
| 环境变量 | 应用目录内本地文件 | 1Panel 或 Compose 注入 |
| 数据用途 | 开发和自动化测试 | 真实业务数据 |

生产 Backend 和可选日志消费者同时接入项目默认网络与外部 `1panel-network`，通过 `postgresql:5432` 和 `redis:6379` 访问共享服务；容器内连接地址不能使用 `localhost`。共享实例的项目隔离和生产迁移步骤见 [1Panel 单机生产运行手册](1panel-production-runbook.md)。

## 三、方案对比

### 方案 A：PostgreSQL 与 Redis 全部使用 Docker

```text
Docker Desktop
├── PostgreSQL 容器
└── Redis 容器

Windows 本机
├── Backend
└── Admin
```

优点：数据库隔离完整，版本容易锁定，新人环境容易复制。

缺点：与本机 PostgreSQL 和生产单实例多数据库模式存在额外差异，需要管理独立端口、连接和数据卷。当前 `compose.yml` 没有 PostgreSQL 服务，不能直接使用此方案。

### 方案 B：本机 PostgreSQL、Docker Redis、应用本机运行（采用）

优点：本地与生产都采用 PostgreSQL 单实例多数据库思路；后端和前端热重载、调试路径短；Compose 只管理 Redis，职责清晰。

缺点：开发者需要维护本机 PostgreSQL 服务；删除项目时需要单独确认并删除数据库和用户。

### 方案 C：完整 Dev Container

优点：工具链和系统依赖隔离最彻底。

缺点：全栈 Monorepo 在 Windows 上的挂载、热重载、多端口调试和 IDE 集成更复杂，当前阶段不采用。

## 四、前置条件

安装并确认以下工具可用：

| 工具 | 要求 | 用途 |
| --- | --- | --- |
| Git | 当前稳定版本 | 版本控制 |
| uv | 当前稳定版本 | Python、虚拟环境和后端依赖 |
| Node.js | 24 或更高版本 | 前端运行时，使用当前 Active LTS 或后续受支持版本 |
| pnpm | 11.17.0 或更高的 11.x | Monorepo 依赖管理，与根 `packageManager` 保持一致 |
| PostgreSQL | 主版本尽量与生产一致 | 本地数据库 |
| Docker Desktop | 包含 Docker Compose | 本地 Redis |
| 微信开发者工具 | 工程初始化时核对版本与基础库 | 小程序模拟器、调试与真机入口，不运行 Taro 源码 |

在 PowerShell 中检查：

```powershell
git --version
uv --version
node --version
pnpm --version
psql --version
docker version
docker compose version
```

如果 Docker Desktop 尚未启动，先启动并等待引擎进入 Running 状态。

## 五、首次初始化

以下命令默认从仓库根目录 `ckcoral` 开始执行。

### 1. 安装前端依赖

```powershell
pnpm install
```

pnpm workspace 只在仓库根目录维护一份 `pnpm-lock.yaml`，不要进入各应用分别生成锁文件。

### 2. 初始化后端 Python 环境

```powershell
Set-Location apps/backend
uv python install 3.14
uv python pin 3.14
uv sync
Set-Location ../..
```

- `uv python pin 3.14` 负责生成或更新项目 Python 版本声明；项目只使用常规 CPython 构建，不使用 free-threaded `3.14t`。
- `uv sync` 默认创建 `apps/backend/.venv` 并同步项目依赖。
- `uv run` 后续直接在该项目环境中运行命令，无需手动激活。
- 如果当前 PowerShell 自动激活了 Conda base 环境，可以先执行 `conda deactivate`，或新开一个未激活 Conda 的 PowerShell。

使用 `uv run python -c "import sys; assert sys.version_info[:2] == (3, 14); print(sys.version)"` 确认实际解释器。生产由 Backend 容器携带 Python，1Panel 宿主机 Python 版本不参与本项目运行时选择。

### 3. 初始化本机 PostgreSQL

先确认 PostgreSQL Windows 服务已经启动，然后使用管理员账号连接：

```powershell
psql -U postgres
```

在 `psql` 中执行一次：

```sql
CREATE USER ckcoral WITH PASSWORD 'your_local_password';
CREATE DATABASE ckcoral_dev OWNER ckcoral;
CREATE USER ckcoral_test WITH PASSWORD 'your_test_password' CREATEDB;
CREATE DATABASE ckcoral_test OWNER ckcoral_test;
GRANT ALL PRIVILEGES ON DATABASE ckcoral_dev TO ckcoral;
GRANT ALL PRIVILEGES ON DATABASE ckcoral_test TO ckcoral_test;
```

`CREATEDB` 只授予本机测试角色，用于创建和删除名称以 `_test` 结尾的临时迁移与恢复数据库。开发角色和生产角色不需要该权限。

退出 `psql`：

```text
\q
```

真实本地密码只写入被 Git 忽略的 `.env`，不得写回 `.env.example` 或提交到仓库。

### 4. 创建应用环境变量文件

```powershell
Copy-Item apps/backend/.env.example apps/backend/.env
Copy-Item apps/admin/.env.example apps/admin/.env.local
```

后端 `apps/backend/.env` 至少确认：

```dotenv
DATABASE_URL=postgresql+asyncpg://ckcoral:your_local_password@127.0.0.1:5432/ckcoral_dev
TEST_DATABASE_URL=postgresql+asyncpg://ckcoral_test:your_test_password@127.0.0.1:5432/ckcoral_test
REDIS_URL=redis://127.0.0.1:6383/0
TEST_REDIS_URL=redis://127.0.0.1:6383/15
```

前端公开变量会进入浏览器构建产物，禁止在 `NEXT_PUBLIC_` 或 `VITE_` 变量中保存密钥。

### 5. 启动 Redis

```powershell
docker compose up -d redis
docker compose ps
docker compose exec redis redis-cli ping
```

预期 Redis 返回：

```text
PONG
```

## 六、日常启动

本地开发已统一由根目录 [scripts/start-local.mjs](../../scripts/start-local.mjs)（及 PowerShell 入口 [scripts/start-local.ps1](../../scripts/start-local.ps1)）编排，聚焦 Backend（18168）、Admin（3001）与消费者 Web（3000）三端。验证用途服务结束后核对 PID、命令行和监听端口并清理。

### 方式一：单终端一键启动全栈三端（推荐）

```powershell
pnpm dev
```

执行流程：

1. 预检 `127.0.0.1:18168`、`127.0.0.1:3001`、`127.0.0.1:3000` 端口可用性与本机 PostgreSQL（5432）连通性。
2. 检查并拉起 Docker Desktop 与项目 Redis 容器（`127.0.0.1:6383`），通过 `redis-cli ping` 探活。
3. 在 `apps/backend` 执行 `alembic upgrade head` 与 `scripts.sync_permissions --check --confirm-database ckcoral_dev`。
4. 启动 Backend 并轮询 `/health/ready` 返回 `200` 后，并行启动 Admin 与消费者 Web，终端按 `[backend]`、`[admin]`、`[web]` 前缀汇聚日志；按 `Ctrl+C` 一键精准停止三端托管子进程树。

常用可选参数（通过 `pnpm dev -- <参数>` 或 `pnpm dev:backend -- <参数>` 透传）：

- `--apply-permissions`：同步权限目录并复核一致性后再启动服务。
- `--skip-migrate` / `--skip-check-permissions`：跳过启动前迁移或权限检查（显式指定 `--apply-permissions` 时不可跳过复核）。
- `--skip-redis` / `--skip-pg-check`：跳过 Redis 或 PostgreSQL 端口预检。
- `--stop-redis`：按 `Ctrl+C` 停止开发服务时同步停止项目 Redis 容器（保留数据卷）。

### 方式二：按需组合启动或仅启动后端

```powershell
pnpm dev:backend   # 仅启动 Backend（http://127.0.0.1:18168/docs）
pnpm dev:admin     # 自动启动 Backend（若未运行）+ Admin 管理后台（http://127.0.0.1:3001/）
pnpm dev:web       # 自动启动 Backend（若未运行）+ 消费者 Web（http://127.0.0.1:3000/）
```

说明：运行 `pnpm dev:admin` 或 `pnpm dev:web` 时会自动检查 `127.0.0.1:18168/health/ready`；若后端尚未启动，会自动完成 PostgreSQL/Redis 预检、迁移、权限核对并拉起后端等待就绪后再启动前端；若外部终端已有健康后端在运行，则自动复用且退出时不关闭外部后端。

也可在根目录运行 `powershell -NoProfile -File scripts/start-local.ps1 -Target all -ApplyPermissions` 调用同等能力。

### 终端三：小程序 watch 与微信开发者工具

`apps/miniapp` 已配置独立工程、公开浏览及身份与基础交易源码，以下开发命令可执行。微信登录默认关闭，联调配置、数据库与内容迁移见[小程序身份与内容接入](miniapp-identity-and-content.md)。技术版本、依赖与编译要求由[小程序工程标准](../architecture/miniapp-engineering-standard.md)维护。

履约、整单售后、评价与公开帮助也已有源码，继续沿用下方 watch 命令；配置公开联系方式和处理原退款请求见[履约售后接入手册](miniapp-fulfillment-and-aftersales.md)。新阶段源码尚未执行微信编译与平台验收。

本人资料头像、会员开通、双钱包流水、佣金和历史提现查询也沿用同一 watch 命令，无需另开 HTTP 服务或逐次手工构建。头像上传域名、本人资产绑定、资金权利及未知结果查询见[资料会员资金手册](miniapp-profile-and-finance.md)；默认登录关闭，新提现申请未开放。

推荐分享与本人积分查询同样沿用上述命令，页面入口位于个人中心。公开项目配置已登记实际 AppID；平台权限与环境准备完成后按[推荐积分手册](miniapp-referral-and-points.md)进行本地微信平台验收，登记 AppID 不代表验收通过。页面分享配置及封面复制配置变更后需重启 watch，无需新增服务。

1. 使用 Codex 或 VS Code 编辑同一工作区；Backend 与 Admin 按前两节独立运行。
2. 初始化专项完成后，在仓库根目录的独立终端启动小程序 watch：

   ```powershell
   pnpm --filter @ckcoral/miniapp dev:weapp
   ```

3. 等待首次编译成功，在微信开发者工具导入仓库的 `apps/miniapp` 目录；公开 project.config.json 已设置 miniprogramRoot 为 dist/，工具加载编译后的微信文件。使用已登记 AppID 对应的有权限微信账号；AppSecret 留在服务端。登录联调、真机、上传与发布仍需各自环境条件和授权。
4. 保持 watch 终端运行。保存源码后 Taro 自动重新编译，微信工具读取更新产物并按其自动编译设置刷新；关闭自动编译时需要在工具中手动编译。每次保存仍有编译过程，无需反复手动执行 production build。
5. 编译报错先修复，微信工具内旧页面不证明最新源码成功。新增依赖或修改编译配置后按具体变更重启 watch；退出开发时使用该终端的 Ctrl+C 停止。

`dev:weapp` 对应 `taro build --type weapp --watch`，保存源码后自动增量编译，保持该终端运行即可，不需要每次手动执行生产构建。微信工具监听 dist 变化并重新编译页面。Taro 源码不能直接作为微信原生源码运行；首次启动、依赖或 config/环境变量变更后需重新启动 watch。

微信工具项目根目录使用 `apps/miniapp`，以该目录的 `project.config.json` 为配置来源。Taro/Babel 负责工程编译，当前微信工具的 `es6` 与 `enhance` 均为 `true`，工具侧语法转换继续开启；`minified`、`minifyWXSS`、`minifyWXML` 均为 `true`，开启上传脚本、样式与模板压缩。修改项目配置后重新打开微信工程使其加载新配置；`dist/project.config.json` 是 Taro 生成文件，下次重启 watch 编译时同步，不手工维护。保留 `.map` 打包排除项和 `uploadWithSourceMap` 调试映射选项，不把磁盘 `.map` 大小直接计入主包。包体以微信工具实际处理结果为准，开发产物压缩不代表已切换为生产构建。

微信工具生成的 `apps/miniapp/.cloudbase/container/debug.json` 属于本地调试状态，已通过精确路径忽略并保留在本机，不提交到 Git；其他云开发配置不因此自动排除。

该流程不启动 H5 或 HTTP 服务，与 Backend 18168、Admin 3001 没有端口冲突。`pnpm --filter @ckcoral/miniapp build:weapp` 已配置，用于生产产物，明确点名授权后运行；要求显式 HTTPS 环境源站。watch 编译不代表生产构建、微信工具或真机验收通过。

默认公开 API 和资源源站为 `http://127.0.0.1:18168`。开发者工具连接本机 HTTP 时，在本地项目设置中勾选“不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书”，该设置只用于本机模拟器，保存在已忽略的 project.private.config.json，不提交到公开项目配置。Backend 必须已启动，否则页面会显示真实网络错误，页面不注入演示商品。

需要覆盖公开源站时，在终端三设置后再启动 watch，源站末尾不带斜线：

```powershell
$env:TARO_APP_API_BASE_URL = 'http://127.0.0.1:18168'
$env:TARO_APP_ASSET_BASE_URL = 'http://127.0.0.1:18168'
pnpm --filter @ckcoral/miniapp dev:weapp
```

资源支持配置源站的绝对地址和站内路径；使用独立资源域名时显式设置 ASSET 源站。启动失败先核对终端错误，不能通过关闭 pnpm 策略或全量清理缓存修复。日常轻量检查从根目录执行：

```powershell
pnpm --filter @ckcoral/miniapp typecheck
pnpm --filter @ckcoral/miniapp lint
pnpm check:workspace
pnpm check:boundaries
```

开发者工具模拟器的 API 地址使用明确的本地开发配置；手机 localhost 指向手机自身，真机应使用可达且符合微信域名/TLS 要求的开发 HTTPS 服务。当前消费者 Cookie 与小程序 Bearer、微信登录及真实资金渠道的适配缺口见[接口能力映射](../design/miniapp/api-coverage.md)，本地工具流程不消除这些接入前置条件。

#### 查看小程序页面跳转顺序

使用开发编译后，在微信开发者工具“调试器 → Console”筛选 `[路由轨迹]`。实现原理、字段解释、故障排查及上线前文件和配置清单统一见[页面跳转记录与上线配置简明指南](miniapp-route-trace-guide.md)。生产构建自动关闭监听和记录，上传前先停止 watch，防止覆盖生产产物；点击“上传”不会自动切换编译模式。

## 七、常用维护命令

### 后端

```powershell
Set-Location apps/backend
uv sync
uv run ruff check .
uv run ruff format --check .
uv run mypy app
```

pytest、测试数据库迁移和测试 Redis 不属于日常自动检查。只有用户在当前任务中明确授权 Backend 测试时才运行被点名的测试范围。

新增依赖：

```powershell
uv add package-name
uv add --dev package-name
```

### 前端

```powershell
pnpm lint
pnpm lint:md
pnpm typecheck
pnpm build
```

### Redis

查看状态和日志：

```powershell
docker compose ps
docker compose logs redis
```

停止 Redis 但保留容器：

```powershell
docker compose stop redis
```

删除本项目 Redis 容器并保留命名数据卷：

```powershell
docker compose down
```

日常操作不要使用 `docker compose down -v`，该命令会删除 Redis 数据卷。

## 八、数据与迁移边界

正常开发过程中，本地测试数据不迁移到生产环境：

- 表结构通过 Alembic 迁移文件同步。
- 初始基础数据通过种子脚本填充。
- 生产数据不得下载到普通本地开发环境。

确需迁移指定的非敏感基础数据时，先确认表范围、外键顺序、脱敏和回滚方案，再执行受控导出。例如：

```powershell
pg_dump -U ckcoral -d ckcoral_dev -t categories --data-only --file seed.sql
```

生成的 `seed.sql` 可能包含业务数据，不得默认提交到 Git。

## 九、生产数据库初始化参考

生产环境密码通过 1Panel 安全注入，下面只保留模板值：

```sql
CREATE USER ckcoral WITH PASSWORD 'strong_production_password';
CREATE DATABASE ckcoral_prod OWNER ckcoral;
GRANT ALL PRIVILEGES ON DATABASE ckcoral_prod TO ckcoral;
```

生产部署、备份、恢复和 OpenResty 配置应记录在后续的 `docs/operations/1panel-production-runbook.md` 中。

## 十、常见问题

### `uv` 使用了错误的 Python 环境

```powershell
Set-Location apps/backend
uv run python -c "import sys; print(sys.executable)"
```

输出路径应位于 `apps/backend/.venv`。如果输出指向 Conda 环境，关闭当前终端中的 Conda 激活状态后重新执行 `uv sync`。

### 后端无法连接 PostgreSQL

依次检查 PostgreSQL Windows 服务、5432 端口、数据库用户、数据库名和 `apps/backend/.env` 中的 `DATABASE_URL`。

### 后端无法连接 Redis

```powershell
docker compose ps redis
docker compose exec redis redis-cli ping
```

先启动 Docker Desktop；如果容器未运行，在仓库根目录执行 `docker compose up -d redis`。Redis 的宿主机映射端口必须与后端 `REDIS_URL` 一致；容器内 `redis-cli ping` 成功只证明容器内可用，后端是否可达还需检查 `/health/ready`。

### 查询登录开放状态成功，但微信登录返回 503

`GET /api/v1/auth/capabilities` 的 `login_enabled=true` 只表示服务端允许发起登录，不验证 Redis、PostgreSQL 或微信换码链路。实际 `POST /api/v1/auth/login` 先执行 Redis 登录限流，Redis 不可用时拒绝登录，不继续向微信换取身份。PostgreSQL 使用本机 Windows 服务，Redis 使用 Docker Desktop 中的容器，两者分别启动。

认证限流和会话刷新锁遇到 Redis 故障时，保留 `503 / SERVICE_UNAVAILABLE`。Backend 的 `ENVIRONMENT=local` 会分别提示 Redis 未初始化、连接失败、认证失败、请求超时或命令失败；连接失败时提示检查 Docker Desktop、Redis 容器与 `REDIS_URL`。非 local 环境使用安全提示，不输出连接串、地址、密码或底层异常原文。小程序直接展示后端返回的消息，无需重新编译。

后端结构化警告包含 `request_id`、`trace_id`、`dependency=redis`、`operation` 和 `reason`。`operation` 为 `rate_limit` 或 `refresh_lock`；`reason` 为 `not_initialized`、`connection_failed`、`authentication_failed`、`timeout` 或 `command_failed`。按失败响应的 `request_id` 定位日志。依赖恢复后重新发起登录，由小程序取得新 code，不重放旧登录请求。

只读检查当前依赖状态：

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:18168/health/ready'
```

健康响应的 `checks.database` 和 `checks.redis` 分别反映 PostgreSQL 和 Redis 的状态；全部关键依赖就绪时返回 `ready`。能力查询成功不能代替该检查，也不能证明微信登录已完成。

### 前端依赖或 workspace 链接异常

在仓库根目录重新执行：

```powershell
pnpm install
pnpm typecheck
```

## 十一、Codex Windows 沙箱基线

本项目使用 Windows 原生 ChatGPT/Codex 桌面端和 PowerShell，不以 Docker 或 WSL 作为 Codex 文件操作的默认运行边界。OpenAI 官方将 `elevated` 作为更强的首选沙箱，将 `unelevated` 作为从当前用户派生受限 Token 的备选实现。

本项目由当前用户个人使用，长期采用 `elevated + Custom (config.toml)`、`workspace-write`、默认联网、精确 uv Cache 可写根和代理环境过滤。网络开启不扩大文件写入范围，也不构成提交、推送、发布或部署授权。`CodexSandbox*` Owner 在实际工具操作正常时不属于故障，不通过 `unelevated`、完整访问权限或递归 `FullControl` 消除 Owner 差异。

Windows `curl.exe` 或 PowerShell HTTPS 在专用沙箱账户下返回 `SEC_E_NO_CREDENTIALS` 时，先使用 Node 或 Python HTTPS 对照诊断。Node 或 Python 正常时按当前 Schannel 兼容边界处理，确需系统客户端时只升级准确宿主命令，不修改沙箱 Profile、注册表 Hive、证书或 TLS 校验。

`config.toml` 位置、推荐模板、桌面端选项、同机多项目、跨电脑迁移、Cache、代理、受保护路径、正反向验证和最小 ACL 修复统一见 [Codex Windows 配置与 ACL 治理标准](codex-windows-config-acl-governance.md)。AI 任务读取和独立授权流程继续见 [AI 助手开发与文档读取指南](ai-assisted-development-workflow.md)。
