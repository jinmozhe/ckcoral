# 微信小程序工程实施标准

## 1. 职责与当前状态

本文是 `apps/miniapp` 技术栈、依赖准入、代码、配置和验证的执行标准。技术取舍见 [ADR 0017](../adr/0017-小程序采用TaroReact与NutUI决策.md)，目录与协作机制见[小程序架构](miniapp-architecture.md)，视觉与组件要求见[小程序 UI 规范](miniapp-ui-standard.md)，需求见[小程序 PRD](../MINIAPP_PRD.md)。

当前工程、公开浏览、独立身份、个人中心、地址、购物车、结算和基础订单及受限 HTML 已有源码。微信编译、正式 AppID、独立数据库初始化、真实登录、真机与发布未验证；默认微信登录关闭，当前阶段见[项目索引](../../PROJECT_INDEX.md)。

本人履约、整单售后、评价与公开帮助及五个 service 分包页面已有源码，规则沿用现有 tokens、Query、Bearer 和生成类型。退款发送前保存按用户与订单隔离的原请求意图，查询确认或显式同键恢复；评价未知结果只查询本人事实。操作步骤见[履约售后手册](../operations/miniapp-fulfillment-and-aftersales.md)。

个人资料、会员等级查询、双钱包流水、佣金及历史提现查询已有六个页面源码，使用与身份/域名前置见[资料会员资金手册](../operations/miniapp-profile-and-finance.md)。头像使用原生上传和本人资产绑定，沿用会话取消与代次隔离；新提现申请继续关闭。

推荐分享与本人积分查询已沿用现有技术基线实现。分享使用页面级 useShareAppMessage、enableShareAppMessage 和原生 openType=share；固定无账户数据的 5:4 PNG 由编译配置显式复制。推荐写入保留本人原码并主动确认，积分不转为 JavaScript Number。2026-10-09 已核验微信/Taro 当前官方文档与锁定版本类型，来源与平台待验收项见[推荐积分手册](../operations/miniapp-referral-and-points.md)，未升级依赖或执行微信编译。

## 2. 初始化技术栈与版本

源码迁移包含手机号及外部身份范围结构与 `ix_product_categories_icon` 索引对齐（对应决策见 [ADR 0020](../adr/0020-微信静默建号与独立手机号绑定决策.md)），不改变下述前端版本基线。

| 能力 | 确定基线 | 执行要求 |
| --- | --- | --- |
| 应用 | `apps/miniapp`、`@ckcoral/miniapp` | 独立 pnpm workspace 包，只交付微信 weapp |
| Taro | 4.3.0 | 同序列 CLI、taro、runtime、shared、helper、components、React/微信插件和 runner 精确同版；按官方模板实际需要声明 |
| React | 18.3.1 | 应用内单一实例；不引入 react-dom，不改变 Admin React 19 |
| React 类型 | `@types/react` 18.3.31 | 小程序 tsconfig 只解析本应用匹配的 React 类型 |
| 语言 | TypeScript 5.9.3、strict | 独立 JSX 与平台类型；不直接继承 Admin 的浏览器/Umi 配置 |
| 编译 | `@tarojs/webpack5-runner` 4.3.0 | `compiler.type = 'webpack5'`；其声明 webpack peer 为 5.91.0，初始化须按实际解析核对，不强行覆盖为不支持的版本 |
| UI | `@nutui/nutui-react-taro` 3.0.20 | 明确无后缀稳定版本，不随 latest 自动切换 cpp 或 beta |
| 图标 | `@nutui/icons-react-taro` 3.0.2 | 按需导入，与组件使用的传递图标版本核对去重 |
| 服务端状态 | `@tanstack/react-query` 5.101.4 | Query 缓存、取消、失效和生命周期适配 |
| 样式 | Sass 1.105.1、tokens、NutUI 主题 | 不默认引入 Tailwind、CSS-in-JS 或浏览器字体包 |
| 请求 | Taro.request、Taro.uploadFile | 独立传输与认证，消费根契约生成类型 |
| 内容 | mp-html 2.5.2 | usingComponents 声明并复制 dist/mp-weixin 原生组件；只渲染 restricted_html_v1，legacy 不公开渲染 |
| 地址区域数据 | @vant/area-data 2.2.0 | 仅使用行政区名称/编码数据用于三级 Picker，不引入 Vant UI；锁定版本，变更需重新准入 |
| 可选状态/校验 | Zustand、Zod | 有跨页状态或必要运行时输入边界才引入，精确版本在对应实施计划与锁文件核验 |
| 逻辑测试 | Vitest 的 node 环境 | 沿用测试策略；平台 UI 用微信工具及真机验证，执行需当前任务明确授权 |
| 预览上传 | miniprogram-ci 2.1.31 | 发布工具独立准入，Node 24、签名和上传链路须单独验证 |
| 环境 | 根 package.json 的 Node 24 基线、pnpm 11.17.0 | 不建立子应用锁文件；后续根基线变化时统一核对 |

本表为精确版本基线，版本升级在工程计划内明确修订，不能由发布标签替代决策。已安装工程所需包并冻结根锁文件；Babel core、runtime、preset-react 固定 7.29.7，babel-plugin-import 1.13.8 用于 NutUI 内部图标按需转换。小程序 tsconfig 显式将 React 类型解析到本应用的 18.3.31，避免传递包拾取 Admin 类型。TypeScript 保持 5.9 系列。

icons-react-taro 发布包未声明 React 运行 peer，不能依赖它从工作区自动找到正确版本。编译配置将 react 及子路径显式定位到小程序 React 18，并从产物 sourcemap 核对单一实例；不使用全仓 React override，不改变 Admin。

Taro 传递 normalize-url 2.0.1 的 query-string 使用限定为 parse/stringify，根 scoped override 指向仓库已有修复版 6.14.1 与 CJS 补丁，避免重新引入 decode-uri-component 0.2.2；依赖策略门禁继续拒绝旧版本。

固定版本 Hook 移除 NutUI 未引用的 CodeSandbox 工具依赖；Taro 浏览器 swiper 传递依赖固定至 12.1.2，微信仍使用原生组件。download 7.1.0 通过精确补丁与 alias 使用已修复的 `@xhmikosr/decompress` 10.2.2，ESM 动态导入及调用失败正常传播。PostCSS、序列化、ZIP、缓存和开发中间件安全覆盖由根锁文件与依赖门禁管理，安全策略遵循 [SECURITY.md](../../SECURITY.md)。不得用早于锁文件变化的开发编译证据宣称已完成平台或生产验证。

根 `pnpm-workspace.yaml` 当前 `minimumReleaseAge: 10080` 为七天。Taro 4.3.0 和 Sass 1.105.1 已超过观察期；所有传递依赖仍需实际检查。依赖解析失败、peer 冲突、安装脚本未准入和线上 Security 失败必须如实传播，不关闭信任策略、忽略冲突或无范围更新 allowBuilds。

安装脚本已逐项读取：Taro CLI 的联网统计插件安装、NutUI/usage-stats 的统计执行禁止；binding、SWC 和 Parcel 的源码构建或联网回退禁止，采用锁定的本机原生预编译包。Taro runner 的 detect-port 选用其声明范围内带 provenance 的 1.6.0。Rollup 3.30.0 为 Taro 的 3.x 维护线安全修复，官方 tag、gitHead 和 npm 签名已核对，精确 trustPolicyExclude 仅适用于该版本；不关闭全仓信任策略。既有 Admin/Web 传递 peer 告警不代表小程序 React 冲突，当前范围不升级这些应用。Security 继续仅在线上执行。

## 3. 初始化与配置

2026-10-13 核验 Taro 核心声明、锁定和安装为稳定版 4.3.0，未引入额外第三方微信 SDK。微信能力通过 Taro 的官方组件/API 适配和后端官方 HTTPS 接口接入；project.config.json 固定核验时最新稳定基础库 3.17.4，实际用户运行版本仍需真机验证。隐私查询及授权要求基础库至少 2.32.3，低版本不能继续认证，公开浏览保留；头像昵称采用 chooseAvatar/nickname。

1. 建立单一全栈实施计划，关联 `BASE-*` 与 `MP-*`，记录接口、身份与验证影响。
2. 从匹配版本的官方 React/TypeScript/Webpack 5 模板提取必要配置，移除演示、H5 目标与无业务用途依赖；保留全部已确认产品能力。
3. 在应用内声明依赖和脚本，从根 pnpm 管理安装与根锁文件；首次安装后复核实际解析和所需构建脚本。
4. 配置 `src/app.tsx`、app.config.ts、主包/分包与原生组件；环境标识、API 和资源 HTTPS 基址显式配置，不猜测环境或回退生产地址。
5. 接入 workspace 状态、TypeScript 公开入口与循环依赖门禁、变更路由和适用 CI。只创建 AGENTS 不表示 ready。

| 目标脚本 | 用途 | 当前状态与授权 |
| --- | --- | --- |
| `pnpm --filter @ckcoral/miniapp dev:weapp` | Taro build --type weapp --watch，输出 dist | 已配置；只做微信开发编译，不启动 HTTP/H5 服务 |
| `pnpm --filter @ckcoral/miniapp typecheck` | tsc --noEmit | 已配置；日常轻量门禁 |
| `pnpm --filter @ckcoral/miniapp lint` | ESLint、Hooks 与边界规则 | 已配置；日常轻量门禁 |
| `pnpm --filter @ckcoral/miniapp build:weapp` | Taro 微信生产产物 | 已配置但未执行；明确点名授权后运行 |
| `pnpm --filter @ckcoral/miniapp test` | Vitest node | 已配置规格与十进制价格逻辑测试；未执行，明确点名授权后运行 |

公开 project.config.json 只放可公开配置与 AppID。project.private.config.json、真实环境文件、上传私钥、输出目录和日志应加入忽略规则。AppID 可公开，AppSecret、session_key、支付密钥与上传私钥不得进入客户端、仓库或产物。

公开 `project.config.json` 已登记实际微信 AppID，以该配置为准；登记不证明主体资格、平台权限、隐私指引、合法域名或发布验收完成。项目配置指向 dist/ 并排除打包 .map 文件。开发 API 与资源源站默认明确为 `http://127.0.0.1:18168`；可用公开 TARO_APP_API_BASE_URL 与 TARO_APP_ASSET_BASE_URL 覆盖，生产必须显式配置 HTTPS 源站。图片仅允许配置资源源站的绝对 URL 或站内路径，不自动信任其他 CDN。

根 dev 保持 Admin 入口，Backend 本机使用 18168，Admin 使用 3001，消费者 Web 为独立应用并使用 3000。小程序真机连接可达且符合微信配置的 HTTPS 服务；手机 localhost 不指向电脑。小程序工程只面向 weapp，不新增 Taro H5 构建来代替独立 Web。

## 4. 代码与依赖边界

- pages/subpackages 负责路由、生命周期与页面组合，只通过 Feature 的 index.ts 消费业务能力。
- 同一 Feature 的 UI、Hook、Query、api/service、domain 就近组织；跨 Feature 不穿透内部文件，不使用 export * 暴露全部实现。
- domain 保持纯 TypeScript，不导入 React、Taro、NutUI、Query 或 I/O。最终价格、库存、资格、佣金与退款由 Backend 决定。
- lib/api.ts、lib/session.ts、lib/cancellation.ts 与 platform 分别负责传输、私有会话、原生请求取消和微信能力；基础设施不反向依赖具体 Feature。不依赖微信必然存在 DOM AbortController，适配 Query 的取消信号并调用 RequestTask.abort。
- Query 内部创建的 AbortController 由 `config/index.ts` 的 Webpack ProvidePlugin 注入 `platform/abort-controller.ts`。平台模块优先保留原生对象，缺失时使用固定 `abort-controller` 3.0.0 的实现入口，传递依赖 `event-target-shim` 5.0.1 由根锁文件固定；禁止改用仅导出原生全局对象的包 browser 入口。此适配覆盖当前 Query 使用的取消状态、事件及监听清理，不改写微信全局对象，不引入 fetch，也不承诺未使用的 AbortSignal.any/timeout 等新 API。修改编译配置后重启 watch；Console 中的全局 typeof 仍可为 undefined，应按页面请求及取消结果验收。
- Admin、小程序不相互导入源码或 DOM 组件；共享只经 packages 公共入口。生成 API 类型使用 import type，禁止复制 DTO、运行 Admin 请求管道或手改生成文件。
- 导入路径、别名、React 类型解析与 ESLint 配置在初始化时明确校验。不得用 any、强制断言或忽略规则掩盖契约不匹配。

## 5. 数据、请求与恢复

| 场景 | 实施要求 |
| --- | --- |
| 响应 | 分别判断网络、HTTP 和业务响应，统一解包业务数据；平台 success 回调不等于业务成功 |
| 查询 | key 包含资源、参数与私有身份范围；服务端状态只保留于 Query，角标从购物车派生 |
| GET 重试 | Query 默认最多重试一次适用的短暂故障；认证、业务拒绝、取消不重试；遵守 Retry-After，不叠加 transport 重试 |
| 写操作 | Mutation 不通用自动重试；幂等恢复使用相同业务 request_id 与内容，追踪 ID 不充当幂等号 |
| 取消 | AbortSignal 对接真实 RequestTask/UploadTask.abort，并解除监听；客户端取消不证明服务端写未执行 |
| 未知结果 | 先按端点确认策略查询；加购目前无幂等 request_id，不能盲目重发；成交与退款处理中不显示成功 |
| 会话 | access 凭据私有内存持有；单飞恢复一次；认证 API 直接使用 transport，避免递归刷新 |
| 身份切换 | 取消私有请求、清理缓存、递增会话代次，拒绝旧响应回填；旧写操作不得以新身份重放 |
| 生命周期 | 初始网络状态与监听适配 onlineManager，前后台适配 focusManager；隐藏页停止无意义轮询，监听注册一次并清理 |
| 上传 | 单独适配 multipart、字符串响应、HTTP 与业务错误、大小和取消；不套用 JSON 请求假设 |

轮询必须有结束条件、时间上限和退出路径；具体时限由支付状态契约与实施计划定义。禁止离线持久化交易 Mutation 并自动恢复执行。服务端金额按十进制字符串展示，不使用前端浮点重新决定优惠、运费或佣金。

公开商品价格只作为浏览参考，SKU 数量、会员资格与地址改变后请求统一报价；公开接口尚未给出完整会员报价时，不自行展示推算的“会员到手价”。订单显示历史快照，订单、履约、售后和资金状态按契约映射，不猜测业务枚举。

## 6. 商品富文本与图片

description 采用受限 HTML，与独立 detail_images 分开。Admin 保留 Tiptap，Backend 新写采用 html5lib 严格校验并规范化，字段和根契约已明确语义。迁移 20261009_01 将旧数据标记 description_version=0，公开 description_format=legacy 且说明为空；新写为 restricted_html_v1。历史工具默认 dry-run，指定 text/html 来源，不实际迁移未知记录。负责人、期限及退役见[ADR 0018](../adr/0018-小程序独立身份会话与内容边界决策.md#历史内容迁移窗口)。

目标标签允许 `p`、`br`、`strong`、`b`、`em`、`i`、`u`、`ul`、`ol`、`li`、`span`、`font`、`h1` 至 `h6`，覆盖现有编辑器的段落、强调、列表、颜色与可粘贴标题。只保留经验证的文字颜色属性，不允许任意 style、事件属性、脚本、iframe、表单、链接跳转或内嵌媒体；商品媒体继续由独立资产图集提供。边界策略在服务端执行，拒绝不支持的新内容并反馈，历史不合规内容采用显式迁移与复核，禁止按字符串猜测版本形成永久双轨。

mp-html 不开启脚本、链接导航、编辑、Markdown 或额外媒体插件。详情页 usingComponents 指向 /components/mp-html/index，copy.patterns 复制包内 dist/mp-weixin，关闭链接复制和锚点。原生组件边界内显式配置文字样式，实际新编译与微信验收未执行。普通文本历史记录必须按已审计来源转换并转义，不直接按 HTML 解释旧字符串。

详情图按后端有序 URL/width/height 显示，等宽、按比例占位、widthFix、下方懒加载、失败可重试和点击预览。可信 HTTPS 基址解析站内资源，绝对 URL 同样受域名准入约束。数量、字节和像素预算以[商品详情图集操作规范](../operations/product-detail-images.md)为准。

## 7. 样式、单位与包体

首页商品使用 `GET /api/v1/products/recommended` 与 `ResponseModelListPublicProductRead`，Query key 为 `catalog/home-recommendations`，一次渲染返回的完整推荐数组，不附带分页参数或触底追加。下述商品分页及窗口限制仅适用于分类列表。首页隐藏时取消请求，恢复时沿用 Query 过期刷新，下拉刷新主动失效；无推荐不回退普通商品。后台推荐读写与排序、公开可见性规则见产品基线和数据库字典。

UI tokens 与业务组件必须遵循[小程序 UI 规范](miniapp-ui-standard.md)。业务 Sass 使用 750 设计宽度；NutUI 源样式按其 375 宽度独立换算，配置 designWidth 函数与 `deviceRatio[375] = 2`，防止控件尺寸减半或应用尺寸翻倍。原生 rpx 不二次换算，JS 动态尺寸使用对应设计宽度的 Taro.pxTransform 或明确 rpx。

当前编译注入 NutUI variables.scss，按组件导入 Button/Popup 与样式，不导入完整主题字体。应用 CSS 变量映射 tokens；统一 Button 默认为 solid 和 square，避免 NutUI 默认 outline/round 偏离设计。已核对产物默认 NutUI 32px 转为 64rpx，应用按钮变量为 88rpx。主包四项 TabBar，详情路由位于 subpackages/catalog；商品每页 20 件，公开评价每页 10 条。分类连续列表由 useInfiniteQuery 管理，maxPages=5，最多常驻 100 条原始商品，前后分页共用窗口；淘汰前页后向上可重取，窗口变更测量可见商品锚点并恢复偏移。query key 包含分类、已提交词与刷新代次，切换条件卸载旧订阅并以 gcTime=0 回收；原生 Tab 隐藏暂停并取消请求，详情返回保留当前会话窗口，不自动重拉改变位置。刷新创建新代次从第 1 页开始；首批不足可滚动高度时受控补载，不对失败页反复自动加载。实际发布包体和设备表现需专项验证。

图标库 3.0.2 默认容器为 HTML `i`，微信端缺少对应 WXML 模板。`app.tsx` 在页面渲染前调用 `configure({ tag: 'view' })`，统一使用原生节点。配置函数从 `dist/es/icons/configure` 以具名方式导入，避免现有图标按需插件将它转换成不存在的默认导出；该子路径类型在 `src/types.d.ts` 中转用包公开的 `configure` 声明，不复制接口或引入全量图标。图标组件继续按需导入。

业务页面使用 `components/Icon.tsx` 的固定图标集合和 `IconName` 类型，不导入整包命名空间或新增自绘功能 SVG。公共组件使用原生 View 包裹 NutUI 图标，以明确 rpx 控制尺寸；子图标填满容器，颜色继承 tokens。公共图标样式仅在 `styles/app.scss` 加载一次；原生按钮和平台控件的内置图形继续由微信处理。

`src/tab-bar.json` 同时驱动原生 TabBar 配置和图片生成。`scripts/design/render-miniapp-tab-icons.mjs` 从已安装且与应用声明一致的 NutUI 包提取四个 SVG，输出 81 × 81 透明 PNG；普通态和选中态只改变清单定义的颜色。生成先全量校验、在系统临时目录备份原图片，再逐文件核对和替换；出错停止，备份路径打印到终端。生成器依赖开发工具 sharp，本次使用 0.35.5，不引入小程序运行依赖，不写入本机绝对运行路径。

```powershell
node scripts/design/render-miniapp-tab-icons.mjs --sharp-root "<提供 sharp 的 node_modules 绝对路径>"
node scripts/design/render-miniapp-tab-icons.mjs --sharp-root "<提供 sharp 的 node_modules 绝对路径>" --check
```

`--check` 只读比对八张生成图片，要求同一 renderer 版本；它是资源辅助核验，不能替代微信编译或真机验收。保留 `src/assets/tab-icons.NOTICE.txt` 的上游来源和许可声明；修改库版本或图标清单后重新生成并检查全部状态。

首页八个一级业务分类（生鲜粮油、餐饮烘焙、家居日化、母婴亲子、宠物生活、名烟名酒、车主服务、生活服务）的彩色图标保留后台分类图片资产来源，不归入 NutUI 功能图标库。矢量源文件与同源导出的 `160×160` 透明 PNG 存放于 `apps/backend/scripts/data/category_icons/`，清单为 `apps/backend/scripts/data/home_categories.v1.json`，由 `scripts/design/render-miniapp-category-icons.mjs` 校验生成；本机开发库通过 `apps/backend/scripts/seed_home_categories.py`（`--check` / `--apply --confirm-database ckcoral_dev`）幂等绑定为后台受控资产。

主题用共享语义变量映射 NutUI 变量，不在业务页面直接写一组全局覆盖。CSS Modules 先验证 Taro 编译与第三方主题边界，无法适用时使用应用/Feature 命名作用域；不默认用浏览器选择器、hover 或 window/document。

主包保留四个 TabBar 页面。详情页位置和业务分包由真实入口与包体测量确定；禁止把分包全部导入全局 index 或 app.tsx。业务列表采用服务端分页、有界缓存和图片尺寸选择；分类名称搜索沿用公开 products 接口，不调用 Admin 搜索，不添加未授权的营销装修、推荐搜索、优惠券或游客购物车。

## 8. 验证与交付

账户安全 Feature 与 account 分包沿用既有栈及内存认证层，恢复记录只保存本人原会话 ID 集合，不保存凭据或自动重放。注销仅只读核对，实际注销关闭，机制与验收边界见[账户安全手册](../operations/miniapp-account-security.md)。

日常只运行适用 typecheck、lint、边界与契约漂移轻量检查。公开接口变化按 Backend 实现、导出根 OpenAPI、generate-api、消费者适配顺序完成。production build、Vitest、pytest、微信自动化、真机与数据库验证仅在当前任务明确点名后执行，不通过 CI、定时任务或上传脚本间接扩大。

工程首次验收应在授权范围核对精确依赖与冻结安装、微信构建产物、NutUI 控件/图标尺寸、mp-html 原生组件、Query 生命周期、主包与分包及 iOS/Android 关键旅程。性能预算和基础库下限由 E0 实测与上线环境定版，不能虚构已支持机型或包体证据。

上传、体验版、提审和生产发布各自留证并分别授权。小程序版本、AppID、环境、完整 Commit SHA、锁文件和契约摘要用于追溯；不能把上传成功记录为上线。收尾只清理本次可确认归属的缓存、产物和进程，不结束 Codex 或浏览器总会话。

## 9. 官方核验入口

- [Taro 编译配置](https://docs.taro.zone/docs/config-detail)
- [Taro 设计稿与单位转换](https://docs.taro.zone/docs/size)
- [Taro 原生组件混用](https://docs.taro.zone/docs/hybrid/)
- [Taro Webpack 5 runner 元数据](https://registry.npmjs.org/@tarojs/webpack5-runner/4.3.0)
- [NutUI React-Taro 固定版本元数据](https://registry.npmjs.org/@nutui/nutui-react-taro/3.0.20)
- [TanStack Query 固定版本元数据](https://registry.npmjs.org/@tanstack/react-query/5.101.4)
- [NutUI 3.0.20 官方 Taro 尺寸与编译配置](https://github.com/jdf2e/nutui-react/blob/v3.0.20/packages/nutui-taro-demo/config/index.js)
- [mp-html 原生组件与 usingComponents 用法](https://github.com/jin-yufeng/mp-html#使用方法)
- [微信小程序登录](https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/login.html)

技术路线、依赖解析与工程配置已落地；开发编译通过不代表微信工具、真机、生产包体、HTML 或渠道验证通过。平台或依赖声明变化时按官方证据更新本标准。
