# 明镜 · MVP-5.1 W3 收口验证

| 项目 | 内容 |
| --- | --- |
| 文档版本 | **0.4**（Compose Path B 冒烟复测） |
| 文档状态 | **W3 有条件通过** — **非整版 shipped / 不可对外发布** |
| 作者 | 明镜（测试工程师） |
| 日期 | 2026-09-17 |
| 波次 | W3（T-BE-5 狗粮 · Compose 冒烟 · T-FE-2 文案 · T-QA） |
| 前置 | W2 v0.3；[玄武狗粮步骤](../specs/玄武-MVP-5.1-W3-真LLM狗粮步骤.md)；[云舟 Compose runbook](../specs/云舟-MVP-5.1-W3-Compose冒烟runbook.md)；织梦 T-FE-2 |
| 产品对照 | [产品 §6](../product/北辰-MVP-5.1-系统可运行与去Mock需求.md)；[06](../specs/06-任务拆分与验收.md) §3 W3 |

---

## 0. 本轮结论（v0.4）

| 范围 | 结论 |
| --- | --- |
| **W3 收口整体** | **通过（有条件）** — 可交 **北辰 T-PM-2 本地 UAT**；**不得** shipped / 对外发布 |
| **W3-L 缺钥 DF-05** | **通过（有条件）** |
| **W3-F 文案** | **通过（有条件）** |
| **W3-C Compose 冒烟** | **通过（有条件）** — 明镜 Path B 独立复测绿 |
| **合并级 hooks** | backend **258** / frontend **54**（既有结论；本轮未重跑 hook） |
| **真钥 DF-01..04** | **未执行** |
| **Compose web 前端** | **不在 Path B**（无 web 容器）；浏览器联调留给 UAT |

> **有条件汇总**：缺真钥狗粮、无 web 容器冒烟、无浏览器 E2E、掌握/练习未迁 PG、AC-06 等缺口仍在。  
> **下一步产品**：北辰按产品 §6 做 T-PM-2 本地 UAT；通过后方可讨论 DELIVERY，**仍不自动升** `ready_to_ship`。

### 0.3 v0.4 复测摘记（Compose Path B）

| 项 | 结果 |
| --- | --- |
| 环境 | `docker compose ps`：api **13001→3001**、postgres **15432**、redis **16379** 均 healthy；镜像 `learningagent-api`（本地，非本轮 --build） |
| ready | `GET :13001/api/v1/health/ready` → **200**；`database=ok`、`redis=ok`、`session_backend=redis`；sandbox=mock；**非** skipped |
| live | **200** `ok` |
| register | **201** + `la_session`/`la_csrf` |
| login | **200** |
| me | **200**（Cookie 有效） |
| `dev/login` | **410** `NOT_FOUND` |
| web | 无 compose web 服务 — **未测**前端页（与 runbook 一致） |
---

## 1. 测试范围

### 1.1 In Scope（W3）

| ID 前缀 | 域 | 依赖角色 |
| --- | --- | --- |
| W3-H | 质量 hook 回归（前后端） | 明镜可独跑 |
| W3-C | Compose + `/health/ready` + 注册登录冒烟 | 云舟起服 |
| W3-L | LLM：`live` 狗粮 **或** 缺钥 `MODEL_CONFIG_MISSING` | 玄武/灵枢说明 |
| W3-F | T-FE-2 用户可见文案 / 错误码双语抽检 | 织梦完成 T-FE-2 |
| W3-R | W2 Auth/ready 回归抽检（可选，挂冒烟） | 同上 |

### 1.2 Out of Scope（本版仍不做 / 不挡 W3 骨架）

- 公开灰度 / 生产 IdP / staging 托管验收
- 全浏览器主路径 E2E 套件（鼓励，非唯一门禁）
- Judge 强制切真；沙箱非 mock
- 掌握 / 练习等未纳入最小集合的 PG 全量

---

## 2. 执行环境（v0.4 Compose 复测）

| 项 | 值 |
| --- | --- |
| 仓库 | `/Users/wangshunquan/work/overseas/LearningAgent` |
| Compose | postgres / redis / **api** 均 **healthy** |
| API 宿主机端口 | **13001**（`0.0.0.0:13001->3001`；以 `docker compose ps` 为准） |
| PG / Redis 映射 | 15432 / 16379 |
| Web | **无** compose web 服务 |

---

## 3. 基线 hook 结果（已执行）

| 套件 | 命令 | 结果 |
| --- | --- | --- |
| 后端（v0.1） | `bash .cursor/hooks/backend-quality.sh` | exit 0；pytest **257** passed |
| 后端（**v0.2 现行**） | 同上 | **exit 0**：ruff✓ mypy✓ pytest **258 passed**, 4 skipped |
| 前端（**v0.3 现行**） | `bash .cursor/hooks/frontend-quality.sh` | **exit 0**：54 tests；lint 0 error / 10 warnings；build✓ |

---

## 4. W3 用例清单

### 4.1 W3-H · 质量 hook 回归

| ID | 用例 | 步骤 / 期望 | 状态 |
| --- | --- | --- | --- |
| W3-H-01 | backend-quality 全绿 | ruff + mypy + pytest 全过 | **通过**（v0.2：**258** passed） |
| W3-H-02 | frontend-quality 全绿 | lint/typecheck/test/build 全过 | **通过**（v0.3 复跑） |
| W3-H-03 | 收口前再跑一遍 hook | 角色交付合并后复跑 | **待执行** |

### 4.2 W3-C · Compose / ready / Auth 冒烟（Path B）

| ID | 用例 | 步骤 / 期望 | 状态 |
| --- | --- | --- | --- |
| W3-C-01 | postgres + redis healthy | compose ps | **通过** |
| W3-C-02 | API live | live 200 | **通过**（:13001） |
| W3-C-03 | ready 诚实接通 | database=ok redis=ok | **通过** |
| W3-C-04 | ready 缺依赖可诊断 | 停依赖 → 503 | **未执行**（本轮不破坏栈） |
| W3-C-05 | 注册 | 201 + Cookie | **通过** |
| W3-C-06 | 登录 /me | 200 / 200 | **通过** |
| W3-C-07 | 登出 | logout → 401 | **未执行**（可选；登录会话已证） |
| W3-C-08 | `dev/login` | 410 | **通过** |
| W3-C-09 | Web 可达 | compose web | **不适用**（Path B 无 web） |
| W3-C-10 | 重启用户仍可登录 | 重启 API | **未执行**（UAT 可补） |

**结论**：W3-C **通过（有条件）** — ready + register/login/me + 410 已独立复测；无 web、未做 C-04/C-07/C-10。

### 4.3 W3-L · LLM 狗粮 / 缺钥

| ID | 用例 | 步骤 / 期望 | 状态 |
| --- | --- | --- | --- |
| W3-L-01 | 缺钥可诊断（DF-05） | `MODE=live` 缺钥 → **503 `MODEL_CONFIG_MISSING`**；无静默 Fake；`surface=profile_chat`（HTTP）/ classroom（单元） | **通过（有条件）** — 自动化；对齐玄武狗粮文档 |
| W3-L-02 | 前端错误码 | UI zh/en `modelConfigMissing` | **待执行**（依赖 Compose Web + 触发路径；mapping 静态已有） |
| W3-L-03 | 真钥狗粮 DF-01..04 | 有效本地 key：画像/课堂非 Fake 固定稿；`*_v0_live` | **未执行** — 需本地 key；仓库内不付费跑 |
| W3-L-04 | CI/Fake 不回归 | Fake 下 pytest 绿 | **通过**（H-01 / 258） |
| W3-L-05 | Gateway 单元缺钥 | factory / never-fallback | **通过** |

**说明**：缺钥路径门禁以自动化为准记「有条件通过」。真钥 DF-01..04 与进程级 curl 仍属开发者本地可选；起 api 后可按玄武文档复验。

### 4.4 W3-F · T-FE-2 文案抽检

| ID | 用例 | 步骤 / 期望 | 状态 |
| --- | --- | --- | --- |
| W3-F-01 | messages 中英 key 对等 | zh/en 同 key 集 | **通过**（344=344） |
| W3-F-02 | 壳层/导航双语 | Shell + LocaleSwitcher + auth 门禁走 t() | **通过（静态）** |
| W3-F-03 | 已知 error.code | Auth + `MODEL_CONFIG_MISSING` 等在 messages.errors | **通过（静态）** |
| W3-F-04 | 无权威硬编码 copy | components 无 copy/`lib/i18n` 用户文案权威 | **通过** |
| W3-F-05 | 个人中心「多语言」 | `settingsLanguage` + LocaleSwitcher | **通过（静态）** |
| W3-F-06 | Playground 混淆 | `languageLabel` 为代码语言；与 UI locale 分离 | **通过（静态）** |

**结论**：W3-F **通过（有条件）** — 静态抽检绿；浏览器 en 巡检与 Compose 联调未做。

### 4.5 W3-R · 回归抽检（冒烟时顺带）

| ID | 用例 | 期望 | 状态 |
| --- | --- | --- | --- |
| W3-R-01 | Cookie + CSRF 写操作 | 缺 CSRF → 403 | **待冒烟** |
| W3-R-02 | 非法 `next` | 登录后回 `/` | **待冒烟** |
| W3-R-03 | 沙箱诚实 | 文档/UI 不宣称真 E2B | **待抽检** |

---

## 5. 缺陷（本轮）

| ID | 严重度 | 状态 | 说明 |
| --- | --- | --- | --- |
| — | — | — | 本轮无新开阻断缺陷；环境阻塞记为等待项，非产品缺陷 |
| W2-D-04 | 低 | 仍开 | AC-06 会话固定无专用自动化（承 W2） |
| W2-D-05 | 信息 | 仍开 | next-intl deprecated warnings |

---

## 6. 覆盖空白与遗留

| 项 | 说明 |
| --- | --- |
| Compose 全栈冒烟 | **通过（有条件）** Path B；无 web；C-04/07/10 未跑 |
| 真钥 LLM 狗粮 DF-01..04 | **未执行** |
| T-FE-2 | **通过（有条件）** |
| 浏览器 E2E / 前端 compose | 留给北辰 UAT / 本地 `yarn dev` |
| 掌握/练习未迁 PG | DELIVERY 诚实未实现 |
| 整版 shipped / 对外发布 | **否决宣称** |

---

## 7. 等待矩阵

| 等待项 | 角色 | 状态 |
| --- | --- | --- |
| Compose Path B | **云舟** | **已关闭**（明镜复测通过） |
| 缺钥 LLM | **玄武** | **已关闭** |
| T-FE-2 | **织梦** | **已关闭** |
| **T-PM-2 本地 UAT** | **北辰** | **可开始** — 对照产品 §6 |
| 真钥狗粮 / 浏览器 en | 开发者 / UAT | 可选，不挡 W3 有条件通过 |

---

## 8. 交接

| 项 | 内容 |
| --- | --- |
| **完成内容** | Path B 独立复测 ready+Auth；W3-C 关闭阻塞；**W3 整体通过（有条件）**；可交北辰 T-PM-2 |
| **变更文件** | `docs/initiatives/MVP-5.1/reviews/明镜-MVP-5.1-W3-收口验证.md`；`specs/README.md` |
| **验证** | `:13001` ready ok；register 201；login/me 200；dev/login 410 |
| **未执行** | 真钥 DF-01..04；web 页；C-04/07/10；W3-H-03 双端 hook 收口再跑 |
| **遗留** | 真钥；无 compose web；掌握/练习未迁 PG；非对外发布 |
| **下一角色** | **北辰 T-PM-2 本地 UAT** |
| **下一步** | 北辰对照 §6 UAT；通过后再写 DELIVERY；**勿** ready_to_ship / shipped 对外 |
