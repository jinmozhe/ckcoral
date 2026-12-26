# 全栈实施计划永久登记

本文件永久登记 `ckcoral` 仓库中全部实施计划的状态、结果、范围和用途。

计划创建、格式和保护规则见 [README.md](README.md)；当前活动计划见 [../PROJECT_INDEX.md](../PROJECT_INDEX.md)。

| 计划文件 | 状态 | 结果 | 关联需求 | 范围 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `plans/2026-12-25_CKCoral旧站功能需求迁移与全栈演进计划.md` | 实施中 | 不适用 | BASE-GEN-001..006, BASE-BE-001..004, BASE-ADMIN-001..006, BASE-WEB-001..003, BASE-COM-001..305, BASE-CKC-001..008 | Backend, Admin, Web, API Client, Database, Deployment, Documentation | 以本项目标准体系重塑建表并承接旧站 ThinkPHP 3 功能需求，仅迁移 MySQL 数据库数据（不含小程序、不迁大体积物理媒体） |
| `plans/2026-12-25_商品分类销售类型与正常物品库存直购计划.md` | 已结束 | 已完成；全栈代码、OpenAPI 契约与客户端、轻量门禁及本地 `ckcoral_dev` 数据库升级（`20261225_07`，`alembic check` 零漂移）均已通过，重型测试按策略未执行 | BASE-GEN-004, BASE-API-001..002, BASE-DB-001, BASE-ADMIN-004, BASE-COM-001, BASE-COM-004, BASE-CKC-003..006, BASE-QUAL-001 | Backend, Admin, Web, API Client, Database, Documentation | 商品分类新增单件直购与正常物品销售类型并打通积分兑换比率配置，实现正常物品库存展示、弹窗选数量下单、零库存禁购保留展示及补货自动解锁闭环 |
| `plans/2026-12-25_会员等级一站式配置与购买数量指标计划.md` | 已结束 | 已完成；方案 A 单表一站式重构、`purchase_count` 指标全栈代码、OpenAPI 契约与客户端、全部轻量门禁及本地 `ckcoral_dev` 数据库升级（`20261225_08`，`alembic check` 零漂移）均已通过，重型测试按策略未执行 | BASE-GEN-004, BASE-API-001..002, BASE-DB-001, BASE-ADMIN-001..003, BASE-ADMIN-006, BASE-COM-301, BASE-CKC-005, BASE-QUAL-001 | Backend, Admin, API Client, Database, Documentation | 采纳方案 A 重构会员等级管理页为单表总览与单弹窗一站式配置，并在数据库与自动升级引擎新增购买数量（`purchase_count`）指标 |
| `plans/2026-12-26_标准时间存储返回与双端统一格式化计划.md` | 已结束 | 已完成；后端数据库 UTC 会话锁定与标准时间工具、共享包 `@ckcoral/datetime`、Admin 全部 19 处与 Web 全部 9 处时间展示统一收口、三端测试源码、文档同步及全栈轻量门禁均已通过，重型测试与浏览器验收按策略未执行 | BASE-GEN-001, BASE-GEN-004..005, BASE-BE-002, BASE-DB-001, BASE-ADMIN-001..002, BASE-WEB-001, BASE-QUAL-001 | Backend, Admin, Web, Deployment, Documentation | 锁定数据库与后端标准 UTC 时间输出，新增 `@ckcoral/datetime` 共享包并统一 Admin 与 Web 全部时间格式化为 `YYYY-MM-DD HH:mm:ss` |
| `plans/2026-12-26_管理端积分管理用户列展示优化计划.md` | 已结束 | 已完成；后端积分账户契约与只读关联查询、OpenAPI 导出与前端 API Client 生成、管理端积分管理页用户标识展示与全部轻量门禁均已通过，重型测试与浏览器验收按策略未执行 | BASE-API-001..002, BASE-ADMIN-001..002, BASE-COM-301 | Backend, Admin, API Client, Documentation | 扩展积分账户只读列表用户基础字段，将管理端积分管理页用户标识列调整为显示用户名及手机号而非用户 ID |
