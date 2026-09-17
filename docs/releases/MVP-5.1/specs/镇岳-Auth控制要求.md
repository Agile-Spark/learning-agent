# 镇岳 · MVP-5.1 Auth 控制要求（实现摘要）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 1.1 |
| 文档状态 | 安全向规格（过程件）；权威论述见 [reviews/镇岳-注册登录会话威胁模型.md](../reviews/镇岳-注册登录会话威胁模型.md) |
| 作者 | 镇岳 |
| 日期 | 2026-09-17 |
| 勘误 | **1.1**：产品否决保留 `dev/login`；全环境废弃（见威胁模型勘误） |
| 受众 | 穹顶（契约）、玄武（实现）、明镜（验收） |

> 本文件是评审结论的**可勾选硬约束摘要**。冲突时以威胁模型正文为准。  
> **范围**：本地 + Compose；非公开灰度；**不等于**生产 IdP 签字。

---

## 1. 已同意方案（不可用「安全」名义推翻，除非标红新阻断）

- 仅邮箱 + 密码注册/登录（无 OAuth / OTP / 强制邮箱验证）
- HttpOnly Cookie 会话 + CSRF Double Submit（无前端 JWT / localStorage token）
- 用户 → Postgres；会话 → Redis
- **`dev/login` 废弃**（产品 2026-09-17）：全环境不可用
- 结论：**有条件接受**（条件 = 下列 MUST）

---

## 2. MUST（阻断收口）

### 密码

- 单向哈希落库：**Argon2id**（首选）；或 bcrypt cost ≥ 12（须注明）
- 最小长度 ≥ 8；最大长度 ≤ 128
- 禁止明文、可逆、日志/错误回显密码或哈希

### 会话

- Cookie：`la_session` HttpOnly + SameSite=Lax；Secure 按 env
- CSRF：`la_csrf` + 头 `X-CSRF-Token`；写方法强制；**register / login** 豁免（**无** `dev/login`）
- TTL 默认 3600s
- 注册/登录成功：**新 session id**（防固定）；不得复用预植 Cookie
- logout：Redis revoke + 清 Cookie → 随后 401
- 鉴权主体仅来自会话 Cookie；禁止 query token

### 滥用与枚举

- login / register 限流；默认对齐 `AUTH_LOGIN_RATE_LIMIT=20` / `WINDOW=60`；超限 429
- 登录失败统一码（如 `INVALID_CREDENTIALS`），不区分「无用户 / 错密码」
- 注册重复邮箱：本版允许明确错误码

### 存储诚实性

- 本地默认路径会话必须 Redis；ready/health 诚实；禁止「声称接通」下静默永久内存且假绿
- 用户必须 PG；进程重启可登录

### `dev/login`（产品已否决保留）

- **MUST**：删除路由或永久 **404/410**；**任意 `APP_ENV` 均不可用**
- **禁止**「仅非生产可用」或 `AUTH_DEV_LOGIN_ENABLED` 再打开 HTTP 入口
- 测试：契约/单测走 register+login；允许**测试夹具**直接造 session（进程内），夹具**不得**挂公开 HTTP
- 残余风险重心：**测试夹具权限与误暴露**（非生产 fail-fast 门禁已不适用）

### 日志

- scrub：password、cookie、authorization、token、密钥

---

## 3. SHOULD（强烈建议，本版尽量关闭）

- 登录成功 `revoke_for_user`（Redis 实现补齐；Memory 已有）
- 结构化审计：`register` / `login_success` / `login_failed` / `logout`（**无** `dev_login`）
- 登录未知邮箱哑元 verify（时序）
- 限流：无可信代理时慎用 XFF

---

## 4. MUST NOT（本版）

- 前端 localStorage / 会话 JWT 作为主方案
- 任何环境启用可用的 `dev/login` HTTP 路径
- 将本版密码目录宣传为「生产认证就绪」或用于公开灰度
- CSRF 仅依赖 SameSite、无 Double Submit

---

## 5. 验收指针

完整检查表见威胁模型 **§5**（AC-01 … AC-14 等；AC-09 已改为全环境不可用）。

---

## 6. 残余（有条件接受）

无邮箱验证、无 RLS、进程内限流、XSS↔CSRF、非 OIDC、测试夹具误用 —— 详见威胁模型 §6。  
**公开灰度 / 生产 IdP：仍否决。**
