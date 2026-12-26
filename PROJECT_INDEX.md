# ckcoral 项目索引

本文件是 `ckcoral` 的项目身份、当前阶段、活动计划和权威入口。全部实施计划的永久登记见 [plans/INDEX.md](plans/INDEX.md)。

## 项目身份

| 字段 | 当前值 |
| --- | --- |
| 项目名称 | `ckcoral` |
| 项目角色 | 标准自营电商与多级分销全栈商城平台，不包含商家及物业 |
| 项目类型 | 独立全栈商城仓库（`https://github.com/jinmozhe/ckcoral.git`） |
| 当前阶段 | `ckcoral` 独立仓库初始化完成：已清理旧发布流水线与外部历史关联，包名、认证标识、OpenAPI 契约、客户端与文档基线统一为 `ckcoral`。Backend、Admin、Miniapp 与 Consumer Web 已具备本地源码与轻量门禁；本地数据库、真实渠道、动态测试及生产发布链尚未接入 |
| 业务范围 | SPU/SKU 商品、品牌与属性、库存管理、会员价格与平台运费报价、会员资格与积分账本、三级分佣政策、钱包、购物车、结算、订单、履约及售后补偿已有本地后端源码基础；真实渠道、独立数据库初始化与验收、常驻 Worker 及生产发布部署待后续专项计划推进 |

## 权威入口

| 事项 | 唯一来源 | 用途 |
| --- | --- | --- |
| 全仓库长期规则 | [AGENTS.md](AGENTS.md) 与各应用级 `AGENTS.md` | 任务读取、工程边界、验证和交付规则 |
| 项目身份与阶段导航 | [PROJECT_INDEX.md](PROJECT_INDEX.md) | 项目身份、当前阶段、活动计划和权威入口 |
| 详细实现状态 | 实际源码、配置、迁移、生成契约与对应架构文档 | 判断具体能力、接口和运行机制是否已经实现 |
| 产品需求基线 | [docs/PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md) | 商城目标用户、能力、非目标和验收边界 |
| 全域目标数据库字典 | [docs/architecture/database-schema-guide.md](docs/architecture/database-schema-guide.md) | 目标物理模型、字段约束、配置与事务说明 |
| 小程序详细需求 | [docs/MINIAPP_PRD.md](docs/MINIAPP_PRD.md) | 小程序用户流程、需求编号与专项验收 |
| 小程序工程设计 | [docs/architecture/miniapp-architecture.md](docs/architecture/miniapp-architecture.md) | 公开浏览、身份与本人交易的分层、调用链及状态归属 |
| 小程序技术决策 | [docs/adr/0017-小程序采用TaroReact与NutUI决策.md](docs/adr/0017-小程序采用TaroReact与NutUI决策.md) | 已定版技术路线与取舍 |
| 小程序工程标准 | [docs/architecture/miniapp-engineering-standard.md](docs/architecture/miniapp-engineering-standard.md) | 版本、配置、依赖、请求、内容与验证要求 |
| 小程序 UI 规范 | [docs/architecture/miniapp-ui-standard.md](docs/architecture/miniapp-ui-standard.md) | 设计 tokens、组件、页面与交互验收标准 |
| 小程序页面设计 | [docs/design/miniapp/README.md](docs/design/miniapp/README.md) | 静态设计图集入口、能力映射及流程说明 |
| 小程序账户安全 | [docs/operations/miniapp-account-security.md](docs/operations/miniapp-account-security.md) | 账户设置、本人会话撤销及注销前置边界 |
| 消费者 Web 运行手册 | [docs/operations/consumer-web.md](docs/operations/consumer-web.md) | 腾讯云短信、微信 Native/H5、运营配置、迁移及交易恢复 |
| 计划规则 | [plans/README.md](plans/README.md) | 计划创建、格式、状态、完成和保护规则 |
| 计划永久登记 | [plans/INDEX.md](plans/INDEX.md) | 全部实施计划的路径、状态、结果、范围和用途 |
| 项目文档清单 | [docs/README.md](docs/README.md) | `docs/` 下全部项目文档导航 |
| 架构决策 | [docs/adr/](docs/adr/) | 长期技术取舍及其理由 |
| 架构机制 | [docs/architecture/](docs/architecture/) | 当前系统边界、认证、错误、测试和可靠性机制 |
| 开发与运维步骤 | [docs/operations/](docs/operations/) | 本地开发、运维、恢复和故障处理 |
| 已交付变化 | [CHANGELOG.md](CHANGELOG.md) | 已交付能力和版本变化 |
| 安全治理 | [SECURITY.md](SECURITY.md) | 漏洞报告、安全响应和安全开发要求 |
| OpenAPI 契约 | [openapi.json](openapi.json) | 后端导出的唯一机器契约，禁止手工修改 |

## 活动计划

| 计划 | 状态 | 当前工作 |
| --- | --- | --- |
| [CK Coral 旧站功能需求迁移与全栈演进计划](plans/2026-12-25_CKCoral旧站功能需求迁移与全栈演进计划.md) | 实施中 | 阶段 0 至阶段 5 源码与轻量门禁已完成，本地 `ckcoral_dev` 已升级至 `20261226_03 (head)`（`alembic check` 零漂移）、完成 122 项权限同步（已移除客户反馈功能）、全量历史数据迁入及 7 目录 1,541 张三层商品图片资产导入核账；待处置 7 组旧站历史重复待交易单、推进 Web 前台详情图点击查看最高清原图交互及后续专项验收 |

全部计划状态与结果见 [plans/INDEX.md](plans/INDEX.md)。
