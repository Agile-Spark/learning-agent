# 灵枢 · MVP-5.3 需求评审（N-05 焦点）

| 项目 | 内容 |
| --- | --- |
| 角色 | 灵枢（AI 应用工程师） |
| 日期 | 2026-09-18 |
| 阶段 | 需求评审（`in_review`） |
| 焦点 | **N-05** 真钥狗粮与非 Fake 痕迹口径 |
| 对照 | [需求收集草案](../product/北辰-MVP-5.3-需求收集草案.md) · [OPEN-ITEMS N-05](../../../baseline/architecture/OPEN-ITEMS.md) · [5.1 狗粮步骤](../../../releases/MVP-5.1/specs/玄武-MVP-5.1-W3-真LLM狗粮步骤.md) · [5.2 产品 UAT](../../../releases/MVP-5.2/reviews/北辰-MVP-5.2-产品UAT.md) |
| **结论** | **通过（有条件）** — N-05 产品狗粮签字口径可测；建议按下表固化「非 Fake」机读痕迹与简表字段后由北辰持钥签字 |

> 本评审**不**要求工程 `ready_to_ship`、**不**要求对外灰度、**不**改 STATUS、**不**改代码。Judge / 沙箱保持 Fake/mock 不阻断 N-05。

---

## 1. 结论摘要

| 维度 | 判定 | 说明 |
| --- | --- | --- |
| 产品狗粮签字（不必 ready_to_ship） | **同意** | 与 5.1 未执行真钥 DF、5.2 UAT 用 Fake 的缺口对齐；本轮只关闭「真钥正式签字」产品债 |
| 路径充分性（≥5.2 UAT 等价） | **充分** | 冻结「画像 Chat + 课堂 `teaching_reply`」覆盖 5.2 主学习链路上的两条真 LLM 面；不必复跑 N-02 确认 / N-03 恢复 / N-04 进度（那些不依赖 live 模型） |
| 「非 Fake」可判定性 | **可判定（需口径）** | 现有 API/元数据已有机读字段；须避免仅凭「文案看起来像 AI」签字 |
| Fake 默认策略边界 | **清晰且应保持** | CI/`APP_ENV=test` → Fake；本地默认 `live` 且缺钥 **503 `MODEL_CONFIG_MISSING`**（禁止静默回退 Fake） |
| 工程 ready_to_ship | **本轮不做** | 与冻结 R4 一致；签字 ≠ 发布宣称 |

**一句话**：N-05 可按「北辰持钥跑两条 live 路径 + initiative 简表记机读痕迹 + 产品签字」收口；灵枢建议的痕迹标准见 §3，简表字段见 §2。

---

## 2. 建议简表字段（initiative 证据）

建议落在 `docs/initiatives/MVP-5.3/notes/` 或 `reviews/` 下一页「N-05 狗粮简表」（由北辰持钥填写；**密钥永不入库**）。

| 字段 | 必填 | 填写说明 |
| --- | --- | --- |
| `date` | 是 | 签字日期（ISO：`2026-09-xx`） |
| `signer` | 是 | 北辰 / 产品侧持钥人 |
| `env.gateway_mode` | 是 | 运行时须为 **`live`**（显式 `MODEL_GATEWAY_MODE=live` 或本地非 test 默认 live） |
| `env.model_name` | 是 | 所用 `MODEL_NAME`（或角色覆盖名）；**禁止**写 API Key |
| `env.provider` | 建议 | 如 `openai_compatible` + base_url 主机名（无 query/密钥） |
| `path.profile_chat` | 是 | 步骤摘要：登录 → 选角色 → 画像 Chat ≥1 轮成功 |
| `path.teaching_reply` | 是 | 步骤摘要：有 active 目标 → 进课堂 → ≥1 轮 turn 成功（含 decide+reply） |
| `trace.profile` | 是 | 见 §3.1；至少抄录 `model.model_policy_ref` + 文案否定项 |
| `trace.classroom` | 是 | 见 §3.2；至少抄录 `decision.raw_model_ref` 和/或 `debug_context.model_policy_ref` |
| `negative.fake_markers` | 是 | 勾选：无 `[fake]` / 无 `*_v0_fake` 成功路径 / 无 `fake://` 成功路径 |
| `out_of_scope` | 建议 | 注明：Judge/沙箱仍 Fake；未跑 ready_to_ship；未对外灰度 |
| `signoff` | 是 | 「产品狗粮通过」+ 姓名/日期 |

**不要求**进表：完整 Prompt、思维链、供应商原文、usage 明细截图、成本账单、评测集分数、工程 SLO。

---

## 3. 「非 Fake」痕迹判定标准

### 3.1 画像 Chat（主判据 · 机读优先）

成功路径 `POST /api/v1/me/profile/chat/turns`（或等价 UI 背后同一 API）：

| 级别 | 条件 | 判定 |
| --- | --- | --- |
| **P0 必过** | 响应 `model.model_policy_ref == "profile_chat_v0_live"` | 通过 |
| **P0 必过** | `assistant_message` **不以** `[fake]` 开头（Fake 固定前缀） | 通过 |
| **P0 必过** | 环境为 `live`；若故意拔钥再转，须 **503 `MODEL_CONFIG_MISSING`**（证明未静默 Fake）——可选补测，强烈建议至少做过一次 | 建议 |
| **P1 佐证** | `model.usage` 中 prompt/completion 至少一侧 **> 0**（Fake 固定 `TokenUsage(0,0,0)`） | 加分 |
| **否决** | `profile_chat_v0_fake` / `[fake]` / `raw_model_ref` 以 `fake://` 开头 却宣称 live 成功 | **Fail** |

### 3.2 课堂 `teaching_reply`（主判据 · 机读优先）

成功路径 `POST /api/v1/classroom/threads/{id}/turns`：

| 级别 | 条件 | 判定 |
| --- | --- | --- |
| **P0 必过** | `decision.raw_model_ref` **不以** `fake://` 开头；live 典型形如 `openai_compatible://<MODEL_NAME>:<provider_req_id>` | 通过 |
| **P0 必过（本地 DEV）** | 若响应含 `debug_context`（`APP_ENV` ∈ local/development）：`debug_context.model_policy_ref` 含 **`teaching_reply_v0_live`**（或至少非 `*_v0_fake`） | 通过 |
| **P0 必过** | `assistant_message` 非 Fake 模板形态：不以「针对你刚说的「…」：」+ 脚本 L0 占位 / 「收到你的回答「…」。我们先对照本节点目标检查一下。（占位）」为唯一成功标准 | 通过 |
| **P1 佐证** | 同节点两轮不同用户说法 → 回复差异**不仅**是回显用户原文（5.2 Fake 靠 echo；live 应有生成性差异，人工可辨即可） | 加分 |
| **否决** | `teaching_*_v0_fake` 出现在成功路径策略、或 `raw_model_ref` 为 `fake://teaching_*` 却签字 live | **Fail** |

> **痕迹采集提示**：正式构建可能无 `debug_context`（N-07 相关）。N-05 狗粮允许在 **DEV/local** 起服取 `debug_context.model_policy_ref`；若仅用正式构建，则以 `decision.raw_model_ref` + 文案否定 Fake 模板为主判据，并在简表注明。

### 3.3 明确不纳入「非 Fake」判定（避免误伤）

| 项 | 说明 |
| --- | --- |
| Judge / 沙箱 / 诊断题库 | 规格仍 Fake/mock；`judge_v0_fake` **不**否决 N-05 |
| CI / pytest | **必须**继续 `MODEL_GATEWAY_MODE=fake`；与狗粮 live **正交** |
| 5.2 产品 UAT 证据 | 当时 Fake；**不可**复用为 N-05 真钥签字 |
| 仅「感觉像真人」 | 不足；须至少一条 §3.1 / §3.2 机读字段 |

### 3.4 与 Fake 默认策略的边界（冻结建议）

| 场景 | 期望 MODE | N-05 关系 |
| --- | --- | --- |
| CI / `APP_ENV=test` | **fake** | 正式策略；狗粮不改 CI |
| 本地开发未设 MODE | **live**（缺钥懒失败） | 狗粮目标态 |
| 本地刻意 `MODE=fake` | fake | **不得**用于 N-05 签字证据 |
| `live` 缺 `MODEL_API_KEY` 等 | 业务调用 **503**，禁止静默 Fake | 缺钥可诊断仍有效；签字路径须配齐密钥 |
| 生产 `APP_ENV` | 禁止 `fake` 启动 | 本轮不做发布；仅作边界提醒 |

---

## 4. 狗粮路径充分性（对照 5.2 UAT）

| 5.2 UAT 相关面 | N-05 是否必跑 | 理由 |
| --- | --- | --- |
| 画像 Chat | **必跑** | 冻结；真 LLM 面 |
| 课堂多轮 / `teaching_reply` | **必跑**（≥1 轮 turn 即可；建议 2 轮便于 P1 差异） | 冻结；真 LLM 面 |
| 画像「确认保存」CTA | 不必 | 不依赖 live 模型 |
| 课堂恢复 / 进度条 | 不必 | 不依赖 live 模型 |
| B4 DEV 调试区 | 可选（便于抄 `model_policy_ref`） | 痕迹采集辅助；N-07 另验正式构建无 B4 |
| DF-02 `ROLE_REQUIRED` / DF-04 checking / DF-05 拔钥 | **非冻结必过**；DF-05 **强烈建议** | 强化「未静默 Fake」；不阻塞产品签字 |

对齐 5.1 剧本：N-05 最小 = **DF-01 + DF-03**（真钥）；其余可选。

---

## 5. 风险

| ID | 风险 | 等级 | 缓解 |
| --- | --- | --- | --- |
| R-L1 | 课堂正式构建无 `debug_context`，持钥人只看 UI 文案易误判 | 中 | 简表强制抄 `decision.raw_model_ref`；或 DEV 起服取 policy |
| R-L2 | 误在 `MODE=fake` 下签字（5.2 UAT 惯性） | 高 | 简表必填 `gateway_mode=live` + 否定 Fake 标记 |
| R-L3 | 密钥写入笔记 / 截图 / commit | 高 | 镇岳主责；灵枢要求简表只记 model 名与主机名 |
| R-L4 | 将 Judge Fake / CI Fake 误解为「系统仍全 Fake」 | 低 | 简表 `out_of_scope` 写明 |
| R-L5 | live 成本/限流导致狗粮中断 | 低 | 用小模型（如 mini）；控制回合；失败记笔记可改日重签 |
| R-L6 | 仅跑画像未跑课堂（或相反） | 中 | 两条路径均为 P0；缺一不可签字 |

---

## 6. 待确认（提交北辰 / 用户）

| # | 问题 | 灵枢建议默认 |
| --- | --- | --- |
| Q-L1 | N-05 是否要求至少一次「拔钥 → 503」作为签字附件？ | **建议做、不强制**（强化非静默 Fake；非冻结正文） |
| Q-L2 | 课堂痕迹是否允许「仅 DEV `debug_context`」作为充分证据？ | **允许**；正式构建则改用 `raw_model_ref` |
| Q-L3 | 是否要求同节点两轮可见差异（live）？ | **P1 加分，非 P0**（避免与 5.2 Fake echo 验收混淆） |
| Q-L4 | 简表落点：`notes/` 还是 `reviews/`？ | 建议 `notes/N-05-真钥狗粮简表.md`，签字后 reviews 可链过去 |

---

## 7. 流程 / Prompt / 评测（本轮）

| 项 | 本轮变更 |
| --- | --- |
| 流程 / Prompt | **无代码/Prompt 变更要求**；沿用 5.1 Gateway + 5.2 `teaching_reply@0.3.0` |
| 评测集与基线 | 不新开付费评测；CI 仍 Fake。产品签字以 §3 机读痕迹为准 |
| 指标 | 不设 SLO；可选笔记延迟/是否 429 |
| 降级 | live 失败 → 503/502 显式错误；**禁止**为签字临时改回 Fake 冒充成功 |
| 后续实验 | 下轮若要工程 ready_to_ship，再补固定 live 评测集与成本预算（超出 5.3） |

---

## 8. 交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | N-05 需求评审：非 Fake 痕迹口径、简表字段、路径充分性、Fake 边界 |
| 变更文件 | 本文件 |
| 验证 | 文档对照代码/5.1–5.2 规格；**未**跑真钥、**未**改代码 |
| 遗留风险 | 见 §5；待确认见 §6 |
| 下一角色 | **北辰**汇总各角色评审 → 征求用户意见；通过后实施序首项为 N-05 持钥狗粮 |
| 下一步动作 | 用户确认评审意见后，北辰按 §2–§3 执行狗粮并填简表签字 |

---

## 修订记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| 0.1.0 | 2026-09-18 | 首版：N-05 灵枢需求评审 |
