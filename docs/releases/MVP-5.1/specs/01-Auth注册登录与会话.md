# 01 · Auth：注册登录、Cookie/CSRF 与用户表

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1 |
| 状态 | 技术设计草案 |
| 作者 | 穹顶 |
| 日期 | 2026-09-17 |
| 联评 | **镇岳**已产出：[威胁模型](../reviews/镇岳-注册登录会话威胁模型.md)、[控制要求](./镇岳-Auth控制要求.md)（有条件接受） |

---

## 1. 决策摘要

| 项 | 决议 / 推荐 |
| --- | --- |
| 凭证 | 邮箱 + 密码（唯一邮箱） |
| 会话 | 维持现有 **HttpOnly Cookie `la_session` + CSRF `la_csrf` / `X-CSRF-Token`** |
| 不做 | OAuth、OTP、强制邮箱验证、找回密码、前端 JWT |
| `dev/login` | **废弃**：删除或永久 404/410；**全环境不可用**；测试夹具造 session，不得暴露 HTTP 路由 |
| 存储 | `user_account` → Postgres；会话 → Redis（见 02） |

对齐产品 Q2/Q4；生产 OIDC 基线（baseline 02/03）**本版不落地**，见 ADR-011。

---

## 2. 现状与差距

| 现状 | 差距 |
| --- | --- |
| `POST /auth/dev/login` + 进程内 `UserStore` | 无注册；用户重启丢失；**本版删除/410 该路由** |
| Cookie + CSRF + 可选 Redis 会话 | 本地可静默回退 Memory；需改为默认 Redis 且诚实失败 |
| `POST /auth/logout` 已具备 | 注册/登录正式 API 缺失 |
| 前端仅 `useDevLoginMutation` | 需注册/登录页与 Mutation；**移除**开发登录 UI 与 hooks |

---

## 3. 数据模型（用户）

### 3.1 表 `user_account`（最小）

| 列 | 类型 | 约束 / 说明 |
| --- | --- | --- |
| `id` | `text` PK | 沿用 `usr_…` 前缀生成，与现有 Principal 兼容 |
| `email` | `citext` 或 `text` | **UNIQUE NOT NULL**；存储前规范化（trim + lower） |
| `password_hash` | `text` NOT NULL | 单向哈希；禁止明文 |
| `display_name` | `text` NULL | 可选；默认可派生自邮箱 local-part |
| `status` | `text` NOT NULL | `active` \| `disabled`（预留）；默认 `active` |
| `created_at` / `updated_at` | `timestamptz` | |

> 基线字段 `external_subject`：**本版可空**；未来 IdP 接入时再填。禁止本版假装已接 OIDC。

### 3.2 密码（推荐默认，待镇岳确认）

| 项 | 推荐 |
| --- | --- |
| 算法 | **Argon2id**（优先）；实现库建议 `argon2-cffi` / 等价；备选 bcrypt |
| 强度（产品底线草案） | 长度 ≥ 8；允许常见字符；**不**强制复杂字符集除非镇岳要求 |
| 存储 | 仅哈希；日志禁止密码/哈希全文 |
| 比对 | 常量时间接口；失败统一 `AUTH_INVALID_CREDENTIALS` |

### 3.3 仓储边界

- 新增 `UserRepository`（Port）+ SQLAlchemy/psycopg Adapter；替换进程内 `UserStore` 为默认实现。
- 单测可注入 Memory 实现或事务回滚 fixture。
- 数据权利 `anonymize`：清空 email/display_name，保留行 + status（与 T8.1 语义对齐，细节镇岳确认）。

---

## 4. 会话与 CSRF（沿用并加固）

| 项 | 约定 |
| --- | --- |
| Cookie | `la_session`：`HttpOnly; SameSite=Lax`；`Secure` 随 `APP_ENV`（现有逻辑） |
| CSRF | Double Submit：`la_csrf` 可读 Cookie ↔ 头 `X-CSRF-Token`；状态变更强制 |
| TTL | 沿用 `SESSION_TTL_SECONDS`（默认 3600）；可配置 |
| 登录成功 | **会话固定**：颁发新 `session_id`，旧会话不复用 |
| 登出 | Redis `revoke` + 清 Cookie（已有） |
| 限流 | 沿用登录限流器；**扩展覆盖** `/auth/login` 与 `/auth/register`（IP + email 维度） |
| SSE | 与 REST 同一 Cookie 主体；禁止 query 长期 token（沿用） |

### 4.1 Redis 会话策略（本地默认）

见 [02 §4](./02-持久化最小集合与DB-Redis.md)：`APP_ENV=local`（及 Compose）**要求** `REDIS_URL`；连接失败不得永久静默 Memory。

---

## 5. API 行为（摘要；契约细节见 05）

| 方法 | 路径 | 鉴权 | 说明 |
| --- | --- | --- | --- |
| POST | `/auth/register` | 无；**免 CSRF**（无会话） | 创建用户；**不自动登录**或自动登录二选一见 §5.1 |
| POST | `/auth/login` | 无；免 CSRF | 校验凭证；设 Cookie |
| POST | `/auth/logout` | 需登录 + CSRF | 既有 |
| ~~POST `/auth/dev/login`~~ | — | **废弃**：不挂载或永久 **404/410**；**任意 `APP_ENV` 均不可用** |
| GET | `/me` | 需登录 | 既有；从 PG 读用户 |

### 5.1 注册后是否自动登录（推荐）

**定稿倾向：注册成功后自动建立会话并返回 `MeResponse`（与 login 同形）**。流光 UG-01、镇岳会话固定要求均兼容；实现按此路径，OpenAPI 只保留自动登录一种。

### 5.2 错误码（新增/明确）

| code | HTTP | 场景 |
| --- | --- | --- |
| `EMAIL_ALREADY_REGISTERED` | 409 | 邮箱已存在 |
| `INVALID_CREDENTIALS` | 401 | 登录失败（邮箱或密码错误；**不区分**；对齐镇岳） |
| `VALIDATION_ERROR` | 400 | 邮箱格式/密码过短等 |
| `RATE_LIMITED` | 429 | 限流 |
| `ACCOUNT_DISABLED` | 403 | status≠active（预留） |

前端 i18n 必须覆盖上述 code（中英）。

---

## 6. CSRF 豁免清单更新

**移除** `/auth/dev/login` 豁免（路由已废弃）。本版公开 Auth 豁免仅：

- `/auth/register`
- `/auth/login`

其余变更类 API 仍强制 CSRF。

---

## 7. 前端流程约束（给流光/织梦）

1. 独立 `/login`、`/register`（或等价路由；受 Q10 locale 前缀影响）。
2. 表单状态：校验 / 加载 / 失败（按 `error.code`）/ 成功跳转个人中心。
3. 主导航与受保护页：未登录引导正式登录/注册；**禁止**任何「开发登录」入口或文案。
4. Mutation：`useRegisterMutation` / `useLoginMutation` / 既有 logout；删除 `useDevLoginMutation` 及页面调用；禁止页面直接 `fetch`。

---

## 8. 与镇岳结论对齐（已关闭 / 残余）

| 项 | 状态 |
| --- | --- |
| Argon2id 首选；≥8 ≤128 | **已确认**（MUST） |
| `dev/login` | **产品已否决保留**（2026-09-17）；全环境废弃；残余风险转「测试夹具权限」 |
| 登录失败统一码、限流覆盖 register/login | **已确认** |
| 注册自动登录 + 新 session id | **采纳**（流光+本规格） |
| Argon2 精确 memory/time 参数 | 实现选库默认或镇岳补一页参数表 |
| 年龄自我声明勾选 | 非法务阈值；文案提示即可（非阻断） |

---

## 9. 验证

- 契约/单测：注册唯一性、登录成功 Cookie、错误凭证、限流、logout 吊销、重启 API 后用户仍可登录；**禁止**依赖 `dev/login`；允许测试夹具直接造 session。
- 手工：Compose 起 PG/Redis → register → restart api → login → `/me`。
- 未执行：生产 IdP、OTP、渗透全套（非本版）。
