# 变更日志

本文件记录 `ckcoral` 项目已交付的能力与治理变化。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]

### Added

- 建立 `ckcoral` 独立全栈商城仓库基线（Backend、Admin、Miniapp、Consumer Web 与共享包 `@ckcoral/*`）。
- 绑定新远端仓库 `https://github.com/jinmozhe/ckcoral.git`，保留基础质量门禁（Governance、Backend、Frontend、Full Validation、Security）。

### Changed

- 全仓包名、认证 Cookie、JWT 签发与受众、前端标识与文档规则统一为 `ckcoral`。
- 重置 `plans/INDEX.md` 与 `PROJECT_INDEX.md` 为 `ckcoral` 独立项目起点。

### Removed

- 清理旧项目的外部镜像构建、发布与部署流水线、脚本及对应运维手册，切断与历史外部仓库的一切关联。
- 清空原项目遗留历史计划、旧参考分析文档及小程序旧 AppID 配置。
