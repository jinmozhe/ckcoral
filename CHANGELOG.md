# 变更日志

本文件记录 `ckcoral` 项目已交付的能力与治理变化。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]

### Added

- 建立 `ckcoral` 独立全栈商城仓库基线（Backend、Admin、Miniapp、Consumer Web 与共享包 `@ckcoral/*`）。
- 绑定新远端仓库 `https://github.com/jinmozhe/ckcoral.git`，保留基础质量门禁（Governance、Backend、Frontend、Full Validation、Security）。
- 落地 CK Coral 全栈功能演进（阶段 0 至阶段 5，Alembic 迁移 `20261225_01` 至 `20261225_05`，权限目录版本 `2026-12-25.4`）：
  - 消费者 Web 繁体中文认证闭环：用户名/手机 + Argon2id 密码登录、香港 `+852`/内地 `+86` 短信用途隔离注册与找回、协议版本留痕（`content_pages`）及登录后改密改名。
  - HKD 单件直购与当面交收核心：商品视频资产（`product_video`）、四态批次封存与一键开售预览、原子直购下单（会员折扣 + 自动 1:1 积分抵扣 + 防超卖下架）、三入口唯一共用的当面成交与客服取消引擎及后台直购工作台。
  - 积分与交易反馈闭环：积分业务规则维护（`points_rules`）、注册自动赠分、客服防负余额人工调分、繁体中文会员直购中心（等级进度、待交易单汇总与积分流水）与已成交会员交易后公开反馈板（`customer_feedbacks`）。
  - 运营批量表格与看板：零依赖安全 `.xlsx` 引擎、商品两阶段导入（保留名称中间空格并过滤空相册）、直购订单按筛选全量导出与按表头名称防错列两阶段回导、管理员个人已读游标新单提醒及按日/周直购销量趋势看板。
  - 历史数据库标准化迁移：新增 `legacy_id_mappings`、`legacy_media_references` 与 `legacy_order_archives` 三张台账表及 `scripts/migrate_legacy_mysql.py` 7 阶段幂等迁移与 5 项平账核验 CLI（硬编码剥离明文密码、严禁向 `assets` 伪造未复制媒体文件）。

### Changed

- 全仓包名、认证 Cookie、JWT 签发与受众、前端标识与文档规则统一为 `ckcoral`。
- 重置 `plans/INDEX.md` 与 `PROJECT_INDEX.md` 为 `ckcoral` 独立项目起点。

### Removed

- 清理旧项目的外部镜像构建、发布与部署流水线、脚本及对应运维手册，切断与历史外部仓库的一切关联。
- 清空原项目遗留历史计划、旧参考分析文档及小程序旧 AppID 配置。
