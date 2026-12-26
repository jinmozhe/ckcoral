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
- 新增商品分类销售类型与正常物品多件库存直购闭环（Alembic 迁移 `20261225_07`）：
  - `product_categories` 新增 `purchase_mode`（`single_direct` 单件直购 / `normal_goods` 正常物品），管理端商品分类页同步接入商品类型与积分兑换比率（`points_earn_ratio`）一站式配置，支持子分类继承默认值且允许独立修改，并拦截存在多件库存或多件待交易单时切回单件直购。
  - 直购下单、成交、取消、批次封存开售及 Excel 导出全面支持双模式隔离：单件直购不显库存且拍下即下架；正常物品前端实时显库存、弹窗填写购买数量确认扣库存并生成待交易单，库存为 0 时仍保留展示并禁用购买，管理端更新补货后自动解锁可买，且不受旧批一键封存与成交终态下架影响。
  - 消费者 Web `/direct` 同步新增启用分类筛选栏，我的直购订单、会员直购中心与后台直购订单工作台补齐购买数量与单价展示。
- 重构管理端会员等级管理为方案 A 单表一站式配置并新增“购买数量”晋升指标（Alembic 迁移 `20261225_08`）：
  - 扩展 `member_level_conditions` 与 `membership_qualification_events` 支持 `purchase_count`（购买数量）指标；直购当面成交确认时自动记录成交商品总件数并参与等级自动评估。
  - `GET /api/v1/admin/member-levels` 批量预加载关联条件，新增 `POST/PUT /api/v1/admin/member-levels/{level_id}/configure` 单事务一站式配置接口。
  - 管理端 `MemberLevelsPage` 取消割裂双 TAB，改为单表总览（等级名称、消费方式、消费金额 HKD、折扣优惠、购买数量、所需积分、其他条件与状态）+ 单弹窗一站式编辑 + 行级“全部条件”高级抽屉。
- 统一全栈标准时间存储、返回与前端格式化规范：
  - 后端数据库异步引擎连接显式锁定会话 `timezone=UTC`，新增 `app/core/datetime_utils.py`（`utc_now`、`ensure_utc`、`format_utc_iso`、`UTCDateTime`），并收口微信对账解析与请求元数据日志为标准 UTC ISO 8601（`Z` 结尾）。
  - 新增零依赖共享包 `packages/datetime`（`@ckcoral/datetime`），统一提供 `formatDateTime`（固定输出 `YYYY-MM-DD HH:mm:ss`）及表单本地时间转换函数；同步更新 `apps/admin/Dockerfile` workspace 清单。
  - 收口管理端全部 19 处与消费者 Web 全部 9 处时间展示（含 SSR 默认时区保护），清零原始 ISO 裸出与散落 `toLocaleString` 调用。
- 优化管理端订单管理页面 `/trade/orders` 筛选能力与状态展示：
  - 后端 `/api/v1/admin/orders` 扩展 `created_from`、`created_to`（强制带时区并规范化为 UTC）、`username` 与 `phone`（仅输入数字号码、服务端剥离 E.164 区号前缀后匹配），并按资源白名单仅对订单开放。
  - 管理端 `CommerceList` 扩展 Ant Design `DatePicker.RangePicker`（年月日 `YYYY-MM-DD`、支持单边筛选与重置联动）、控件宽度与校验规则配置；订单管理页将“用户”改为“用户名”（`110px`）、新增“手机号”筛选（`140px`，不含前缀）、收紧“状态”下拉框（`92px`）、移除“类型”筛选项、接入“创建时间”范围筛选，并将列表与详情中的订单状态统一显示为中文。

- 升级商品主图三层文件资产架构并完成 7 个目标目录历史商品图片标准化导入（Alembic 迁移 `20261226_02`）：
  - `assets` 表新增 `detail_file_key`、`detail_url`、`detail_size` 三列与对称非空约束，商品主图上传档位（`product_gallery`）统一保留 100% 原始高清原字节作为主文件，同时按 `1000:668` 比例居中裁剪派生 `1000×668` WebP 详情图（≤ 200 KB）与 `480×321` WebP 缩略图（≤ 80 KB），三文件共享私有 staging、提交与 trash 恢复清单补偿。
  - 新增 `apps/backend/scripts/import_legacy_media_assets.py`（支持 `--dry-run` 预检、单张事务断点续跑与 `--verify-only` 实盘核账），完成 7 个目录共 1,541 张去重原图（1,906 件商品、1,122 条订单明细 480px 缩略图快照）标准化导入与核账。
  - 管理端 `AssetsPage` 与 `ProductImageGallery` 升级为列表默认读 480px 缩略图、预览默认展示 `1000×668` 详情图并支持按需查看最高清原图及三层地址复制。

### Changed

- 全仓包名、认证 Cookie、JWT 签发与受众、前端标识与文档规则统一为 `ckcoral`。
- 重置 `plans/INDEX.md` 与 `PROJECT_INDEX.md` 为 `ckcoral` 独立项目起点。

### Removed

- 清理旧项目的外部镜像构建、发布与部署流水线、脚本及对应运维手册，切断与历史外部仓库的一切关联。
- 清空原项目遗留历史计划、旧参考分析文档及小程序旧 AppID 配置。
- 按 2026-12-26 产品决议彻底移除对外客户反馈功能（Alembic 迁移 `20261226_03`，权限目录版本 `2026-12-26.1`）：删除 `customer_feedbacks` 数据表、清理 `feedbacks:read/update/delete` 权限码及历史反馈台账，并移除 Backend/Admin/Web 全部反馈接口、页面、导航与 `UploadScene.FEEDBACK` 上传场景。
