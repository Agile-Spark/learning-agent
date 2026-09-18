# 01 · API 契约与数据模型增量

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 0.2 |
| 状态 | **实现契约（A1–A7 已收口）** |
| 作者 | 穹顶 |
| 日期 | 2026-09-17 |
| 权威导出 | 实现后 `uv run python scripts/export_openapi.py` → `backend/openapi/openapi.yaml` |
| 关联 | [00-总体方案](./00-总体方案与边界.md) · [A1–A7 收口](./穹顶-MVP-5.2-A1-A7收口.md) · [灵枢 Agent](./灵枢-MVP-5.2-N01-N02-Agent规格.md) |

> 原则：前缀 `/api/v1`；错误体形状不变；写操作继续 `Idempotency-Key` + CSRF（Cookie 会话）；跨用户 **404**。

---

## 1. 数据模型变更

### 1.1 无强制新表（本轮）

| 实体 | 变更 | 说明 |
| --- | --- | --- |
| `classroom_thread` | **无列变更** | 继续权威 `phase` / `current_node_id` / `checkpoint_ref` |
| `learning_event` | **无表结构变更**；payload 约定扩展 | assistant 事件可带 `context_meta` 摘要（可选） |
| `learner_profile` | **逻辑字段**扩展（可落在既有 JSON 列） | 见 §1.2；优先避免新迁移，除非 JSON 无法满足幂等/查询 |
| `learning_goal` | **无列变更** | 进度由 thread + `plan_json.path` 投影 |
| `node_mastery` 等 | **不动** | N-04 防火墙 |

### 1.2 画像草稿（N-02）· **A5 拍板**

**持久化位置（锁定）**：仅 `learner_profile.profile_json.pending_profile_draft`；**本轮无新表、无新列迁移**。  
（灵枢文中 `pending_suggested_updates` 视为同义建议名；实现与 OpenAPI **统一用** `pending_profile_draft`。）

```json
{
  "pending_profile_draft": {
    "source_turn_id": "pturn_...",
    "updated_at": "ISO-8601",
    "suggested_profile_updates": {
      "tech_basics": {},
      "preferences": {},
      "socratic_dial_base": null,
      "notes": "短摘要，可供 UI 旁注",
      "confidence": null,
      "schema_version": "SuggestedProfileUpdatesV1"
    },
    "has_structure": true
  },
  "last_confirmed_at": null
}
```

| 规则 | 口径 |
| --- | --- |
| Chat 产出结构 | 写入/覆盖 `pending_profile_draft`；**确认前**不改变「定稿」产品语义；草稿写入**不**单独定义「定稿 version」 |
| 静默写（产品 A1） | 继续可改 `tech_basics` / `preferences` 并升 `profile_version`（现状保留） |
| Confirm | 合并草稿非空字段 → 权威列 + `profile_json`；`profile_version += 1`；清空或归档 pending |
| 无结构 | `has_structure=false` 或不存在 pending → CTA 禁用；confirm → `422 NO_STRUCTURED_DRAFT` |

> 字段校验细则见灵枢 `SuggestedProfileUpdatesV1`；上表为系统契约下限。

### 1.3 进度投影 DTO（N-04 · 共享）

```json
{
  "current_node_id": "sk_...",
  "current_node_title": "可选标题",
  "phase": "TEACHING",
  "completed_count": 0,
  "total_count": 5,
  "projection": "path_index_v1"
}
```

**算法 `path_index_v1`：**

1. `nodes = plan_json.path.nodes`（有序）；`total_count = path.node_count`（与 len 一致性校验失败时以 nodes 长度为分母并打日志）。  
2. 若 `phase == COMPLETED`：`completed_count = total_count`。  
3. 否则若 `current_node_id` 在列表中：`completed_count = index`（**不含**当前节点）。  
4. 否则：`completed_count = 0`（未知节点诚实降级）。  
5. **禁止**读取掌握投影。

无 thread（目标尚未进课堂）：Goal 侧可返回 `learning_progress: null` 或零值 + 明确「尚未开始」由 FE i18n 处理（推荐 `null`）。

---

## 2. API 变更明细

### 2.1 N-01 · Turn 响应扩展（**A1 / A2 / A3 拍板**）

**既有**：`POST /classroom/threads/{thread_id}/turns`

**A1 · 下发形态（锁定）**

> **【收口勘误 · 2026-09-18】** 实现与契约权威为 **`backend/openapi/openapi.yaml` → `ContextMetaPayload`**（及前端 Zod）。下表「草案名」仅保留对照；**产品/联调以 OpenAPI 列为准**。详见 [../ERRATA.md](../ERRATA.md)。

| UI | OpenAPI / 实现（权威） | 过程草案名（作废对照） | 规则 |
| --- | --- | --- | --- |
| **B2** | `context_meta.context_used`（`boolean`） | 曾写 `recent_turns_applied` | `true` ⟺ 最终入模近期 turns ≥ 1 且未被 Gateway slim 剥掉 |
| **B2/B4 计数** | `context_meta.recent_turns_injected`（`int`） | 曾写 `recent_turns_count` | 注入条数 |
| **B3** | `context_meta.reference_preview[]` | 曾写独立 `citation_summary` + preview | 非空才渲染折叠引用；每条 `text_preview` ≤~80；禁止空壳 |
| **B4** | 顶层 `debug_context` | 同左 | **仅** DEV/local 非 null；正式包必须 `null`，禁止进正式 DOM |

> 灵枢早期草案曾用嵌套 `context_used.*` 对象；**落地为扁平 `ContextMetaPayload`**，其中布尔字段亦名 `context_used`（与草案对象名撞车，以 OpenAPI 为准）。

**Response 增量**：

```json
{
  "assistant_message": "...",
  "phase": "TEACHING",
  "decision": { "...": "..." },
  "checkpoint_ref": "...",
  "request_id": "req_...",
  "turn_id": "turn_...",
  "thread_id": "thr_...",
  "current_node_id": "sk_...",
  "course_version_id": "cv_...",
  "context_meta": {
    "context_used": true,
    "recent_turns_injected": 3,
    "truncated": false,
    "current_message_included": true,
    "reference_preview": [
      { "role": "user", "text_preview": "最多 ~80 字" },
      { "role": "assistant", "text_preview": "..." }
    ],
    "degraded": false,
    "degrade_reason": null
  },
  "debug_context": null
}
```

`debug_context`（DEV 示例，正式恒 `null`）：

```json
{
  "prompt_ref": { "id": "teaching_reply", "version": "0.3.0" },
  "model_policy_ref": "teaching_reply_v0_fake",
  "recent_turns_injected": 3,
  "truncated": false,
  "assembly_chars": 12000,
  "gateway_slimmed_turns": false
}
```

**SSE**：`assistant_message` 事件 `data` **可选**镜像同形 `context_meta`（便于纯 SSE 路径）；**权威以 Turn REST 响应为准**。前端禁止仅因气泡列表有历史就显示 B2。

**A2 · 装配职责（锁定）**

| 组件 | 职责 |
| --- | --- |
| `ClassroomService`（+ 可选 domain 纯函数） | 读 `learning_event`、配对 ≤6 轮、单条截断、**≤24k** 体积截断、计算 `context_meta` / `debug_context`、填 `ReplyRequest` |
| `ClassroomGraphOrchestrator.reply` | 将 `user_message` / `recent_turns_truncated` 写入 Gateway `context`；**不**读 Store / DB |
| 独立 `ContextAssembler` 类 | **本轮不强制**；纯函数抽出即可 |

**A3 · 24k vs Gateway 48k（锁定）**

1. 课堂 reply 装配层目标：序列化相关 partitions ≤ **24 000** 字符；超限从更早 turn 丢弃；**永不丢** `untrusted_user` / `committed_decision` / `trusted_curriculum`。  
2. Gateway 全局 **48k slim** 仍为安全网；本轮**不改** Gateway 白名单。  
3. **`context_used`** **必须**按**最终送入 Gateway 的 partitions** 判定；若 slim 剥掉 turns，服务端须标 `false`（可设 `degraded=true` / `degrade_reason=gateway_slim`），**禁止**按截断前状态预标 `true`。  
4. 实现上优先保证 24k 内完成，使 slim 实际不触发。

**装配失败**：仅历史失败 → 仍 reply，`context_used=false`，`degraded=true`；本轮消息空 → 400，不调模型。

**Port**：`ReplyRequest` 增加 `user_message: str`、`recent_turns_truncated: list[dict]`；Fake 须回声本轮关键词以支撑可见差异契约。

---

### 2.2 N-02 · 画像 Chat 与确认

#### 2.2.1 `POST /me/profile/chat/turns` 响应增量（**A6 拍板**）

**正式增加**本轮模型草稿回显 + CTA 摘要（二者都要）：

```json
{
  "user_message": "...",
  "assistant_message": "...",
  "profile": { "...": "ProfileResponse" },
  "model": { "...": "..." },
  "usage": { "...": "..." },
  "suggested_profile_updates": {
    "tech_basics": {},
    "preferences": {},
    "socratic_dial_base": null,
    "notes": "...",
    "confidence": 0.7,
    "schema_version": "SuggestedProfileUpdatesV1"
  },
  "pending_draft": {
    "has_structure": true,
    "notes": "可选短摘要",
    "source_turn_id": "pturn_..."
  }
}
```

| 字段 | 口径 |
| --- | --- |
| `suggested_profile_updates` | 本轮模型输出对象或 **`null`**（校验失败 / 无法抽取 → null，不得半脏） |
| `pending_draft` | 持久槽投影；`has_structure` 驱动 CTA ready / disabled_no_structure |
| 静默写 | 仍可反映在 `profile`；FE **不以** version↑ 当作已确认定稿 |

#### 2.2.2 **新增** `POST /me/profile/confirm`（**A4 / A7 拍板**）

**路径锁定**：`POST /api/v1/me/profile/confirm`

**Request**：

```json
{
  "expected_profile_version": 3,
  "draft_turn_id": null
}
```

| 项 | **最终口径** |
| --- | --- |
| 幂等 | 要求 `Idempotency-Key`；同键返回首次结果 |
| **A7 乐观锁** | `expected_profile_version` **可选**；省略 → 不做版本校验；提供且不匹配 → `409 VERSION_CONFLICT`；FE 若手头有 version **建议带上** |
| `draft_turn_id` | 可选；若提供则须与 pending `source_turn_id` 一致，否则 `422 NO_STRUCTURED_DRAFT`（或 `VALIDATION_ERROR`，优先前者） |
| 成功 | 合并 pending 非空字段 → 权威；`profile_version += 1`；清空 pending；返回 `ProfileResponse` |
| **A4 无结构** | **`422` + `error.code=NO_STRUCTURED_DRAFT`**（锁定；**不用** `PROFILE_DRAFT_REQUIRED`） |
| 无角色 | `422 ROLE_REQUIRED` |
| 二次弹窗 | 不需要服务端确认码（C1） |

**Response 200**：

```json
{
  "profile": { "...": "ProfileResponse" },
  "confirmed": true,
  "request_id": "req_..."
}
```

#### 2.2.3 `GET /me/profile` 增量（推荐，本轮纳入）

```json
{
  "...": "既有字段",
  "pending_draft": {
    "has_structure": false,
    "notes": null,
    "source_turn_id": null
  }
}
```

弹窗重开恢复 CTA；C-t1 仍用角色 + `profile_json.chat_turn_count`（或等价）。

---
### 2.3 N-03 · 课堂历史 hydrate

#### 2.3.1 **新增** `GET /classroom/threads/{thread_id}/history`

**Query**：`limit`（默认 200，上限 500）、`before_seq`（可选分页）。

**Response 200**：

```json
{
  "thread_id": "thr_...",
  "phase": "TEACHING",
  "current_node_id": "sk_...",
  "events": [
    {
      "event_id": "evt_...",
      "seq": 1,
      "type": "user_message",
      "occurred_at": "ISO-8601",
      "data": { "text": "..." }
    },
    {
      "event_id": "evt_...",
      "seq": 2,
      "type": "assistant_message",
      "occurred_at": "ISO-8601",
      "data": { "text": "...", "context_meta": null }
    }
  ],
  "has_more": false,
  "request_id": "req_..."
}
```

| 规则 | 口径 |
| --- | --- |
| 过滤 | 默认只返回 UI 可展示类型：`user_message` / `assistant_message`（opening 计入 assistant）；dial/phase 内部事件可不进消息列 |
| 空历史 | `events=[]` → FE `empty_history`（composer 可用） |
| 授权 | 与 GET thread 相同；跨用户 404 |
| 持久 | PG 权威；Memory 环境可返回数据但 **不得**用于 H3-a 验收签字 |

**既有 SSE** `GET .../events`：保持；hydrate 完成后用最新 `event_id` 作 `Last-Event-ID` 追增量。

**既有** `GET /classroom/threads/{id}`：继续返回 phase/node；可附带 `learning_progress`（见下）。

---

### 2.4 N-04 · 进度字段挂载

#### 2.4.1 `GET /classroom/threads/{thread_id}` / create-thread 响应

增量：

```json
{
  "learning_progress": {
    "current_node_id": "sk_...",
    "current_node_title": "...",
    "phase": "TEACHING",
    "completed_count": 0,
    "total_count": 5,
    "projection": "path_index_v1"
  }
}
```

#### 2.4.2 `GET /goals/{goal_id}`（及列表项若已有详情同构）

当存在该 goal 的 classroom thread 时返回同一 `learning_progress`；无 thread → `null`。

**禁止**：在个人中心 Me/Profile 响应增加本轮进度模块。

标题解析：优先 `plan.path.nodes[].title`（若有）否则课纲 fixture / curriculum 服务；缺失则 FE 展示 node_id。

---

## 3. 错误码增量

| code | HTTP | 场景 |
| --- | --- | --- |
| **`NO_STRUCTURED_DRAFT`** | **422** | N-02 confirm 无可用结构（**A4 锁定**；禁用 `PROFILE_DRAFT_REQUIRED`） |
| `VERSION_CONFLICT` | 409 | confirm 提供了 `expected_profile_version` 且冲突（A7） |
| `ROLE_REQUIRED` | 422 | 既有 |
| `NOT_FOUND` | 404 | 跨用户 / 无 thread |
| `VALIDATION_ERROR` | 400 | 空消息等既有 |

前端 `messages/*.json` 必须收录新 code。

---

## 4. 前端契约（织梦）

| 区域 | Zod / API |
| --- | --- |
| `context_meta.context_used` / `reference_preview` / `debug_context` | B2/B3/B4；正式包 `debug_context===null`（草案名见 [ERRATA E-01](../ERRATA.md)） |
| `suggested_profile_updates` + `pending_draft` / confirm | Chat + `POST /me/profile/confirm`；`expected_profile_version` 建议带、不强制 |
| `history` | 恢复状态机接 IX-B3 |
| `learning_progress` | goals + classroom 同源 |

i18n：B2/B3/CTA/恢复三态/进度标签中英对等；错误以 `error.code` 映射。

---

## 5. 兼容性

| 客户端 | 影响 |
| --- | --- |
| 旧 FE 忽略新字段 | 兼容；但本轮产品验收要求新 UI |
| Fake LLM CI | N-01 需 Fake 可测「上下文差异」；可用注入标记 |
| Memory API | 功能可跑；H3-a 验收文档标明仅 PG |

---

## 6. 与灵枢的接口冻结点

| 点 | 系统约定（本文） | 灵枢补齐 |
| --- | --- | --- |
| 分区键 | `untrusted_user.message`、`recent_turns_truncated[]` | Prompt 0.3.0 版式 |
| 24k 装配 | A3：装配层先截；B2 看最终 partitions | 评测 TRC-04/05 |
| 画像结构 | `SuggestedProfileUpdatesV1`；Chat 正式回显 | 校验 / Fake 非空草稿 |
| B3 预览 | 默认**规则截断** → `reference_preview[]` | 不强制模型再摘要；**无** `citation_summary` 字段（见 ERRATA） |

---

## 7. A1–A7 收口表（权威）

> 短文备份：[穹顶-MVP-5.2-A1-A7收口.md](./穹顶-MVP-5.2-A1-A7收口.md)。与灵枢 §5 冲突时以本表为准。

| # | 主题 | 最终拍板 |
| --- | --- | --- |
| **A1** | B2/B3/B4 下发 | Turn（+可选 SSE）用 `context_meta` + DEV `debug_context`；B2=`context_used`；B3=`reference_preview[]`；见 §2.1 / [ERRATA E-01](../ERRATA.md) |
| **A2** | Reply 装配边界 | Service（+纯函数）组 turns/截断/meta；Orchestrator 只调 Gateway；不强制 ContextAssembler 模块 |
| **A3** | 24k vs 48k slim | 装配先 ≤24k；`context_used` 看最终入模；slim 剥 turns → 必须 false；不改 Gateway 白名单 |
| **A4** | confirm 路径/码 | `POST /api/v1/me/profile/confirm`；无结构 = `422 NO_STRUCTURED_DRAFT` |
| **A5** | 草稿持久化 | 仅 `profile_json.pending_profile_draft`；无新迁移 |
| **A6** | Chat 字段 | **正式**加 `suggested_profile_updates`（object\|null）+ `pending_draft` |
| **A7** | 乐观锁 | `expected_profile_version` **可选**；带则冲突 409；不带则跳过校验 |
