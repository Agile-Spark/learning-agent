# 灵枢 · T-AI-1 Gateway 骨架与 DI 接线（玄武 T-BE-5）

| 项目 | 内容 |
| --- | --- |
| 状态 | 已落地骨架（W1） |
| 日期 | 2026-09-17 |
| 依赖 | [03-LLM真实适配与Fake开关](./03-LLM真实适配与Fake开关.md)、[灵枢规格](./灵枢-MVP-5.1-真实LLM接入与Mock退役规格.md) |

---

## 1. 本任务已交付

| 资产 | 路径 |
| --- | --- |
| OpenAI 兼容适配器 | `backend/app/adapters/llm/openai_compatible.py` |
| 工厂 | `backend/app/adapters/llm/factory.py` → `get_model_gateway()` |
| Prompt / policy 版本 | `backend/app/adapters/llm/prompt_registry.py` |
| DI 辅助 | `backend/app/adapters/llm/wiring.py` |
| Settings env | `backend/app/core/config.py`（`MODEL_*`） |
| 错误码 | `MODEL_CONFIG_MISSING` / `MODEL_BUDGET_EXCEEDED`（`main.py` + OpenAPI） |
| Fake 扩 `profile_chat` | `fake_model.py` |
| 单测 | `backend/tests/test_model_gateway_t_ai1.py` |

**默认**：本地 / `APP_ENV≠test` 未设 MODE → `live`；`APP_ENV=test` / CI → `fake`。  
**禁止**：`live` 缺钥静默回退 Fake；调用时 `503 MODEL_CONFIG_MISSING`。

---

## 2. 切真路径清单

| 调用点 | T-AI-1 | T-BE-5 待装配 |
| --- | --- | --- |
| `get_model_gateway()` | ✅ | 注入 Profile / Orchestrator |
| `ClassroomGraphOrchestrator` | ✅ 默认取 factory；`reset_*_for_tests` 仍 Fake | 课堂 service 的 `model_policy_ref` 改 `teaching_policy_ref(...)` |
| `ProfileService.append_chat_turn` | ✅ `build_profile_chat_request` | **替换**内联 `[mock]`；事务外 `gateway.complete` |
| Judge / 沙箱 / 诊断题库 | 本版不切真 | 保持 Fake / mock |
| API「Fake model」文案 | — | 改为 Gateway MODE 描述 |
| OpenAPI / i18n 错误映射 | 码已入 enum | 织梦 zh/en；契约 diff |

---

## 3. 玄武接线点（代码）

```text
ProfileService.append_chat_turn
  → wiring.build_profile_chat_request(...)
  → get_model_gateway().complete(req)   # 事务外
  → 写 ProfileStore；policy_ref 用返回 / request 上的 live|fake

ClassroomService turn
  → decide: model_policy_ref = teaching_policy_ref("teaching_decision")
  → reply:  model_policy_ref = teaching_policy_ref("teaching_reply")
  → orchestrator 已默认 get_model_gateway()（勿再硬编码 FakeModelGateway()）

单测 / CI
  → MODEL_GATEWAY_MODE=fake（conftest + workflow 已设）
  → reset_graph_orchestrator_for_tests() / reset_model_gateway_for_tests(Fake...)
```

常量索引：`app.adapters.llm.wiring.WIRING_POINTS`。

---

## 4. 验收信号（装配后）

1. `MODE=live` + 有效密钥：画像 / 课堂非 Fake 固定稿；`*_v0_live`。
2. `MODE=live` 缺钥：`MODEL_CONFIG_MISSING`，无假绿。
3. `MODE=fake`：既有 pytest 绿；`profile_chat` Fake 可用。

---

## 5. 交接

| 项 | 内容 |
| --- | --- |
| 下一角色 | **玄武 T-BE-5** |
| 下一步 | 装配 Profile + 课堂 policy_ref / 去掉 mock 文案；导出 OpenAPI 若需同步描述 |
