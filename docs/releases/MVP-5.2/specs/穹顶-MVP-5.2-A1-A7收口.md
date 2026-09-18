# 穹顶 · MVP-5.2 A1–A7 收口

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-17（字段名勘误旁注 2026-09-18） |
| 状态 | **已拍板** |
| 权威落点 | [01-API契约与数据模型增量.md](./01-API契约与数据模型增量.md) §7 · [ERRATA E-01](../ERRATA.md) · OpenAPI `ContextMetaPayload` |
| 输入 | [灵枢-N01-N02 §5](./灵枢-MVP-5.2-N01-N02-Agent规格.md) |

| # | 最终口径（一句话） |
| --- | --- |
| **A1** | Turn REST（及可选 SSE `assistant_message` payload）下发顶层 `context_meta` + DEV-only `debug_context`；**B2=`context_meta.context_used`**；**B3=`context_meta.reference_preview[]`（非空才渲染）**；B4 仅 `debug_context`。草案名 `recent_turns_applied` / `citation_summary` **作废**（见 ERRATA E-01）。 |
| **A2** | `ClassroomService`（可抽 domain 纯函数）负责读 event、6 轮窗、24k 截断与 `context_meta`；`Orchestrator.reply` 只合并分区调 Gateway，不读 Store；本轮不强制独立 ContextAssembler 模块。 |
| **A3** | 课堂 reply **装配层先截到 ≤24k**；`context_used` 必须以**即将入模的最终 partitions**判定；触达 Gateway 48k slim 剥掉 turns → 必须标 `false`（禁止预标 true）；本轮不改 Gateway 白名单。 |
| **A4** | 路径锁定 `POST /api/v1/me/profile/confirm`；无结构错误码锁定 **`422 NO_STRUCTURED_DRAFT`**（不用 `PROFILE_DRAFT_REQUIRED`）。 |
| **A5** | 草稿仅落 `learner_profile.profile_json.pending_profile_draft`（含 `source_turn_id` + `suggested_profile_updates`）；**无新表/新列迁移**。 |
| **A6** | Chat 响应**正式**增加 `suggested_profile_updates`（本轮对象或 null）**且**保留 `pending_draft` CTA 摘要字段。 |
| **A7** | `expected_profile_version` **可选不强制**；缺省则不做乐观锁；若提供且冲突 → `409 VERSION_CONFLICT`；FE 有 version 时建议带上。 |

冲突时以 **OpenAPI + 01 §2.1/§7 + ERRATA E-01** 为准；灵枢 Prompt/评测沿用字段**语义**，字段**名**以 OpenAPI 为准。
