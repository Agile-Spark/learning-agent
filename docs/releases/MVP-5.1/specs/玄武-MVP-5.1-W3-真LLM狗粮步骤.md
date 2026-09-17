# 玄武 · MVP-5.1 W3 真 LLM 狗粮步骤

| 项目 | 内容 |
| --- | --- |
| 状态 | 已交付（缺钥路径自动化；有 key 人工） |
| 日期 | 2026-09-17 |
| 对齐 | [灵枢规格](./灵枢-MVP-5.1-真实LLM接入与Mock退役规格.md) §4.2；[T-AI-1](./灵枢-T-AI-1-Gateway骨架与DI接线.md) |

---

## 1. 本轮已验证（无真实 API Key）

| ID | 路径 | 做法 | 结果 |
| --- | --- | --- | --- |
| DF-05 | live 缺钥 | pytest：`test_profile_chat_http_live_missing_config_returns_503` + Gateway unit | **503 `MODEL_CONFIG_MISSING`**；`details.gateway_mode=live`；`surface=profile_chat`；**无**静默 Fake/`[mock]` |
| 单元 | live 空配置 / 占位 key | `test_live_missing_config_*` / `test_live_never_falls_back_to_fake_*` | 同码；课堂 role → `surface=classroom` |
| 回归 | `MODE=fake` | `bash .cursor/hooks/backend-quality.sh` | Fake 路径全绿 |

**未执行（需开发者自备 key，不进仓库）**：DF-01 / DF-03 / DF-04 真供应商往返。

---

## 2. 有 key 时狗粮（人工，约 10–15 分钟）

### 2.1 环境

仓库根 `.env`（**勿提交**）：

```bash
MODEL_GATEWAY_MODE=live
MODEL_PROVIDER=openai_compatible
MODEL_BASE_URL=https://api.openai.com/v1   # 或兼容网关
MODEL_API_KEY=sk-...                       # 真实密钥，仅本地
MODEL_NAME=gpt-4o-mini                     # 按供应商填写
# 可选：MODEL_NAME_PROFILE_CHAT / MODEL_NAME_TEACHING_DECISION / MODEL_NAME_TEACHING_REPLY
```

依赖：`docker compose up -d postgres redis`；`uv run alembic upgrade head`；`uv run uvicorn app.main:app --host 127.0.0.1 --port 3001`。

Judge / 沙箱保持 Fake/mock（本版不切真）。

### 2.2 剧本勾选

| ID | 面 | 步骤 | 期望 |
| --- | --- | --- | --- |
| DF-01 | 画像 | 注册/登录 → 选角色 → `POST /me/profile/chat/turns` 聊技术栈 | 200；文案**无** `[mock]`；`model.model_policy_ref=profile_chat_v0_live` |
| DF-02 | 画像 | 未选角色 Chat | 422 `ROLE_REQUIRED` |
| DF-03 | 课堂 | 确认目标 → 建线程 → `POST .../turns` 一问 | 200；decide/reply 非常量 Fake 稿；policy 含 `*_v0_live` |
| DF-04 | 课堂 | 提交可触发 checking 的回答（含 `rule_eval` 或 Dial 夹具） | Dial/能做规则仍生效；回复尊重 committed decision |
| DF-05 | 失败 | 清空 `MODEL_API_KEY` 重启 API，再转画像或课堂 | **503 `MODEL_CONFIG_MISSING`**；非 200 mock |

### 2.3 curl 提示（画像 DF-01 / DF-05）

先拿会话 Cookie + CSRF（注册/登录后从浏览器或 `Set-Cookie`）：

```bash
# 选角色
curl -sS -X PUT "http://127.0.0.1:3001/api/v1/me/profile/role" \
  -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" \
  -b "la_session=$SID; la_csrf=$CSRF" \
  -d '{"preset":"backend_developer"}'

# Chat turn
curl -sS -X POST "http://127.0.0.1:3001/api/v1/me/profile/chat/turns" \
  -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" \
  -b "la_session=$SID; la_csrf=$CSRF" \
  -d '{"message":"I use Python and FastAPI daily."}'
```

成功时检查 JSON：`assistant_message`、`model.model_policy_ref`。  
拔 key 后同请求应返回：

```json
{"error":{"code":"MODEL_CONFIG_MISSING","message":"...","details":{"missing_fields":["MODEL_API_KEY",...],"gateway_mode":"live","surface":"profile_chat","role":"profile_chat"}}}
```

---

## 3. 装配核对（T-BE-5）

| 调用点 | 状态 |
| --- | --- |
| `get_model_gateway()` | live → `OpenAICompatibleModelGateway`；缺钥懒失败 |
| `ProfileService.append_chat_turn` | `build_profile_chat_request` + `resolve_gateway().complete` |
| `ClassroomGraphOrchestrator` | 默认 factory；课堂 `teaching_policy_ref(...)` |
| Judge / 沙箱 | 未切真 |

---

## 4. 交接

| 项 | 内容 |
| --- | --- |
| 下一角色 | **明镜**（勾 hook + 可选复测 DF-05 自动化用例） |
| 有 key 演示 | 开发者按 §2 自跑 DF-01..04；结果记笔记即可，不进 CI |
