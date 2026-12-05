---
id: B_20261203_0351_desktop-auth-session-order
title: WorkPal 桌面认证会话的刷新与退出顺序
type: B
author: caoshouling
author_email: 1046757614@qq.com
modules:
  - jiuwenswarm/genesis_auth
  - jiuwenswarm/genesis_models
  - jiuwenswarm/channels/web/frontend/src/genesis
files:
  - jiuwenswarm/genesis_auth/oidc.py
  - jiuwenswarm/genesis_auth/store.py
  - jiuwenswarm/genesis_models/catalog.py
  - jiuwenswarm/genesis_models/proxy.py
  - jiuwenswarm/channels/web/frontend/src/genesis/auth/useGenesisAuthStore.ts
  - jiuwenswarm/channels/web/frontend/src/genesis/models/useGenesisModelsStore.ts
designs: []
design_note: 经确认的现有桌面 OIDC 会话链路修复，沿用本仓 WorkPal 与 Platform 能力接入设计的桌面认证边界。
---

# WorkPal 桌面认证会话的刷新与退出顺序

WorkPal 使用系统浏览器完成 OIDC 授权码与 PKCE 流程。机器级会话由 WorkPal 后端持有，供获权的企业模型等远程能力使用。原生客户端的离线刷新授权由 Auth 管理，桌面后台刷新与网页单点登录的活动期限分别计算。

桌面宿主和本地开发桥可能访问同一份凭据。原本仅刷新使用跨进程锁，锁失败仍继续执行，登录回调和退出分别写入和删除文件。退出还能把迟到的界面响应误当作最新状态。刷新遇到未识别错误时也可能清理本地凭据。

- 登录提交、轮换和退出在同一把文件锁下执行。登录开始记录本机登录代次，退出和新登录成功提交时推进代次。迟到的登录回调会在落盘前复核代次。
- 本地退出先删除会话，再尽力撤销刚读出的最新 Refresh Token。明确的 OAuth `invalid_grant` 使本地会话失效，服务故障和客户端配置错误保留本机登录记录。
- 企业模型的认证重试绑定发起时的本机登录。登录切换或退出后，先前请求的迟到响应不能把界面登录或模型目录改回旧状态。

回归验证覆盖 Windows 上的文件锁、跨 WorkPal 实例刷新与退出、模型请求重试、故障分类，以及前端退出后的迟到响应。Auth 和 Platform 的网络交互由测试替身提供。真机系统浏览器、网络中断时 Auth 已完成轮换但本机未收到响应，以及 macOS/Linux 文件锁行为留待相应环境验证。
