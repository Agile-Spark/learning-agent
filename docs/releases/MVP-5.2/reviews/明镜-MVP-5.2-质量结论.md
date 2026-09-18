# 明镜 · MVP-5.2 质量结论（T-QA-5201 / T-QA-5202）

| 项目 | 内容 |
| --- | --- |
| 任务 | **T-QA-5201**（N-01～N-04 UAT/契约对照）· **T-QA-5202**（H3-a 仅 PG + 防火墙抽检） |
| 日期 | 2026-09-17 |
| 作者 | 明镜 |
| 工作区 | `/Users/wangshunquan/work/overseas/LearningAgent` |
| **结论** | **有条件通过**（自动化/静态）；**H3-a 已于 2026-09-18 补签通过** → 见 [明镜-MVP-5.2-H3a补签.md](./明镜-MVP-5.2-H3a补签.md) |
| 对照 | 评审包 §3 · specs/02 §2 · 01 + A1–A7 · OpenAPI · 流光/丹青 design |

---

## 1. 结论摘要

主路径（N-01 上下文装配与 B2/B3、N-02 confirm、N-03 history hydrate API、N-04 `path_index_v1` 双落点）的**可自动化回归已通过**；前端正式构建与静态抽检未发现掌握迁库、个人中心新增进度模块、正式包 B4 DOM 路径。

> **旁注（2026-09-18 · 明镜 · H3-a 补签）**：**通过**。宿主 `uv run` + 根 `.env` 真 PG/Redis（`ready`: database/redis=ok、session_backend=redis）；课堂 2 轮 → **重启 API** → 同 thread `history` + phase/`current_node_id` 一致。证据见 [明镜-MVP-5.2-H3a补签.md](./明镜-MVP-5.2-H3a补签.md)。**禁止**用 Memory / 未设 `DATABASE_URL` 冒充；本补签**未**走 Compose deps 起库。

> **旁注（2026-09-18 · 北辰）**：用户明确 — Compose/狗粮中的 Postgres 与 Redis **使用本地 `.env` 配置**，不要在 Docker 单独起库镜像。QD-1A「仅真 PG」仍有效；**依赖来源**改为宿主 `.env`，非 Compose 内置 `postgres`/`redis` 服务。云舟已落地默认 compose 无库（见 H3-a 口径文档）。

**历史记录（2026-09-17 初评）**：当时本环境 `DATABASE_URL` unset、Memory 冒烟，**不得**用 Memory 冒充 H3-a；该限制已被上述补签关闭。

---

## 2. 执行环境

| 项 | 值 |
| --- | --- |
| OS | darwin 25.6.0 |
| 后端 | `uv run pytest`；`DATABASE_URL` **unset** → Memory |
| 前端 | Yarn v4；`yarn test` / `yarn build` / `tsc --noEmit` |
| Compose | `docker compose ps` **无运行服务**（配置存在 `postgres`/`redis`/`api`） |
| 浏览器 UAT | **未执行** |

---

## 3. 已跑 / 未跑检查

### 3.1 已执行（通过）

| 检查 | 命令 / 方式 | 结果 |
| --- | --- | --- |
| 后端全量 | `uv run pytest tests/ -q` | **290 passed**, 4 skipped |
| MVP-5.2 专项 | `pytest tests/test_mvp52_*.py tests/test_path_index_v1.py tests/test_reply_context.py tests/test_model_gateway_t_ai1.py` | **43 passed** |
| 契约 | `uv run pytest tests/contract/ -q` | **46 passed**, 4 skipped（含 `profile/confirm`、`.../history` 登记） |
| 前端单测 | `yarn test` | **9 files / 58 passed** |
| 前端类型 | `yarn tsc --noEmit` | 通过 |
| 正式构建 | `yarn build` | 通过 |

### 3.2 未执行（须标注）

| 检查 | 原因 | 签字影响 |
| --- | --- | --- |
| ~~**H3-a Compose/PG 重启狗粮**~~ | ~~无运行 Compose；Memory~~ → **2026-09-18 已按 `.env` 宿主路径补签通过** | **QD-1A 已关闭**（见 [H3-a 补签](./明镜-MVP-5.2-H3a补签.md)） |
| 浏览器 / 手工 UAT（评审包 §3 全条） | 本回合以自动化 + 静态抽检为主；H3-a 为 API 级 | 产品观感未真人走查 |
| E2E（Playwright 等） | 仓库本轮无对应 MVP-5.2 E2E | 恢复三态、CTA 时机未端到端 |
| 后端 quality hook 全量 ruff/mypy | 未单独跑 hook（pytest 已绿） | 低 |
| 多设备 / 掌握迁库正向测 | 明确不做 | N/A |

---

## 4. 验收映射（QD / IX / 产品）

| ID | 验证摘要 | 结果 |
| --- | --- | --- |
| **QD-1A** H3-a 仅 PG | 2026-09-18 宿主 `.env` PG 重启狗粮；见 H3-a 补签 | **通过**（补签） |
| **QD-2A** event+thread 底线 | history API + thread phase/node 单测有；checkpoint 损坏专项未跑 | 部分（API 层） |
| **QD-3A** 路径索引 + phase | `path_index_v1` 单测 + Goal/Thread 同 projection | **通过** |
| **QD-4A** 诚实完成数 | `completed_count==0` 仍返回 projection | **通过** |
| **QD-5A** T1=6 + 本轮必留 | reply_context / AI 专项 | **通过** |
| **QD-6A / A1** 静默写保留 | `_merge_simple_fields` 仍在 Chat 路径；confirm 升版单测 | **通过**（代码+单测） |
| **IX-B1** B2/B3 气泡下 | `message-list`：B2 行内、B3 `<details>`；无顶栏横幅 | **通过**（静态） |
| **IX-B2** 无结构禁用+旁注 | profile CTA 状态机 + `confirmDisabledHint` | **通过**（静态+API 422） |
| **IX-B3** 恢复三态 | `restoring` / `restoreFailed` / empty | **通过**（静态） |
| **IX-B4** TeacherPanel 同源进度 | GoalDetail `LearningProgressCard` + TeacherPanel 同 schema | **通过**（静态） |
| N-01 两轮差异 | Fake/装配单测：第二轮 `context_used=true` | **通过**（自动化） |
| N-02 C-t1/C1/D1 | confirm 无结构 422；有结构 version↑；无二次确认弹窗（单按钮） | **通过**（API+静态） |
| N-03 H1-a/H2-a | history 含 turns；thread 带 phase/node；**H3-a 真 PG 重启已补签** | **通过**（补签后） |
| N-04 无掌握/无 Me 进度 | 见 §5 抽检 | **通过**（静态） |

---

## 5. T-QA-5202 防火墙抽检

| 抽检项 | 证据 | 结果 |
| --- | --- | --- |
| 无掌握迁库 | `alembic/versions` 仅 MVP-5.1 两份；本轮 **无** alembic diff；`path_progress` 明确禁止读 mastery | **通过** |
| 个人中心无新进度模块 | `frontend/components/profile`、`app` 下无 `learning_progress` / 进度模块引用 | **通过** |
| 正式构建无 B4 DOM | `TeacherPanel`：`isDevBuild && debugContext`；生产 chunk 中 **无** `showDevDebug`/`debugContext` 渲染路径；消息包仍含 `devDebug*` 文案键（非 DOM） | **通过**（构建静态） |
| 进度仅目标详情 + 课堂面板 | `goal-detail-page` + `teacher-panel`；无掌握度条 UI | **通过** |

---

## 6. 契约字段核对（OpenAPI vs 规格草案）

织梦提示已核实：**前端/实现以 `backend/openapi/openapi.yaml` 为准**。

| 用途 | 规格 01 / A1–A7 草案名 | **OpenAPI / 实现（权威）** | 备注 |
| --- | --- | --- | --- |
| B2 | `context_meta.recent_turns_applied` | **`context_meta.context_used`** | FE Zod/UI 已跟 OpenAPI |
| B3 摘要 | `citation_summary` | **未出现在 OpenAPI** | B3 由 **`reference_preview[]`** 非空驱动 |
| B3 预览 | `reference_preview[]` | **`reference_preview[]`** | 一致 |
| 计数 | `recent_turns_count` 等 | **`recent_turns_injected`** 等 | 命名漂移 |
| B4 | `debug_context` | **`debug_context`** | 一致；正式须 null |

**质量口径**：工程联调按 OpenAPI 对齐，**不记为阻断缺陷**；属 **规格文案未同步 OpenAPI** 的遗留文档债（建议穹顶收口时回写 01/A1 字段表，避免下轮误实现双名）。

---

## 7. 通过 / 失败统计（本回合）

| 类别 | 通过 | 失败 | 跳过/未跑 |
| --- | --- | --- | --- |
| 后端 pytest | 290 | 0 | 4 skipped |
| MVP 专项子集 | 43 | 0 | — |
| 契约 | 46 | 0 | 4 skipped |
| 前端 vitest | 58 | 0 | — |
| H3-a PG 狗粮 | **1（2026-09-18 补签通过）** | 0 | — |
| 浏览器 UAT 条目 | — | — | 整包未跑 |

**阻断缺陷列表**：**无**（自动化与静态抽检范围内）。

---

## 8. 遗留风险与建议

| 优先级 | 项 | 建议 |
| --- | --- | --- |
| ~~**P0（收口条件）**~~ | ~~H3-a 未签字~~ | **已关闭（2026-09-18）**：宿主 `.env` PG/Redis 补签通过 → [H3-a 补签](./明镜-MVP-5.2-H3a补签.md) |
| P1 | 手工 UAT | 北辰狗粮：同节点两轮可见差异；B1–B3；画像 CTA；重进课堂；两落点进度文案 |
| P2 | 规格字段名 vs OpenAPI | 穹顶回写 01：`context_used` / `reference_preview`；删或映射草案 `recent_turns_applied`/`citation_summary` |
| P2 | SSE `assistant_message` 是否镜像 `context_meta` | 课堂页当前主要靠 Turn REST 写 meta；纯 SSE 路径 B2/B3 需 UAT 确认 |
| P3 | B3 无 `citation_summary` | 仅 preview 时摘要体验略弱；若产品要「一句话摘要」需补契约或接受现状 |

---

## 9. 发布 / 收口建议

| 项 | 建议 |
| --- | --- |
| 工程结论 | **有条件通过**（自动化绿 + 防火墙抽检过 + **H3-a 已补签通过**）；浏览器 UAT 仍可选 |
| 是否可对外/ready_to_ship | **否**（评审包已定：本地狗粮；不宣称对外发布） |
| 北辰下一步 | ① ~~补签 H3-a~~ **已完成**；② 短 UAT 勾评审包 §3（可选）；③ 决定是否 DELIVERY / OPEN-ITEMS 收口（T-DOC） |
| 下一角色 | **北辰**（UAT/收口门禁） |

---

## 10. 交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | T-QA-5201/5202 独立验证；**2026-09-18 H3-a 宿主 PG 补签通过** |
| 变更文件 | 本文件；[明镜-MVP-5.2-H3a补签.md](./明镜-MVP-5.2-H3a补签.md) |
| 验证命令与结果 | 见 §3（自动化全绿）；H3-a 见补签文档 |
| 未执行检查 | 浏览器 UAT、E2E、hook 全量（H3-a 已补） |
| 遗留风险 | 规格/OpenAPI 字段名；SSE 镜像 meta；浏览器恢复体验未复测 |
| 下一角色 | 北辰 |
| 下一步动作 | 可选短 UAT → 决定是否收口 MVP-5.2 |
