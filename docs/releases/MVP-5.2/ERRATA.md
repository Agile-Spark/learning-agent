# ERRATA · MVP-5.2

| 项目 | 内容 |
| --- | --- |
| 冻结后勘误 | 只增不改正文主结论；本文件追加；实现契约以 OpenAPI 为准 |
| 首条 | 2026-09-18 · `context_meta` 字段名以 OpenAPI 为准 |
| 最近 | 2026-09-18 · E-04 验证缺口 → 待收录 N-05～N-08 |

---

## E-01 · N-01 `context_meta` 字段名（2026-09-18）

**结论**：运行时契约与前端 Zod **以** [`backend/openapi/openapi.yaml`](../../../backend/openapi/openapi.yaml) 的 `ContextMetaPayload` **为准**。过程规格草案中的部分字段名**作废对照**，不另开平行 API。

| UI | OpenAPI / 实现（权威） | 过程草案名（作废） |
| --- | --- | --- |
| B2 | `context_meta.context_used`（boolean） | `recent_turns_applied` |
| 计数 | `context_meta.recent_turns_injected` | `recent_turns_count` |
| B3 | `context_meta.reference_preview[]`（`role` + `text_preview`） | 独立 `citation_summary` 字符串（未落地为并行字段） |
| B4 | 顶层 `debug_context` | 同左（正式包恒 `null`） |

**说明**：

- 灵枢曾草案嵌套对象 `context_used.*`；落地为扁平 `ContextMetaPayload`，其中布尔字段亦名 `context_used`（与草案对象名撞车，以 OpenAPI 为准）。
- 冻结快照已旁注对齐：[specs/01](./specs/01-API契约与数据模型增量.md) §2.1 / §7、[A1–A7 收口](./specs/穹顶-MVP-5.2-A1-A7收口.md)、[00](./specs/00-总体方案与边界.md) N-01 表。
- [灵枢 N-01/N-02 Agent 规格](./specs/灵枢-MVP-5.2-N01-N02-Agent规格.md) 正文仍可能残留草案名；**读该文时字段名一律以本表 / OpenAPI 替换**，不另开平行契约。

**DELIVERY**：已实现口径写「以 OpenAPI 为准」；不因草案名差异回开 N-01。

---

## E-02 · N-02 与 OPEN-ITEMS 旧措辞（2026-09-18）

**结论**：N-02 以产品 **A1 增量定稿**为准——确认前**保留**启发式/静默写权威；确认 = 整份定稿升 `profile_version`。旧 OPEN-ITEMS「替换启发式静默写」目标**作废**。见 [OPEN-ITEMS 已关闭表](../../baseline/architecture/OPEN-ITEMS.md) 与 [DELIVERY](./DELIVERY.md)。

---

## E-03 · 实现代码指针追加（2026-09-18）

**结论**：收口日初写指针为 `bdc9c72`（文档收口）。其后实现与 Compose 拆分等已合入；**现行交付代码指针**更新为：

| 角色 | Commit |
| --- | --- |
| 文档收口（初写） | `bdc9c72b6b8834da160ef6ac977da0575c0669bb` |
| **实现合入后（现行）** | `b23d043e8ab85be63585f1c800f8744c212be71e`（`b23d043`） |

**工作区已干净（`main` 与 `origin/main` 对齐）。原 README「未合入实现」旁注作废。

---

## E-04 · 验证缺口升格为下轮待收录（2026-09-18）

**结论**：原 DELIVERY「验证缺口」四条登记为 OPEN-ITEMS **下轮待收录需求（候选）**，不回开 N-01～N-04：

| ID | 对应原缺口 |
| --- | --- |
| **N-05** | 真钥 LLM 正式狗粮签字 |
| **N-06** | 产品级浏览器 E2E 回归套件入库 |
| **N-07** | B4 正式构建无调试面板抽检 |
| **N-08** | N-03 恢复失败 / 空历史三态验收 |

权威：[OPEN-ITEMS](../../baseline/architecture/OPEN-ITEMS.md)。是否纳入下一版须北辰开 initiative 后与用户确认。
