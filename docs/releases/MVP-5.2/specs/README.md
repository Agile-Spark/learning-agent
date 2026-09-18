# specs · MVP-5.2（冻结快照）

| 状态 | **已迁入 release**（`shipped` · 本地有条件收口 · 2026-09-18） |
| --- | --- |
| 权威交付 | [../DELIVERY.md](../DELIVERY.md) |
| 字段勘误 | [../ERRATA.md](../ERRATA.md)（`context_meta` **以 OpenAPI 为准**） |

## 索引

| 文档 | 说明 |
| --- | --- |
| [00-总体方案与边界.md](./00-总体方案与边界.md) | N-01～N-04 架构增量、数据流、边界与风险 |
| [01-API契约与数据模型增量.md](./01-API契约与数据模型增量.md) | 确认保存、课堂 history、进度投影、Turn/Chat meta（含 OpenAPI 字段对齐旁注） |
| [02-任务拆分与验收映射.md](./02-任务拆分与验收映射.md) | 可开发任务 · QD/IX 映射 |
| [灵枢-MVP-5.2-N01-N02-Agent规格.md](./灵枢-MVP-5.2-N01-N02-Agent规格.md) | 截断/注入/结构化定稿 |
| [穹顶-MVP-5.2-A1-A7收口.md](./穹顶-MVP-5.2-A1-A7收口.md) | A1–A7 最终拍板 |
| [云舟-MVP-5.2-Compose拆分与H3a对齐提案.md](./云舟-MVP-5.2-Compose拆分与H3a对齐提案.md) | Compose 本地无库默认 + H3-a 对齐 |

## 对齐拍板（摘要）

- QD-1A～6A、IX-B1～B4、T1=6 轮、A1 静默写保留  
- N-03 底线 event+thread；N-04 禁止掌握迁库  
- **实现契约字段**：`context_used` / `reference_preview` 等以 OpenAPI 为准（草案旧名见 ERRATA）
