# docs/ 文档索引

> **文档来源**：`docs/` 是本仓库 PRD、ADR、架构、蓝图和运维等专题项目文档的唯一存储和发布来源。根规则、项目索引、计划、README、安全策略和 Changelog 按各自职责保留在稳定路径。GitHub Wiki 已停用，禁止将本目录同步或复制到 Wiki。
> **维护规则**：`docs/` 文档的路径、职责或说明变化时更新对应记录；正文勘误或细节更新后核对记录仍准确即可，不制造无事实变化的索引改动。
> 索引只写"路径 + 一句话说明"，不写长正文。

---

## 产品需求基线

| 文件                                               | 说明                                                             |
| -------------------------------------------------- | ---------------------------------------------------------------- |
| [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md) | 商城目标用户、适用场景、目标能力、非目标和当前阶段验收边界 |
| [MINIAPP_PRD.md](MINIAPP_PRD.md) | 微信小程序用户流程、需求编号、交付分组、跨端依赖和验收条件，细化全项目产品基线 |

---

## adr/ - 架构决策记录

> 记录重大技术选型和架构决策。只追加，不修改。如果推翻旧决策，新建一条 ADR 说明。

| 文件                                                                                         | 说明                                                                            |
| -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| [0001-全栈Monorepo架构决策.md](adr/0001-全栈Monorepo架构决策.md)                             | 为什么选择 pnpm workspace Monorepo、全栈工程边界与共享规则                      |
| [0002-Codex与Antigravity指令兼容决策.md](adr/0002-Codex与Antigravity指令兼容决策.md)         | 统一 AGENTS.md 规则正文、指令容量门禁，并通过 Antigravity Workspace Rules 桥接加载 |
| [0003-本地开发环境架构决策.md](adr/0003-本地开发环境架构决策.md)                             | 选择纯 uv、pnpm、本机 PostgreSQL 与 Docker Desktop Redis 的本地开发组合         |
| [0004-全项目索引与计划生命周期决策.md](adr/0004-全项目索引与计划生命周期决策.md)             | 建立全项目索引、全栈计划生命周期和永久计划登记                                  |
| [0005-GitHub Wiki停用与文档单一来源决策.md](adr/0005-GitHub%20Wiki停用与文档单一来源决策.md) | 停用 GitHub Wiki，以仓库 `docs/` 作为专题项目文档唯一发布来源                   |
| [0006-模块化单体与领域依赖边界决策.md](adr/0006-模块化单体与领域依赖边界决策.md)             | 采用模块化单体，明确领域所有权、公开协作端口和禁止的跨领域内部依赖              |
| [0007-受控迁移兼容策略决策.md](adr/0007-受控迁移兼容策略决策.md)                             | 禁止永久和隐式兼容，仅允许有期限、可观测、可删除的迁移窗口                      |
| [0008-不可变发布与生产追溯决策.md](adr/0008-不可变发布与生产追溯决策.md)                     | 分离 CI、镜像发布和生产部署，以 Commit SHA、镜像 digest 和部署记录建立追溯链    |
| [0009-Python运行时基线决策.md](adr/0009-Python运行时基线决策.md)                             | 统一标准 CPython 3.14、本地 uv、CI、容器补丁固定和标准库 UUID v7 边界           |
| [0010-浏览器认证会话RBAC与审计决策.md](adr/0010-浏览器认证会话RBAC与审计决策.md)             | 确定 Browser Cookie Profile、C/B 会话隔离、Refresh 权威、规范化 RBAC 与审计边界 |
| [0011-Admin采用AntDesignProV6与UmiMax决策.md](adr/0011-Admin采用AntDesignProV6与UmiMax决策.md) | Admin 全面采用官方 Ant Design Pro v6/Umi Max，保留项目安全、契约和质量边界 |
| [0012-统一文件资产采用可补偿本地存储决策.md](adr/0012-统一文件资产采用可补偿本地存储决策.md) | 统一文件资产采用存储端口、同文件系统原子提交、同主体去重和可恢复删除补偿 |
| [0013-全局系统设置与配置媒体决策.md](adr/0013-全局系统设置与配置媒体决策.md) | 全局设置采用单表分组 JSONB、固定强类型接口和独立可补偿配置媒体槽位 |
| [0014-共享PostgreSQL与Redis生产基础设施决策.md](adr/0014-共享PostgreSQL与Redis生产基础设施决策.md) | 生产共享 1Panel PostgreSQL 与 Redis，并按项目隔离数据库、角色、ACL、Key 和恢复范围 |
| [0016-独立商城基线与Web停用决策.md](adr/0016-独立商城基线与Web停用决策.md) | 历史独立商城及 Web 冻结决策；客户端边界已由 ADR 0021 接续 |
| [0017-小程序采用TaroReact与NutUI决策.md](adr/0017-小程序采用TaroReact与NutUI决策.md) | 小程序 Taro React、NutUI、Query、weapp 单目标与独立运行时的定版决策；公开浏览工程已实施 |
| [0018-小程序独立身份会话与内容边界决策.md](adr/0018-小程序独立身份会话与内容边界决策.md) | 独立 Bearer、内存凭据、未知下单恢复与受限内容迁移窗口 |
| [0019-消费者接口统一与浏览器认证退役决策.md](adr/0019-消费者接口统一与浏览器认证退役决策.md) | 历史消费者统一与浏览器认证退役；当前 Web 短信 Cookie 恢复由 ADR 0021 接续，密码入口保持退役 |
| [0020-微信静默建号与独立手机号绑定决策.md](adr/0020-微信静默建号与独立手机号绑定决策.md) | 微信自动建号、独立手机号补全、功能分层、身份冲突及平台开放边界 |
| [0021-自营商城多客户端与网页渠道决策.md](adr/0021-自营商城多客户端与网页渠道决策.md) | 自营边界、恢复消费者 Web、腾讯云短信及微信 Native/H5、统一账户和交易事实 |
| [0022-CKCoral直购当面交收双模隔离与消费者认证决策.md](adr/0022-CKCoral直购当面交收双模隔离与消费者认证决策.md) | 取消小程序交付范围、恢复受控密码登录与香港短信注册找回、繁中港币、单件直购双模隔离与仅迁数据库台账边界 |

---

## architecture/ - 架构设计说明

> 描述仓库和应用的结构设计，面向开发者，说明"是什么、为什么这样设计"。

| 文件                                                                            | 说明                                                                                       |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| [project-structure.md](architecture/project-structure.md)                       | 完整目录树 + 工程文件设计说明（全项目索引、全栈计划、AI 规则桥接、环境变量和锁文件等）     |
| [backend-engineering-standard.md](architecture/backend-engineering-standard.md) | Backend 配置、Router、事务、数据、外部调用、日志、探针、测试和质量门禁的具体实施标准       |
| [admin-engineering-standard.md](architecture/admin-engineering-standard.md) | Admin Umi/Pro 边界、请求状态、统一页面间距、响应式工具栏、列宽、开关交互与依赖准入 |
| [commerce-backend.md](architecture/commerce-backend.md) | 商城后端领域边界、阶段 1 至 6 及符合性修复后的商品交易、资金恢复、售后、分佣、钱包、会员资格、积分和对账机制 |
| [miniapp-architecture.md](architecture/miniapp-architecture.md) | 小程序公开浏览、身份与本人交易的 Feature 分层、状态归属及认证边界；验收结果见对应计划 |
| [miniapp-engineering-standard.md](architecture/miniapp-engineering-standard.md) | 小程序初始化精确版本、配置、代码边界、请求恢复、内容渲染与验证执行标准 |
| [miniapp-ui-standard.md](architecture/miniapp-ui-standard.md) | 小程序设计 tokens、组件、页面布局、异常反馈、安全区与视觉验收规范 |
| [module-boundaries.md](architecture/module-boundaries.md)                       | Backend 领域、Frontend Feature、共享包和机械依赖门禁的边界                                 |
| [error-model.md](architecture/error-model.md)                                   | 错误分类、HTTP 契约、分层处理和禁止吞错、假成功、静默降级的规则                            |
| [authentication-authorization.md](architecture/authentication-authorization.md) | Browser Cookie Profile、JWT、Session、CSRF、RBAC、管理操作保护和审计运行机制             |
| [testing-strategy.md](architecture/testing-strategy.md)                         | 单元、Service、Repository、API、standalone E2E、架构、迁移和契约测试策略                   |
| [observability-reliability.md](architecture/observability-reliability.md)       | 部署等级、健康探针、安全事件、同事务审计、请求元数据 Stream、SLO、容量和恢复演练基线       |
| [file-asset-storage.md](architecture/file-asset-storage.md) | 统一文件资产的存储端口、上传安全、去重、删除恢复清单、启动恢复及生产卷边界 |
| [system-settings.md](architecture/system-settings.md)                           | 系统设置的数据模型、强类型接口、注册 Fail Closed、配置媒体恢复及三端消费边界             |
| [全栈Monorepo架构规划原始方案.md](architecture/全栈Monorepo架构规划原始方案.md) | 全栈架构原始规划参考，包含技术选型对比、电商领域设计与部署规范 |
| [database-schema-guide.md](architecture/database-schema-guide.md) | 全域数据库字典：73 张业务表及固定配置分组，含运营内容、缩略图、SKU 图片、网页支付、字段约束、事务恢复与分版本迁移验证证据 |

---

## design/ - 页面设计资产

| 文件 | 说明 |
| --- | --- |
| [design/miniapp/README.md](design/miniapp/README.md) | 已确认 V1 风格与 V2 完整静态设计图集入口、文件职责与验收边界 |
| [design/miniapp/catalog-v2.md](design/miniapp/catalog-v2.md) | 188 张页面、弹层和状态图及 36 张分组总览的完整链接目录 |
| [design/miniapp/api-coverage.md](design/miniapp/api-coverage.md) | 页面与现有消费端接口、业务状态、源码证据及未接通能力的映射 |
| [design/miniapp/flows.md](design/miniapp/flows.md) | 浏览购买、订单售后、身份地址与会员资金的全链路设计和状态覆盖 |

---

## blueprints/ - 业务扩展蓝图

> 商城业务领域的设计思路、数据模型和实施步骤记录在这里，供本项目后续计划参考。

| 文件                                                           | 说明                                                                         |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| [blueprints/commerce/README.md](blueprints/commerce/README.md) | 电商业务蓝图：领域划分（商品/库存/购物车/订单/支付/促销/评价）与演进参考 |

待补充目录（有需要时创建）：

- `blueprints/cms/` - 内容管理系统蓝图
- `blueprints/blog/` - 博客系统蓝图
- `blueprints/corporate-site/` - 企业官网蓝图

---

## operations/ - 运维操作手册

> 可执行的操作步骤文档，面向部署和日常运维，不讲理论只讲操作。

| 文件 | 说明 |
| --- | --- |
| [local-dev-environment.md](operations/local-dev-environment.md) | Windows 本地开发手册：纯 uv、pnpm、本机 PostgreSQL、Docker Desktop Redis、Codex 默认联网沙箱基线与生产环境边界 |
| [miniapp-route-trace-guide.md](operations/miniapp-route-trace-guide.md) | Taro 入口路由记录原理、微信 Console 查看方法及上线前文件与配置清单 |
| [miniapp-identity-and-content.md](operations/miniapp-identity-and-content.md) | 小程序登录配置、权限与迁移前置、未知订单恢复和受限说明迁移步骤 |
| [miniapp-fulfillment-and-aftersales.md](operations/miniapp-fulfillment-and-aftersales.md) | 小程序履约、整单售后恢复、评价资格与公开支持配置 |
| [wechat-pay.md](operations/wechat-pay.md) | 微信支付公钥模式配置、通知、Worker、退款恢复、账单核对及平台发货启用步骤 |
| [consumer-web.md](operations/consumer-web.md) | 消费者 Web 运行、腾讯云短信、微信 Native/H5、运营内容、迁移与交易恢复边界 |
| [miniapp-profile-and-finance.md](operations/miniapp-profile-and-finance.md) | 本人资料头像、会员开通、双钱包流水、佣金及历史提现查询和未知结果恢复 |
| [miniapp-referral-and-points.md](operations/miniapp-referral-and-points.md) | 本人推荐关系、主动绑定、微信分享与原码恢复，积分账户与流水、预留 AppID 和平台验收边界 |
| [environment-variables-and-backend-local-run.md](operations/environment-variables-and-backend-local-run.md) | Backend 与 Admin 环境变量、Backend 初始化、权限同步和本地检查步骤 |
| [admin-local-development-and-validation-troubleshooting.md](operations/admin-local-development-and-validation-troubleshooting.md) | Admin Umi 本地启动、测试、浏览器验证、跨栈前置条件和迁移故障排查 |
| [ai-assisted-development-workflow.md](operations/ai-assisted-development-workflow.md) | AI 助手规则读取与跨端实施指南：第 17 节为修改前必读流程，第 18.1 节定义 git-sync 全仓本地交付授权、保留整合与自动恢复 |
| [miniapp-account-security.md](operations/miniapp-account-security.md) | 小程序账户设置、本人登录会话明确集合撤销与原意图恢复、只读注销核对及关闭边界 |
| [codex-windows-config-acl-governance.md](operations/codex-windows-config-acl-governance.md) | Codex Windows `config.toml`、默认联网、Schannel、GitHub CLI Keyring、`elevated + Custom`、ACL 诊断、验证、最小修复和回滚标准 |
| [uv使用指南.md](operations/uv使用指南.md) | uv 原理、纯 uv 环境方案、常用命令和 conda 对比 |
| [pnpm使用指南.md](operations/pnpm使用指南.md) | pnpm 存储机制、workspace 共享包、Markdown 检查等常用命令和 npm 对比 |
| [github-actions-workflows.md](operations/github-actions-workflows.md) | GitHub Actions 自动 CI、受控 OpenAPI 例外、仅线上 Security 与离线门禁说明 |
| [release-and-rollback.md](operations/release-and-rollback.md) | 镜像发布、生产部署和按固定 digest 回滚的通用边界与授权原则 |
| [container-build-and-run.md](operations/container-build-and-run.md) | 应用镜像构建、系统包更新、迁移初始化、生产 Compose 和健康验证 |
| [1panel-production-runbook.md](operations/1panel-production-runbook.md) | 1Panel 单机生产配置、迁移、OpenResty、日志、备份、恢复和回滚步骤 |
| [product-detail-images.md](operations/product-detail-images.md) | 商品详情图集的迁移、可信元数据回填、启用顺序与恢复边界 |
| [database-backup-restore.md](operations/database-backup-restore.md) | 备份参数、本地恢复演练、生产恢复和数据库迁移保护步骤 |
| [spec-library-initialization.md](operations/spec-library-initialization.md) | 电商公共规格属性库的本机开发库检查、备份、清空重建、提交后核验和恢复边界 |
| [incident-response.md](operations/incident-response.md) | 事故分级、角色、止损、恢复验证、状态沟通和复盘步骤 |
| [docker-desktop-redis使用指南.md](operations/docker-desktop-redis使用指南.md) | Docker Desktop Redis 架构选型、日常启停、会话限流关键依赖、多项目数据隔离与生产建议 |

---

## 索引维护说明

新增文档时，在对应目录区块的表格中追加一行：

```text
| `文件名.md`（链接到对应相对路径） | 一句话说明文档用途 |
```

修改文档时，如果文档用途或范围发生变化，更新对应行的说明文字。

删除文档时，同步删除对应行，并在行末注明删除原因（可选）。
