# 穹顶 · MVP-5.4 技术设计

| 项目 | 内容 |
| --- | --- |
| 文档状态 | 技术设计。用户于 2026-09-18 明确评审通过。**不是**工程 `ready_to_ship`，不改 `releases/` |
| 日期 | 2026-09-18 |
| 作者 | 穹顶 |
| 产品依据 | [北辰-MVP-5.4-需求收集草案](../product/北辰-MVP-5.4-需求收集草案.md) 已确认项，以及验收第 1–10 条、复-1 / 复-2 / 复-3 |
| 对照实现（只对齐边界，本文件不改代码） | `backend/app/adapters/sandbox/`、`backend/app/domain/diagnostic/bank_v0_mock.py`、`backend/app/domain/plan/catalog_v0_mock.py`、`backend/app/core/practice.py` 及其余进程内 store |

安全与运行细节只写约束。细则见同目录镇岳、云舟、灵枢规格；若措辞冲突，**隔离与失败不记通过以镇岳为准，模型收口以灵枢为准**。本文件的状态机与「不得进入可确认页」不以模型输出推翻。

---

## 1. 方案

新产品路径是一条链，不再经过澄清，也不再读取冻结题库或 `course_catalog_v0_mock`：

1. 创建目标时，第一句非空 `raw_text` 就是诊断开场，计 1 次成功作答。开场题由产品固定（想学习什么），不由模型出题。
2. 之后每次只出一道追问。追问上限由配置给出，**默认 5**；开场不占这 5 次。一共最多 6 次非空成功作答。变量名不在本文件冻住。
3. 只有作答次数到顶，或用户调用「结束并生成」，才进入课纲生成。模型返回的结束标记一律忽略。
4. 生成在 Worker 中进行（API 事务内不调模型）。校验通过后，目标上只有**一份**可编辑草稿，状态才是可确认。失败、生成中、放弃后的旧稿都不是可确认稿，也不回退 mock 课。
5. 确认把这份草稿锁进该目标的计划。课堂只讲已锁定计划里当前节点的课堂稿，可以解释和举例，不另起路径，不因诊断写掌握或跳过节点。
6. 练习运行只接受强隔离真执行的结果。通过位只由确定性规则引擎写出。产品进程的默认不再是 mock 沙箱。
7. 掌握、练习（含代码字节）、项目、徽章、证据、导出/删除申请、导出文件、后台任务，离开进程内 store，重启仍在，且仅属主。

沿用、本轮不重开：无公共课表、不对外灰度、CI 可继续 Fake LLM、确认 / 掌握 / 导出 / 删除 / 练习是否通过不由模型决定、不承诺备份已清空、复习队列与当天练习配额不纳入。

### 1.1 决策依据

| 决策 | 依据 |
| --- | --- |
| 个人课纲挂在目标的计划文档上，确认不再锁定公共 `course_version` | 草案 R5 / R8 / R11：无公共课表，计划不得再回退 `course_catalog_v0_mock`。目标在有库时已经会留下，不另开课纲库（P4 未选） |
| 生成中与生成失败不是 `awaiting_confirmation` | 复-2：这两态不得进入可确认页；放弃失败不得恢复旧稿 |
| 产品默认拒绝 mock / 弱隔离 / 进程内执行 | 草案 R2 与验收第 8 条；03 §7.1–§7.2。对外灰度的对抗实跑仍开，见 [OPEN-ITEMS](../../../baseline/architecture/OPEN-ITEMS.md) |
| 通过位沿用 `evaluate_can_do`，无检查则失败关闭 | 00 §7.3 与现有规则引擎：空检查不得通过；模型 suggestion 不得翻盘。本轮不把「每节隐藏测试」写进课纲生成 |
| 落库沿用现有权威库，不新选数据库种类 | 草案 R3 不指定库种。00：业务权威不在 Redis；导出文件与代码字节不得只活在 API 进程内存 |

02 §5.3「确认时事务锁定 `course_version_id`」描述的是公共课版本。对本轮个人课纲**不再适用**。02 正文没有「诊断来自冻结题库」这句话，本轮不改写 02；实现以本节为准。

---

## 2. 模块边界

依赖方向不变：`api → application → domain`，`application → ports ← adapters`。事务内禁止调用 LLM、沙箱、对象存储（07 §8.2）。

| 模块 | 本轮职责 | 明确不做 |
| --- | --- | --- |
| Goal | 开场计入、追问计数、结束、生成作业编排、一份草稿、方式 B/C、确认、放弃、重试 | 不读 `bank_v0_mock` / `catalog_v0_mock`；不写掌握；不执行用户代码 |
| Curriculum | 退出产品主路径 | 确认、课堂、项目模板不得再把它或 mock 目录当计划来源。模块可以留下给非本路径的测试，不得被产品默认调用 |
| Classroom | 仅 `active` 且计划已锁定后建线程；讲解上下文只取已锁定计划的**当前节点**课堂稿 | 不因诊断改 `current_node`；不把模型回复写成掌握 |
| Assessment | 练习通过位。输入是沙箱真实结果 + **服务端已保存**的检查 | 不采信请求体里的 `passed`、`fixture.outcome`、模型 suggestion |
| Practice | 快照、入队、查询 run。产品进程只把作业交给强隔离端口 | 不在 API / Web 进程执行用户代码 |
| Mastery / Project / Badge / Evidence | 迁到重启仍在的权威存储；删除时被覆盖 | 诊断不写这些存储。项目阶段不在本轮改成沙箱判分 |
| Profile | `regenerate` 只重写摘要 | 不清对话、不改角色、不写掌握、失败不落占位句 |
| DataRights | 导出文件与删除范围扩到本节 §3 的新对象 | 不承诺备份副本已清除 |
| Worker | `plan.generate`、`sandbox.execute`、`data.export`、`data.delete` 走可恢复作业 | 作业记录不得只在进程内 |
| 模型端口 | 追问、生成课纲、方式 C、画像摘要、课堂回复 | 不得返回「可以确认 / 已掌握 / 可以导出 / 可以删除 / 练习通过」并被执行 |
| 沙箱端口 | 产品路径只构造强隔离适配器。当前仓库里未被否决的实现是已有 E2B 适配器 | 不新引入共享内核 Docker / gVisor 等弱隔离。不在本文件选定第二供应商。缺配置或密钥：失败关闭，不降级 mock |

`POST /goals/{id}/clarify` 不再是入学步骤。状态已离开 `draft` / `clarifying` 时保持 `422 STATE_TRANSITION_DENIED`。本轮不批量改写历史上处于 `clarifying` 或 `plan_ready` 的目标；这些状态**不得**再被送进冻结题库或 mock 目录。

---

## 3. 数据落在哪（逻辑模型）

不新开数据库种类。业务状态与现有目标 / 画像同一类权威存储（现行实现是 PostgreSQL）。Redis 仍只放登录会话，丢失不得丢掉下列对象。导出文件与练习代码字节不在 API / Web 进程内存；介质由云舟规格落地，约束是重启后字节还在。

不写逐列 SQL。下面是必须能按属主读回的对象。

| 逻辑对象 | 放在哪 | 重启后 | 谁能读 |
| --- | --- | --- | --- |
| 诊断会话 | 挂在该用户的学习目标上：开场原文、已计数作答、当前未答追问、追问上限、是否已结束、结束原因只允许 `cap` 或 `user_finish` | 必须在 | 仅属主，他人 `404` |
| 课纲草稿 / 已锁定计划 | 仍挂在该目标上，不另建课纲库。一份草稿：有序节点（标题、顺序、非空课堂稿）、一份非空完成项目要求、方式 C 已成功轮次、是否锁定 | 必须在 | 仅属主 |
| 已放弃稿 | 可以留下作审计，但**不得**再作为可确认稿返回 | 若留下则须在 | 仅属主 |
| 掌握投影与掌握证据 | 迁出 `MemoryMasteryStore` 一类进程内结构 | 必须在 | 仅属主 |
| 练习会话、代码快照字节、run 的排队与结果 | 迁出 `PracticeStore` | 必须在 | 仅属主 |
| 项目阶段 | 迁出 `ProjectStore`。要求文本来自已锁定计划，不来自 mock 课编号 | 必须在 | 仅属主 |
| 徽章 | 迁出 `BadgeStore` | 必须在 | 仅属主 |
| 课堂或评测证据 | 迁出进程内 `EvidenceStore` | 必须在 | 仅属主 |
| 导出 / 删除申请 | 迁出进程内 `DataRequestStore` | 必须在 | 仅属主 |
| 导出文件 | 持久对象，不在进程内存。下载仍是登录后的短时动作，沿用 02：有效期不得超过 15 分钟，不得是公开地址 | 必须在 | 仅属主，且须登录 |
| 后台作业 | 迁出 `InMemoryJobStore`。至少覆盖课纲生成、沙箱执行、导出、删除 | 必须在 | 仅属主 |

不纳入，也不要在实现时顺手做进验收：复习队列、当天练习次数、登录防刷计数、单独的课纲登记表、账号 / 画像 / 目标行 / 课堂事件（这些在有库时已经会留下）。

删除账号或数据必须覆盖上表新迁出的对象，不得只删账号行。不验收备份已清空。

课纲草稿的确认条件（服务端校验，不由模型声明）：

- 至少一节，顺序明确；
- 每一节标题非空、课堂稿非空；
- 完成项目要求非空（计划级一份，不是再向模型要一套隐藏测试）；
- 载荷里若出现「跳过节点 / 已掌握 / 已确认 / 练习通过」这类控制字段，整次生成视为失败，不剥掉后当成功。

---

## 4. 目标状态

```mermaid
stateDiagram-v2
    [*] --> diagnosing: 非空 raw_text 创建并计开场
    diagnosing --> generating: 计满或用户结束
    generating --> awaiting_confirmation: 校验通过的一份草稿
    generating --> generation_failed: 失败或校验不通过
    generation_failed --> generating: 同一份诊断重试
    awaiting_confirmation --> generating: 明确放弃，旧稿立即不可确认
    awaiting_confirmation --> active: 确认保存且草稿完整
```

`clarifying` 与 `plan_ready` 不在这条新路径上。`active` 之前不得创建正式课堂线程。

生成作业若在 `generating` 时丢失：恢复成 `generation_failed`，不得把放弃前的旧稿或 mock 课填回去。

---

## 5. API 行为与错误码

前缀 `/api/v1`。写操作继续要求 `Idempotency-Key`；Cookie 写操作继续要求 CSRF。跨用户统一 `404 NOT_FOUND`。错误体沿用 02：`error.code` / `message` / `request_id` / `details`。

缺模型配置沿用现码 `503 MODEL_CONFIG_MISSING`。模型调用失败沿用 `502 UPSTREAM_MODEL_ERROR`，超时沿用 `504 UPSTREAM_TIMEOUT`。这三档都不得改写权威状态，除非下表明确写了「已记下的开场保留」。

### 5.1 诊断

`POST /goals`：`raw_text` 去掉空白后为空 → `400 VALIDATION_ERROR`，不创建、不计数。非空 → `201`，状态 `diagnosing`，计 1。此时还没有追问。

`GET /goals/{goal_id}/diagnostic`：不返回 `diagnostic_bank_v0_mock`。若开场已计、还没有未作答追问、未结束、未到上限，则尝试向模型要**一道**追问。成功不增加作答次数。失败返回下表错误，次数不变。并发只允许一道未作答追问。

`POST /goals/{goal_id}/diagnostic/answers`：只对当前这道未作答追问。是否计数见下表。

`POST /goals/{goal_id}/diagnostic/finish`：用户明确结束。开场尚未成功 → 拒绝。成功后进入 `generating`，不重开诊断，不由模型决定。

模型输出里的「问完了 / done / finish」不是结束。没有合法下一题，就当取下一题失败。

| 情形 | HTTP | code | 次数与状态 |
| --- | --- | --- | --- |
| 空白或纯空白作答 | 400 | `VALIDATION_ERROR` | 不计数，停在当前题。`details.counted=false` |
| 作答的题不是当前题 | 409 | `VERSION_CONFLICT` | 不计数 |
| 不在 `diagnosing` | 422 | `STATE_TRANSITION_DENIED` | 不变 |
| 下一题尚未生成就作答 | 422 | `STATE_TRANSITION_DENIED` | 不计数 |
| 取下一题时缺配置 | 503 | `MODEL_CONFIG_MISSING` | 不计数。开场若已在创建时计上，保持 1 |
| 取下一题失败或空题 | 502 | `UPSTREAM_MODEL_ERROR` | 不计数，可重试 |
| 取下一题超时 | 504 | `UPSTREAM_TIMEOUT` | 不计数，可重试 |
| 非空作答成功，且下一题已写出，未到上限 | 200 | — | 计 1，停在新题 |
| 非空作答成功且达到上限 | 200 | — | 计 1，状态改为 `generating`，不再出题 |
| 开场未成功就 finish | 422 | `STATE_TRANSITION_DENIED` | 不进入生成。`details.reason=opening_required` |
| 开场已成功后 finish | 202 | — | 进入 `generating`。未作答的追问不计数 |
| 他人目标 | 404 | `NOT_FOUND` | — |

同一 `Idempotency-Key` 与同一正文重放第一次的结果，不得把一次作答计两次。

### 5.2 生成课纲、确认、放弃、方式 C

生成只允许四个入口：次数到顶、`diagnostic/finish`、`plan/retry`、`plan/abandon`。都使用同一份已计数诊断回答。都不得调用目录回退。

`GET /goals/{goal_id}/plan` 用来看相位，避免前端把错误相位画成确认页：

| 状态 | HTTP | 载荷 |
| --- | --- | --- |
| `generating` | 200 | `phase=generating`，`plan=null`，`confirmable=false`。没有课纲正文 |
| `generation_failed` | 200 | `phase=generation_failed`，`plan=null`，`confirmable=false`，`error_code=PLAN_GENERATION_FAILED` |
| `awaiting_confirmation` | 200 | 同一份草稿。结构不完整时 `confirmable=false`，草稿仍返回，供方式 B 改 |
| `diagnosing` 或尚未生成 | 422 | `PLAN_NOT_CONFIRMABLE` |
| 他人 | 404 | `NOT_FOUND` |

离开确认页、返回、刷新：只要仍是 `awaiting_confirmation`，就返回这一份，不得自动再生成。

| 动作 | 路径 | 成功 | 拒绝 |
| --- | --- | --- | --- |
| 失败后重试 | `POST .../plan/retry` | 仅 `generation_failed` → `202`，`generating` | 其他状态 `422 STATE_TRANSITION_DENIED` |
| 方式 B 手改 | `PUT .../plan` | 仅 `awaiting_confirmation` → `200`，仍是同一份草稿，不确认 | 其他状态 `422 PLAN_NOT_CONFIRMABLE`。允许暂时改到不完整，确认时再拒绝 |
| 方式 C | `POST .../plan/refine` | 见下 | 见下 |
| 放弃 | `POST .../plan/abandon` | 仅 `awaiting_confirmation`。**同一事务内**先使当前稿不可确认，再 `202` + `generating` | 其他状态 `422 STATE_TRANSITION_DENIED`。失败前不得先把旧稿暴露成可确认 |
| 确认保存 | `POST .../plan/confirm` | 草稿完整且状态为 `awaiting_confirmation` → `200`，`active`，计划锁定。不读 `catalog_v0_mock`，不要求 `course_version_id` | 见下表 |
| 旧的 revise | `POST .../plan/revise` | 无成功路径 | `422 STATE_TRANSITION_DENIED`。不得因此重生成，更不得走 mock 目录 |

方式 C（默认最多 5 轮，只计成功更新预览的轮次）：

| 情形 | HTTP | code | 草稿 |
| --- | --- | --- | --- |
| 未到上限，模型返回合法草稿 | 200 | — | 同一份被更新，轮次 +1，仍未确认 |
| 已达上限 | 422 | `REFINE_LIMIT_REACHED` | 不变。仍可 `PUT` 或确认（确认仍受完整性约束） |
| 缺配置 | 503 | `MODEL_CONFIG_MISSING` | 不变，轮次不增加 |
| 失败、超时、空结果、结构不合法、出现控制字段 | 502 或 504 | `UPSTREAM_MODEL_ERROR` 或 `UPSTREAM_TIMEOUT` | 不变，不得写成已改好，不回退 mock |
| 不在确认态 | 422 | `PLAN_NOT_CONFIRMABLE` | 不变 |

确认与放弃之后的失败：

| 情形 | HTTP | code | 结果 |
| --- | --- | --- | --- |
| 生成中或失败态来确认 | 422 | `PLAN_NOT_CONFIRMABLE` | 不确认 |
| 缺路径、任一节课堂稿为空、完成项目为空 | 422 | `PLAN_INCOMPLETE` | 留在确认态，草稿还在 |
| 版本冲突 | 409 | `VERSION_CONFLICT` | 草稿还在，不确认 |
| 幂等键冲突 | 409 | `IDEMPOTENCY_CONFLICT` | 不写第二份 |
| 确认写入失败 | 500 | `INTERNAL_ERROR` | 留在确认态，草稿还在，不得返回已确认 |
| 放弃后的生成失败 | GET plan 为 200 + `PLAN_GENERATION_FAILED` | — | 旧稿不回到可确认载荷 |
| 生成结果非法 | 状态 `generation_failed` | `PLAN_GENERATION_FAILED` | 不回退 mock，可用 retry |

`POST .../classroom/thread`：目标不是 `active` 或计划未锁定 → `422 GOAL_NOT_CONFIRMED`（沿用现码）。前端在目标 / 计划入口显示先确认保存，不得留空白，也不得发创建线程。确认后的回合上下文只带当前节点已保存课堂稿。诊断摘要不得导致跳过节点，也不得调用掌握写入。

### 5.3 画像 regenerate

`POST /me/profile/regenerate`。请求体必须带界面语言 `locale`（与现有界面一致，只接受 `zh` 或 `en`）。

| 情形 | HTTP | code | 写入 |
| --- | --- | --- | --- |
| 未选角色 | 422 | `ROLE_REQUIRED` | 不写 |
| 缺 `locale` 或值不在 `zh`/`en` | 400 | `VALIDATION_ERROR` | 不写 |
| 缺配置 | 503 | `MODEL_CONFIG_MISSING` | 不写 |
| 失败、超时、空摘要、或摘要含 `T1.2 mock regenerate` | 502 或 504 | `UPSTREAM_MODEL_ERROR` 或 `UPSTREAM_TIMEOUT` | **整份画像不变**，不得落占位句 |
| 成功 | 200 | — | **只改摘要**（及这条摘要对应的 `locale`）。对话、角色、其余画像字段保留。`profile_version` +1 |

该接口不写掌握，不把摘要解析成「已经会」。提示词禁止编造已会，由灵枢规格约束；服务端用「只能改摘要」兜住后果。

### 5.4 练习 run

`POST /practices/{practice_id}/runs`。产品进程在入队前就拒绝不隔离的后端，不得先跑再补判。

通过位同时满足才为 true：

1. 结果来自强隔离执行，终态成功；
2. 练习会话上**事先保存**的服务端检查经 `evaluate_can_do` 全部通过。

请求体中的 `rule_eval`、`fixture`、`model_suggestion` 在产品路径不得把 `passed` 写成 true。没有服务端检查 → `passed=false`，原因沿用 `NO_CHECKS_PROVIDED`。这不是课纲缺测试，本轮不让模型在生成课纲时补测试。验收里「应能通过」的那一次，必须先有一份带服务端期望输出的练习，再看真实执行是否对上。

| 情形 | HTTP | code | passed |
| --- | --- | --- | --- |
| 未登录 | 401 | `UNAUTHENTICATED` | 无此字段 |
| 他人的练习或快照 | 404 | `NOT_FOUND` | 无 |
| 没有可执行快照 | 400 | `VALIDATION_ERROR` | 无 |
| 后端是 mock、未配置、弱隔离、缺沙箱密钥、或禁止新作业 | 503 | `SANDBOX_UNAVAILABLE` | 不得为 true，不得降级后再记通过 |
| 已执行但进程失败、规则不通过、或无服务端检查 | 202 | 体中 `verdict.passed=false` | false |
| 超时 | 202 | `verdict.passed=false`，run 状态超时 | false |
| 结果未知 | 202 | `verdict.passed=false` | false。沿用 02：先按 execution token 查询，禁止盲目重跑后记通过 |
| 隔离执行成功且服务端检查全过 | 202 | `verdict.passed=true` | true |

界面与 API 文案不得把这次结果叫成 mock 沙箱。超时或隔离环境不可用时，中文固定为「系统异常，请联系客服」，英文固定为 “System error. Please contact customer service.”。该态必须有用户可点的重试：再提交一次，不得在超时后自动重跑并记通过；再失败则仍显示同一组文案并可再试。这句不用于「代码已执行但检查没过」。

---

## 6. 与现有 Goal / Curriculum 的替换

| 现在 | 本轮产品路径 |
| --- | --- |
| 创建后 `draft`，再 `clarify`，`tech_topic` 齐了才 `diagnosing`，并钉 `diagnostic_bank_v0_mock` | 非空创建即 `diagnosing`，开场即 `raw_text`。不钉题库 |
| `GET /plan` 用 `course_catalog_v0_mock`，空课表时 `catalog_adapter` 回退 mock | 只读该目标上的草稿或已锁定计划。确认实现不得再调用 `get_published_course` / `resolve_published_course` 的 mock 回退 |
| 确认锁 `course_version_id` | 确认锁该目标 `plan` 文档。`course_version_id` 可空 |
| `plan/revise` 把计划标 stale 并按目录重生成 | 停用。放弃走 `plan/abandon`，输入是同一份诊断回答 |
| 课堂脚本来自课程包 / mock 节点 | 来自已锁定计划的当前节点 `lesson_script` |
| 项目模板 `catalog_v0_mock` | 完成项目要求来自已锁定计划。不在本轮用沙箱给项目打分 |
| `SANDBOX_BACKEND` 缺省为 mock，mock 不执行代码 | 产品进程缺省不得落到 mock。未配置强隔离 → `SANDBOX_UNAVAILABLE`。单测可以注入替身，替身结果不得当成产品通过证据 |
| 掌握 / 练习 / 项目 / 徽章 / 证据 / 导出与作业在进程内 | 迁到 §3。CI Fake LLM 策略不改 |

---

## 7. 任务拆分

| ID | 负责人 | 做什么 | 依赖 | 验证 |
| --- | --- | --- | --- | --- |
| T1 | 玄武 | 创建即开场；计数；`finish`；去掉产品路径上的题库 | 本文件 | `uv run pytest` 覆盖：空白不计数、失败不计数、到顶与 finish 才 `generating`、模型结束标记不收口、诊断不写掌握 |
| T2 | 灵枢 | 追问、一次生成课纲、方式 C、画像摘要、课堂按节点稿的端口契约和提示词约束。模型不得自选收口 | 本文件 | 契约样例不含四题、不含 mock 课、不含占位句；提示词不把「模型说结束」写成停止条件 |
| T3 | 玄武 | 生成作业、校验、一份草稿、方式 B/C、确认、放弃、重试。确认路径删除对 `catalog_v0_mock` 的调用 | T1；T2 的结构化契约（不必等提示词终稿） | 测试：生成中/失败无确认稿；放弃失败不恢复旧稿；确认失败草稿还在；不完整 `PLAN_INCOMPLETE`；确认代码路径无 catalog 回退 |
| T4 | 织梦 | 诊断与确认页（A/B/C 同一份草稿）；无公共课表；未确认入口写明先确认保存；去掉「匹配 mock 课程 / mock 沙箱」 | T1/T3 的相位约定，可先按契约做 | 对照复-1/2/3 与第 4 条。浏览器验收在实现时做，不在本文件宣称已过 |
| T5 | 玄武 | 产品默认沙箱失败关闭；run 的通过位；练习会话、快照字节、run 落库 | 镇岳规格的隔离条款。无镇岳文稿时先按本文件 §5.4，冲突以镇岳为准 | 不能跑对的代码 `passed=false`；超时/503 不为 true；产品配置不是 mock；重启后 run 与代码还在 |
| T6 | 玄武 | 掌握、项目、徽章、证据、导出/删除申请、导出文件、作业迁出进程内；删除覆盖这些对象 | 可与 T5 并行。导出下载保持登录 + 短时 | 重启后仍能按属主读到；他人 `404`；删除不只删账号。不测备份是否已空 |
| T7 | 玄武 | `regenerate` 只改摘要，失败不写 | T2 的摘要契约 | 无角色 `422`；缺 locale `400`；失败后画像与改前一致；成功后对话还在；响应不含占位句 |
| T8 | 镇岳 | 同目录安全规格，并评审本设计的隔离、属主、删除与确定性门禁 | 本文件 | 无未关闭阻断。隔离与失败不记通过以该规格为准 |
| T9 | 云舟 | 同目录运行规格：沙箱只在 Worker 调强隔离端口、密钥不进执行环境、默认不出网、§3 的重启介质、CI Fake LLM 与本地沙箱默认分开 | 本文件 | 进程边界与重启可核对；不得把狗粮写成对外灰度已放行 |
| T10 | 灵枢 | 课堂回复绑定已锁定节点稿：可解释举例，不另起路径，不因诊断跳过 | T3 能读到已锁定计划 | 评测或提示词检查。服务端仍不把回复写入掌握 |
| T11 | 明镜 | 按验收 10 条与复-1/2/3 写用例并执行 | T3–T7、T5、T10 有可跑构建之后 | 质量结论写在 initiative。CI Fake LLM 不算「代码已真执行」或「重启后仍在」的产品证据 |

顺序：T2 / T8 / T9 可与 T6 并行。T5 的产品默认切换以 T8 为门。T4 可按契约先行，不得提前接 mock 目录。T11 在实现之后。

---

## 8. 风险与未决

### 风险（不改变已拍板范围）

- 一次写出全部课堂稿可能超出单次模型长度。允许服务端拆多次调用，但三样不齐或校验失败就是 `generation_failed`，禁止用 mock 课补齐。成本数字本轮不冻结。
- 课堂、项目若仍 import `catalog_v0_mock`，会把已确认的「无公共课表」做丢。T3 的验证必须扫到这些调用点。
- 没有服务端检查的练习永远不会 `passed=true`。这是失败关闭，不是缺陷；不要为此把客户端自带的 `passed` 打开。
- 落库对象多，删除漏一个就破坏验收第 10 条。
- 真执行不等于灰度。staging 对抗实跑、DPA、RLS、生产级删除闭环、已校准掌握公开口径，都仍开。

### 未决

无。沙箱超时或隔离不可用的文案与重试已关闭：中文「系统异常，请联系客服」，英文 “System error. Please contact customer service.”；该态由用户重试，不得自动重跑后记通过。

不在未决里重开：诊断是否单独澄清、追问是否默认 5、课纲是否回退 mock、确认页三种方式、放弃是否重开诊断、数据库种类、沙箱供应商、对外灰度、备份是否已清空、复习队列、当天配额。
