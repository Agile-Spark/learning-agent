# 05 · API 契约增量要点

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.1 |
| 状态 | 技术设计草案 |
| 作者 | 穹顶 |
| 日期 | 2026-09-17 |
| 权威导出 | 实现后更新 `backend/openapi/openapi.yaml`（`uv run python scripts/export_openapi.py`） |

---

## 1. 原则

- 前缀仍 `/api/v1`；错误体形状不变。
- **Q6 定稿**：`error.message` **不**做双语权威；客户端以 `error.code` + i18n 为准。
- 变更类请求继续 `Idempotency-Key`（register/login **可不要求**幂等键；若重放注册返回 409）。
- Cookie 会话不变；新增公开 Auth 路由免 CSRF。

---

## 2. 新增 / 变更端点

### 2.1 `POST /auth/register`

**Request**

```json
{
  "email": "user@example.com",
  "password": "********",
  "display_name": "可选"
}
```

**Response 201**（若采纳自动登录）：与 `MeResponse` 同形，并 `Set-Cookie`。  
**定稿**：201 + `MeResponse` + Set-Cookie（自动登录）；OpenAPI 只保留此一种。

**Errors**：`VALIDATION_ERROR` 400、`EMAIL_ALREADY_REGISTERED` 409、`RATE_LIMITED` 429。

### 2.2 `POST /auth/login`

**Request**

```json
{
  "email": "user@example.com",
  "password": "********"
}
```

**Response 200**：`MeResponse` + 会话 Cookie + CSRF Cookie。  
**Errors**：`INVALID_CREDENTIALS` 401、`VALIDATION_ERROR` 400、`RATE_LIMITED` 429、`ACCOUNT_DISABLED` 403。

### 2.3 既有

| 路径 | 变更 |
| --- | --- |
| `POST /auth/logout` | 无行为变更；继续需 CSRF |
| `POST /auth/dev/login` | **废弃**：删除路由或永久 **404/410**；**任意 `APP_ENV` 均不可用**；OpenAPI 标注 deprecated/removed；**禁止**「仅非生产可用」 |
| `GET /me` | 数据源改为 PG；schema 可增加 `email` 已有字段稳定性 |

### 2.4 Health

`GET /health/ready`：

```json
{
  "status": "ok | not_ready",
  "checks": {
    "config": "ok",
    "database": "ok | fail",
    "redis": "ok | fail",
    "model_gateway": "ok | skipped | fail"
  }
}
```

- `model_gateway`：`fake` 可为 `skipped`/`ok`；**ready 不强制探测外网 LLM**（对齐灵枢懒失败）；`live` 缺密钥时 ready 仍可 `ok`，业务调用再失败。

---

## 3. 错误码增量

| code | HTTP | 说明 |
| --- | --- | --- |
| `EMAIL_ALREADY_REGISTERED` | 409 | 注册冲突 |
| `INVALID_CREDENTIALS` | 401 | 登录失败（对齐镇岳） |
| `ACCOUNT_DISABLED` | 403 | 预留 |
| `MODEL_NOT_CONFIGURED` | 503 | `live` 模式缺密钥 |
| `CSRF_FAILED` | 403 | 既有 |
| `RATE_LIMITED` | 429 | 扩展至 register/login |

前端 `messages/*.json` 必须收录。

---

## 4. Me / Profile 响应

- 无强制破坏性字段删除。
- 画像 Chat 响应中 `model.model_policy_ref`：`live` 模式下不得再固定为 `profile_chat_v0_mock`（测试 fake 除外）。
- OpenAPI 示例与描述更新「mock 默认」措辞。

---

## 5. 兼容性

| 客户端 | 影响 |
| --- | --- |
| 依赖 `dev/login` 的前端 / 测试 | **必须**改走 register+login；前端移除开发登录；测试夹具造 session，不得调用对外 `dev/login` |
| 已有 Cookie 客户端 | 兼容 |
| 契约测试 | 增补 register/login；**删除或改为断言 404/410** 的 `dev/login` 用例 |

---

## 6. 前端 Zod

- 新增 `registerRequestSchema` / `loginRequestSchema`。
- `Me` schema 复用。
- 错误映射表扩展。
