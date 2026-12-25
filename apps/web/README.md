# apps/web 消费者商城

标准自营电商消费者网站，与微信小程序共用 Backend 商品、账户、订单和权益服务，不包含商家及物业。采用 Next.js App Router、React、TanStack Query 和同源 BFF。

## 运行

按 `.env.example` 配置本地 `.env.local`，从仓库根目录执行：

```powershell
pnpm --filter @ckcoral/web dev
```

Web 使用 `127.0.0.1:3000`，Backend 使用 18168，Admin 使用 3001。渠道开关和服务端密钥只在 Backend 配置。真实环境文件不得提交。

## 身份与功能

腾讯云短信验证码登录使用独立 HttpOnly Cookie 与 CSRF；微信 Native 扫码和 H5 支付复用后端支付领域。旧密码登录、注册和改密保持退役，凭据不得进入浏览器可读持久存储。

已有商品、购物车、地址、报价下单、订单支付、售后收货评价、资料头像、会话、权益流水、推荐绑定、帮助和运营内容源码。价格与交易结果由 Backend 决定，写结果未知时查询原请求，不自动重复交易。

## 验证与部署边界

默认运行 `pnpm --filter @ckcoral/web typecheck` 和 `pnpm --filter @ckcoral/web lint`。构建、Vitest、浏览器及真实短信资金验证需当前任务明确授权；静态通过不代表业务动态验收完成。

现有生产 Compose 和镜像编排仅包含 Backend/Admin，Web 尚未部署。详细配置、迁移、渠道准备及恢复步骤见[消费者 Web 手册](../../docs/operations/consumer-web.md)，当前阶段状态见[项目索引](../../PROJECT_INDEX.md)。
