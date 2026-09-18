# 本轮 MVP-5.2 交付说明

| 项目 | 内容 |
| --- | --- |
| 文档状态 | **本轮需求结束的唯一产品入口** |
| 日期 | 2026-09-18 |
| 代码指针 | **`b23d043e8ab85be63585f1c800f8744c212be71e`**（见 [README](./README.md) · [ERRATA E-03](./ERRATA.md)） |
| 收口口径 | **本地有条件收口**；**不**对外发布 / **不**公开灰度 / **不**宣称生产就绪或工程 `ready_to_ship` |
| 产品 UAT | [北辰-MVP-5.2-产品UAT](reviews/北辰-MVP-5.2-产品UAT.md)：**通过**（浏览器观感 · 22 Pass） |
| H3-a | [明镜-MVP-5.2-H3a补签](reviews/明镜-MVP-5.2-H3a补签.md)：**通过**（宿主 `.env` 真 PG/Redis；重启后 history+phase/node） |
| 质量输入 | [明镜-MVP-5.2-质量结论](reviews/明镜-MVP-5.2-质量结论.md)（自动化有条件）+ H3-a 补签 + 产品 UAT |
| 产品对照 | [需求评审包](product/北辰-MVP-5.2-需求评审包.md) §3 |
| 字段勘误 | [ERRATA E-01](./ERRATA.md)：`context_meta` **以 OpenAPI 为准** |

---

## 本轮结论

**N-01～N-04 本地狗粮主路径产品验收通过；版本按规范迁入本 release 并清理 initiative。**

- 归档状态为 **`shipped`（本地有条件收口）**。
- **本版不做对外发布 / 公开灰度**，邮箱密码会话 **≠** 生产 IdP，**不**升工程宣传用语 `ready_to_ship`。
- 实现契约：**Turn 响应 `context_meta` 字段以 OpenAPI `ContextMetaPayload`（`context_used` / `reference_preview` 等）为准**；过程草案旧名见 ERRATA。

过程规格与评审见 [本版 README](./README.md)。

---

## 已实现功能（本地狗粮口径 · 有条件采信）

| 路径 / 域 | 已交付 | 诚实边界 |
| --- | --- | --- |
| **N-01** 课堂上下文 | `teaching_reply` 注入本轮用户消息 + 近期 turns（窗口 6）；同节点两轮说法回复可见差异；UI B1–B3；B4 仅 DEV | Fake LLM UAT；**真钥 LLM 正式狗粮未跑**；B4 生产服未另起 `yarn start`（源码 `NODE_ENV` 门禁） |
| **N-01** 契约投影 | `context_meta.context_used` / `recent_turns_injected` / `reference_preview`；DEV `debug_context` | 草案名已勘误，**OpenAPI 权威** |
| **N-02** 画像确认定稿 | `POST /me/profile/confirm`；CTA 时机；无结构不可冒充；确认升 `profile_version`；无二次弹窗；**A1** 确认前可继续启发式/静默写 | Fake 路径产品 UAT；`regenerate` 仍不算闭环 |
| **N-03** 课堂恢复 | history hydrate；离开再进见 turns；H3-a 重启 API 后 phase/`current_node_id`/events 一致 | **多设备同步不做**；三态（restoring/failed/empty）未全量注入故障场景 |
| **N-04** 进度查看 | 目标详情 + 课堂 TeacherPanel：`path_index_v1`「学到哪」+ 完成数；无掌握条；Me 无新进度模块 | 非掌握投影；跨目标仪表盘不做 |
| 依赖 / Compose | 本地狗粮用根 `.env` 本机 PG/Redis；默认 compose **不起** postgres/redis；deps 可选 ≠ H3-a | staging.example **非**生产真部署 |
| 自动化 | 后端 MVP-5.2 pytest；前端 schema/组件测；quality hooks 既有绿 | 无产品级 Playwright 套件入库（UAT 为一次性浏览器狗粮） |

---

## 未实现 / 有条件缺口 / 明确不做

### 有条件缺口（不挡「本地有条件收口」；挡对外发布）

| 项 | 说明 |
| --- | --- |
| 真钥 LLM 正式狗粮 | 本轮 UAT / H3-a 用 **Fake**；真钥 DF 未作正式产品签字 |
| 产品级浏览器 E2E 套件 | 无入库回归套件；仅北辰一次性 Playwright UAT |
| B4 生产服实跑 | 未 `yarn build && yarn start` 抽检 DOM；采信源码门禁 |
| N-03 故障三态全景 | `restore_failed` / 权威空历史未专门注入 |
| 掌握 / 练习 / 项目 / 徽章全量 PG | 沿用 5.1：明确延后 |
| 契约 IDOR / CI 远程 / 镜像扫描 | 沿用工程债表 |
| 生产 IdP / 真沙箱 / DPA·RLS | 对外灰度前置仍开 |

### 产品范围：本版明确不做（X-all 等）

| 项 | 说明 |
| --- | --- |
| 对外公开灰度 / 「可发布」宣传 | **明确不做** |
| 多设备课堂同步（H3-c） | 不做 |
| 掌握度条 / Me 进度模块 / 跨目标仪表盘 | 不做 |
| 停启发式静默写（非 A1）/ 二次确认弹窗 | **不做**（A1：确认前可继续静默写） |
| 生产 OIDC+PKCE+MFA、OAuth/OTP | 不做 |

### 下轮 backlog（不进本版已实现）

收口后现行开放项见 [OPEN-ITEMS](../../baseline/architecture/OPEN-ITEMS.md)。**N-01～N-04 已关**。

原「验证缺口」已升格为 **下轮待收录需求（候选）**，登记为：

| ID | 一句话 |
| --- | --- |
| **N-05** | 真钥 LLM 正式狗粮签字 |
| **N-06** | 产品级浏览器 E2E 回归套件入库 |
| **N-07** | B4 正式构建无调试面板抽检 |
| **N-08** | N-03 恢复失败 / 空历史三态验收 |

→ 权威表：[OPEN-ITEMS · 下轮待收录](../../baseline/architecture/OPEN-ITEMS.md)。**未**自动开 initiative；下轮需求收集时由北辰与用户确认是否纳入。

### 遗留问题清单（整理 · 2026-09-18 · 代码已合入 `b23d043`）

> **产品纳入项（N-01～N-04）无未完成任务。**

| 类 | 项 | 说明 |
| --- | --- | --- |
| **待收录（下轮）** | **N-05～N-08** | 原验证缺口；见 OPEN-ITEMS |
| **工程债** | 掌握/练习/项目/徽章全量 PG | 仍延后 |
| **工程债** | 契约 IDOR skip · CI 远程/镜像扫描 · AC-06 · next-intl 警告 | 见 OPEN-ITEMS |
| **灰度前置** | 生产 IdP · 真沙箱 · DPA/RLS · 生产导出删除 · 「已校准」掌握 | 挡对外发布，非本版范围 |
| **明确不做** | 多设备同步 · 掌握度条 · Me 进度 · 跨目标仪表盘 · 停静默写 · 二次弹窗 · 对外灰度 | 产品拍板不做 |

---


## 关闭项留痕（原 OPEN-ITEMS · MVP-5.2 承接表）

| ID | 收口结论 |
| --- | --- |
| **N-01** | **关闭** · 本地有条件交付 + 产品 UAT Pass |
| **N-02** | **关闭** · **A1**（确认前可静默写；确认=整份定稿升 version）；**已取代**旧「替换启发式静默写」目标措辞 |
| **N-03** | **关闭** · H1-a/H2-a/H3-a 本地；H3-c 多设备仍不做 |
| **N-04** | **关闭** · P1-b/c + P2-a/b；禁掌握度 |

---

## 其它文档

| 类型 | 路径 |
| --- | --- |
| 本版过程件索引 | [README](./README.md) |
| 字段勘误 | [ERRATA](./ERRATA.md) |
| 开放项（现行唯一表） | [OPEN-ITEMS](../../baseline/architecture/OPEN-ITEMS.md) |
| 上一版交付 | [MVP-5.1 DELIVERY](../MVP-5.1/DELIVERY.md) |
| 文档总导航 | [docs/README](../../README.md) |
