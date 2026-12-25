# 消费者 Web 项目规则

## 1. 范围

- 本文件适用于 `apps/web/**`，并继承仓库根 `AGENTS.md`。
- 本应用为标准自营电商消费者网站，与微信小程序共用 Backend 业务和生成契约；不包含商家或物业。
- 沿用 Next.js App Router、React、TanStack Query、现有样式 tokens 和 lucide-react。管理后台继续独立使用 Ant Design。

## 2. 身份、请求与状态

- 手机号验证码登录使用腾讯云短信；网页支付采用微信 Native/H5。客户端不持有渠道密钥，不伪造渠道成功。
- 浏览器凭据使用 HttpOnly Cookie，不能写入 localStorage、Zustand 或 URL。写请求校验 Origin、CSRF，BFF 明确列出允许的业务路由，不转发管理员接口或任意目标。
- Feature 只消费生成类型和解包后的业务数据；请求通过 `src/lib/api/http.ts`，服务端数据由 Query 管理。价格、库存、订单及支付最终状态由 Backend 决定。
- 加载、无数据、失败、未登录、无权限及写结果未知必须分别表达，不以静默回退掩盖业务失败。

## 3. 运行与验证

- Web 本地端口为 3000，Admin 3001，Backend 18168。服务仅在需要时启动，验证用途服务结束后按根规则核对归属并清理。
- 默认轻量门禁为 typecheck、lint 及受影响治理检查。生产构建、Vitest、Playwright、浏览器自动化和真实短信资金验证须当前任务明确点名授权。
- 发布、部署、数据库升级和 Git 操作继续分别授权。静态检查通过不能表述为真实业务或渠道验收通过。
