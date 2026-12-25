# 系统设置架构

## 1. 范围

系统设置提供跨业务可复用的运行时配置。本页描述现行实现与消费者边界。固定分组、字段、初始化及失败语义见[全域数据库字典](database-schema-guide.md)。所有分组都通过显式迁移初始化，运行时缺行、类型错误或 Schema 校验失败均视为不可用，不自动补行或猜测默认值。Web 站点信息消费 `site-profile`；短信登录及首次建号分别由环境开关 `WEB_LOGIN_ENABLED`、`WEB_REGISTRATION_ENABLED` 控制，历史密码注册设置不用于短信建号。

- `site`：Web 站点名称、LOGO、标题、关键词和描述。
- `registration`：历史密码公开注册配置；对应认证入口已退役，不控制 Web 短信首次建号。
- `miniapp_registration`：小程序首次建号开关，微信身份交换接口在创建新用户的事务中读取。
- `order_shipping`：统一平台运费规则，按省级规则和整单优惠后商品金额计算，供报价、结算和订单快照使用。
- `commission_control`：全平台分佣总开关，关闭时新的支付确认不产生佣金，历史已确认权益不重算。

Admin 的 `ckcoral Console` 名称、登录页与控制台 LOGO 不读取站点设置。

## 2. 数据模型

`system_settings` 每个固定分组一行：

| 字段 | 规则 | 用途 |
| --- | --- | --- |
| `id` | UUID v7 主键 | 稳定记录标识 |
| `setting_group` | 唯一、最长 50 | 源码声明的固定分组 |
| `setting_value` | JSONB Object | 分组完整值，由固定 Pydantic Schema 校验 |
| `revision` | 正整数 | 乐观并发版本，每次写入加一 |
| `updated_by` | 可空管理员外键，删除后置空 | 最后修改者摘要 |
| `created_at` | 带时区 | 创建时间 |
| `updated_at` | 带时区 | 最近更新时间 |

迁移按阶段固定创建 `site`、`registration`、`miniapp_registration`、`order_shipping` 和 `commission_control` 五行。公开注册、小程序首次建号和分佣开关初始关闭；平台运费按迁移提供的默认规则初始化。缺行、JSON 类型错误或 Schema 校验失败统一视为服务不可用，不在运行时补行或猜测默认值。

## 3. 强类型值

`site` 值固定包含 `name`、`logo`、`title`、`keywords`、`description`。关键词按 NFC 归一、去空、保持顺序去重，最多 20 项，每项最多 64 个字符。LOGO 元数据只保存相对路径、服务端确认 MIME、大小和 SHA-256。

`registration` 值只包含严格布尔值 `enabled`，保留后台读取、版本更新和审计；公开密码注册 POST 已退役。Web 短信首次建号检查环境开关 `WEB_REGISTRATION_ENABLED`，已存在账户登录不依赖该开关。

`miniapp_registration` 值包含 `schema_version=1` 和严格布尔值 `enabled`，只控制首次创建消费者主体，已绑定用户不因开关关闭而被停用。`POST /api/v1/auth/login` 的微信身份服务在首次建号事务中取得该行共享锁；设置更新取得排他锁，关闭与并发建号具有明确顺序。

`order_shipping` 值包含 `schema_version=1`、`region_level=province`、`default_rule` 和 `region_rules`。默认规则保存固定运费与包邮门槛，省级规则保存不重复的六位行政区编码、固定运费和包邮门槛；Admin 通过带 revision 的 GET/PUT 接口维护，报价和下单在事务内读取权威配置。

`commission_control` 值包含 `schema_version=1` 和 `commissions_enabled`。Admin 通过带 revision 的 GET/PUT 接口维护，支付确认在同一控制行上读取并锁定分佣决策；配置缺失或损坏时拒绝完成新的分佣决策。

## 4. 接口

公共接口：

```text
GET /api/v1/system/site-profile
GET /api/v1/auth/web/capabilities
GET /api/v1/auth/capabilities
```

SiteProfile 一次返回公开站点完整资料，不暴露内部路径、哈希、revision 或修改者。响应使用 `Cache-Control: no-store`，读取失败返回 503；Web 传播站点资料读取错误，认证能力区分禁用与不可用。两个认证 Profile 分别提供自身能力接口，旧 `/system/capabilities` 已退役。

Admin 接口：

```text
GET/PATCH /api/v1/admin/settings/site
PUT/DELETE /api/v1/admin/settings/site/logo
GET/PATCH /api/v1/admin/settings/registration
GET/PUT /api/v1/admin/settings/order-shipping
GET/PUT /api/v1/admin/settings/commission-control
```

每个端点分别声明对应分组的精确权限。写操作还要求 Admin Session、准确 Origin、CSRF 和审计。站点 PATCH 为局部合并，未提交字段保持不变；平台运费和分佣总开关使用完整版本化载荷；所有写请求必须携带读取时获得的 revision。

## 5. 配置媒体

本地默认目录为 `settings-media`，公开前缀为 `/static/settings`。生产使用 `/app/storage/settings-media`，与 `/app/storage/uploads` 分离但位于同一持久卷。

站点 LOGO 约束：

- 最大 2 MiB、最长边 4096、最多 1600 万像素。
- 只允许单帧 PNG、JPEG、WebP；JPEG 统一使用 `.jpg`。
- 禁止 SVG、GIF、动画、损坏、截断和仅靠文件名伪装的内容。
- 新上传采用 `site/logo-<32 位小写 hex 操作 ID>.png/jpg/webp` 不可变文件键；仍可读取存量固定 `site/logo.png/jpg/webp` 记录，路径不能由客户端任意指定。

写入顺序为：完整接收并 fsync staging、解码校验、写入操作清单、旧文件进入 trash、新文件原子替换、数据库事务提交、清理 trash 与清单。事务失败执行反向补偿。应用启动先扫描清单：数据库仍为旧 revision 时回滚，已经为预期新 revision 且媒体匹配时完成清理，其他组合记录 Critical 并拒绝就绪。

孤立 staging、trash 和数据库/文件漂移不会按时间静默清理。重新上传或删除可以修复已知 LOGO 漂移；未知恢复状态需要人工核查数据库 revision、清单与文件哈希。

## 6. Admin 与 Web

Admin `/settings` 固定显示“站点设置”和“注册设置”两个 Tab。至少拥有一项读取权限才显示菜单；Tab、只读状态和写按钮按精确权限控制。平台运费配置位于商品中心的“平台运费”页面，分佣总开关位于分销政策页的独立受控区域；两者都按各自设置权限控制。revision 冲突保留当前草稿，由管理员明确加载最新配置。

移除站点 LOGO 必须先显示统一标准警告弹窗，说明移除影响和重新上传的恢复方式，取消不请求接口。确认固定打开弹窗时的 revision，提交期间禁止重复确认及关闭，并阻止同组保存或上传。失败保留 LOGO、站点草稿和确认框并显示错误；发生 revision 冲突后必须取消、加载最新配置并重新确认，不自动用新 revision 重试删除。成功后才更新预览并关闭弹窗，完整交互约束见 [Admin 工程实施标准](admin-engineering-standard.md)。

Web 的服务端 `fetchSiteProfile()` 在同一次服务端渲染中去重；根 Metadata、登录与用户中心读取站点资料，旧注册页引导至短信登录。`/static/settings` 同源代理只允许上述受控 LOGO 路径及唯一正整数 revision 参数；请求有 10 秒超时，不跟随重定向，成功响应长期 immutable 缓存，上游失败及网络故障 no-store。

## 7. 部署、备份与扩展

- 本地文件驱动只支持单实例，或所有实例共享同一可靠文件系统并具备跨实例写入协调。
- PostgreSQL 与完整 `/app/storage` 卷必须在同一备份窗口备份和恢复。
- 数据库回滚不会删除配置媒体。回滚到旧应用版本时必须恢复该版本所需环境和契约，不能只降数据库。
- 新配置域先定义分组 Schema、权限、专用接口和固定 UI。只有经过独立 ADR 才能引入密钥存储、支付凭据、远程对象存储或动态表单。
