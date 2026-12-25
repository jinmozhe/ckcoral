# 容器构建与运行手册

## 1. 范围

现有生产构建和编排只包含 Backend 与 Admin。消费者 Web 本地工程已恢复，生产镜像、网关和部署验收尚未接入，不能将本手册视为 Web 已上线的依据。

## 2. 本地构建

从仓库根目录执行以下命令。构建属于用户明确授权的重型验证，不作为日常门禁。

```powershell
docker build -f apps/backend/Dockerfile -t ckcoral-backend:local .
docker build -f apps/admin/Dockerfile -t ckcoral-admin:local .
```

检查镜像架构和运行用户：

```powershell
docker image inspect ckcoral-backend:local --format '{{.Architecture}} {{.Config.User}}'
docker image inspect ckcoral-admin:local --format '{{.Architecture}} {{.Config.User}}'
```

## 3. 不可变镜像发布原则

`ckcoral` 尚未接入外部自动发布流水线；后续按专项计划接入镜像仓库时，须遵循以下不可变约束：

- 使用 `ckcoral` 独立镜像命名空间与最小权限凭据，禁止复用其他历史仓库的镜像源或密钥。
- 每个镜像发布流程须包含安全扫描、SBOM 与构建来源证明，按 `sha-<完整 Commit SHA>` 标记并记录完整 `@sha256:` digest。
- 候选标签与构建缓存禁止用于生产部署。

## 4. 生产 Compose

生产目录需要 `compose.prod.yml`、根 `.env` 和 `apps/backend/.env`。根 `.env` 只包含两张完整镜像 digest。执行前运行：

```powershell
docker compose --env-file .env -f compose.prod.yml config --quiet
docker compose --env-file .env -f compose.prod.yml pull
docker compose --env-file .env -f compose.prod.yml up -d --wait
docker compose --env-file .env -f compose.prod.yml ps
```

Backend 仅绑定 `127.0.0.1:18168`，Admin 仅绑定 `127.0.0.1:3001`，由 1Panel OpenResty 处理公网入口。PostgreSQL 和 Redis 使用外部 `1panel-network`；Backend 和请求日志消费者可以接入该网络，Admin 不得直接接入。

生产迁移、权限同步、镜像发布、部署和回滚均需单独授权。部署后核对 Backend 健康端点、Admin `/healthz`、运行镜像完整 digest 和 OpenResty 路由。
