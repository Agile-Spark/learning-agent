# 灵枢 · MVP-5.3 · N-05 签字字段清单

| 项目 | 内容 |
| --- | --- |
| 文档状态 | **执行规格**（`in_progress`） |
| 作者 | 灵枢（AI 应用工程师） |
| 日期 | 2026-09-18 |
| 焦点 | N-05 真钥狗粮：须抄录字段、机读「非 Fake」判据、简表模板、否决条件、明镜无钥复核 |
| 权威输入 | [需求收集草案](../product/北辰-MVP-5.3-需求收集草案.md) · [评审汇总 A–G](../reviews/北辰-MVP-5.3-评审汇总.md) · [灵枢需求评审](../reviews/灵枢-MVP-5.3-需求评审.md) · [OPEN-ITEMS N-05](../../../baseline/architecture/OPEN-ITEMS.md) |
| 对齐口径 | **A**（机读痕迹）· **B**（北辰持钥 + 简表；不必 `ready_to_ship`）· **G**（禁密钥/Bearer/`.env` 全文） |

> 本页为 N-05 **签字采信**的字段与判据权威。不要求工程 `ready_to_ship`；不写业务代码；**全文禁止真实密钥示例**。

---

## 0. 一句话

北辰持钥跑通 **画像 Chat + 课堂 `teaching_reply`**（≥5.2 UAT 等价 LLM 面），在 initiative 简表抄录下表机读字段并签字；明镜无钥时只复核简表完整性与红线，不代持钥。

---

## 1. 狗粮路径须抄录的字段 / 证据

### 1.1 路径范围（P0 · 缺一不可）

| 路径 | API / UI 等价 | 最小成功标准 | 相对 5.2 UAT |
| --- | --- | --- | --- |
| **画像 Chat** | UI 画像对话；或 `POST /api/v1/me/profile/chat/turns` | ≥1 轮 user→assistant **成功**（HTTP 2xx） | 5.2 真 LLM 面；须 live |
| **课堂 `teaching_reply`** | UI 课堂回合；或 `POST /api/v1/classroom/threads/{id}/turns` | ≥1 轮 turn 成功（含 decide + reply） | 5.2 真 LLM 面；须 live |

**不必**为本签字重跑：画像「确认保存」、课堂恢复、目标进度、N-07 正式构建无 B4（另项）。  
**建议（非 P0）**：同节点第 2 轮不同说法，便于人工辨识生成性差异；一次「拔钥 → 503」证明未静默 Fake。

### 1.2 环境与路径摘要（简表必填）

| 字段 ID | 必填 | 抄录内容 | 示例形态（无密钥） |
| --- | --- | --- | --- |
| `date` | 是 | 签字日期 | `2026-09-18` |
| `signer` | 是 | 北辰 / 产品侧持钥人 | 姓名或花名 |
| `env.gateway_mode` | 是 | 运行时须为 **`live`** | `live`（显式 `MODEL_GATEWAY_MODE=live` 或本地非 test 默认 live） |
| `env.model_name` | 是 | `MODEL_NAME` 或角色覆盖名 | 模型名字符串 |
| `env.provider` | 建议 | 适配器 + base_url **主机名** | `openai_compatible` + `api.example.com` |
| `path.profile_chat` | 是 | 步骤摘要 | 登录 → 选角色 → 画像 Chat ≥1 轮成功 |
| `path.teaching_reply` | 是 | 步骤摘要 | active 目标 → 进课堂 → ≥1 轮 turn 成功 |
| `out_of_scope` | 建议 | 诚实边界 | Judge/沙箱仍 Fake；未跑 ready_to_ship；未对外灰度 |

### 1.3 机读痕迹（简表必填 · 对齐 A）

| 字段 ID | 来源路径 | 须抄录的值 | 采集提示 |
| --- | --- | --- | --- |
| `trace.profile.model_policy_ref` | 画像 turn 响应 `model.model_policy_ref` | 须为 `profile_chat_v0_live` | Network / 响应 JSON |
| `trace.profile.assistant_prefix_ok` | `assistant_message` | 记录「不以 `[fake]` 开头」= 是 | 否定项勾选即可，勿贴长文 |
| `trace.classroom.raw_model_ref` | turn 响应 `decision.raw_model_ref` | 完整字符串（脱敏引用，**非密钥**） | **正式构建主判据** |
| `trace.classroom.model_policy_ref` | DEV 时 `debug_context.model_policy_ref`（可选辅证） | 含 `teaching_reply_v0_live` 或非 `*_v0_fake` | 正式构建可无；简表注明「仅 raw_model_ref」或「DEV 辅证」 |
| `negative.fake_markers` | 两路径成功响应 | 勾选：无 `[fake]`；无成功路径 `*_v0_fake`；无成功路径 `fake://` | 见 §2 |

### 1.4 明确不要求抄录

完整 Prompt、思维链、供应商原始响应全文、usage 账单截图、API Key / Bearer / Cookie、`.env` 任何行、成本评测分数、工程 SLO。

---

## 2. 机读「非 Fake」判定（对齐 A）

### 2.1 画像 Chat

| 级别 | 字段 / 条件 | 通过 | 失败 |
| --- | --- | --- | --- |
| **P0** | `model.model_policy_ref` | `== profile_chat_v0_live` | `profile_chat_v0_fake` 或其它非 live |
| **P0** | `assistant_message` | **不以** `[fake]` 开头 | 以 `[fake]` 开头仍宣称 live |
| **P1** | `model.usage`（若有） | prompt/completion 至少一侧 **> 0** | 全 0 仅作疑点，不单独否决若 P0 已过 |
| **建议** | 故意拔钥再调 | **503 `MODEL_CONFIG_MISSING`**（未静默 Fake） | 拔钥仍 200 Fake 文案 → 否决该环境可信度 |

### 2.2 课堂 `teaching_reply`

| 级别 | 字段 / 条件 | 通过 | 失败 |
| --- | --- | --- | --- |
| **P0** | `decision.raw_model_ref` | **不以** `fake://` 开头；live 典型 `openai_compatible://<MODEL_NAME>:<provider_req_id>` | 以 `fake://` 开头却签字 live |
| **P0（DEV 辅）** | `debug_context.model_policy_ref`（若存在） | 含 `teaching_reply_v0_live`，或至少非 `*_v0_fake` | 成功路径出现 `teaching_*_v0_fake` |
| **P0** | 文案否定 | 非 Fake 固定模板作为**唯一**成功标准（不以「针对你刚说的「…」：」+ L0 占位 / 「收到你的回答「…」。我们先对照本节点目标检查一下。（占位）」冒充 live） | 仅靠 Fake 模板签字 |
| **P1** | 同节点两轮不同说法 | 回复差异不仅是回显用户原文 | 可选 |

> **正式构建无 `debug_context`**：以 `decision.raw_model_ref` + 文案否定为主判据，并在简表注明采集环境（DEV vs 正式）。

### 2.3 明确不纳入「非 Fake」否决

| 项 | 说明 |
| --- | --- |
| Judge / 沙箱 / 诊断 | `judge_v0_fake` 等 **不**否决 N-05 |
| CI / `APP_ENV=test` | **必须**继续 Fake；与狗粮 live **正交** |
| 5.2 产品 UAT 旧证据 | 当时 Fake；**不可**复用为本签字 |

### 2.4 综合通过条件（签字采信）

同时满足：

1. `env.gateway_mode = live`；
2. 画像 §2.1 全部 **P0** 通过；
3. 课堂 §2.2 全部 **P0** 通过（DEV 辅证或正式 `raw_model_ref` 二选一策略已在简表写明）；
4. `negative.fake_markers` 全部勾选为「无」；
5. 简表无 §4 禁止项（G）。

任一 P0 失败 → **不得**产品狗粮签字采信。

---

## 3. 简表模板（落点与字段）

### 3.1 落点

建议：`docs/initiatives/MVP-5.3/notes/N-05-真钥狗粮简表.md`（北辰持钥填写）。  
签字后可在 `reviews/` 增加一行链接；**本 specs 页为字段权威，简表为填写实例**。

### 3.2 模板骨架（复制到 notes）

```markdown
# N-05 真钥狗粮简表

| 字段 | 值 |
| --- | --- |
| date | YYYY-MM-DD |
| signer | （北辰 / 产品侧） |
| env.gateway_mode | live |
| env.model_name | （模型名；禁止密钥） |
| env.provider | （适配器 + 主机名；可选） |
| path.profile_chat | （步骤摘要） |
| path.teaching_reply | （步骤摘要） |
| trace.profile.model_policy_ref | profile_chat_v0_live |
| trace.profile.assistant_prefix_ok | 是（无 [fake] 前缀） |
| trace.classroom.raw_model_ref | （非 fake:// …） |
| trace.classroom.model_policy_ref | （DEV 辅：teaching_reply_v0_live / 或「正式构建未采集」） |
| negative.fake_markers | 无 [fake] / 无成功 *_v0_fake / 无成功 fake:// |
| out_of_scope | Judge/沙箱 Fake；未 ready_to_ship；未对外灰度 |
| signoff | 产品狗粮通过 · 姓名 · 日期 |

## 禁止项自检（G）
- [ ] 正文无 API Key / Token 原文（含截断半截）
- [ ] 无 `Bearer ` / `Authorization` 原文
- [ ] 无 `.env` 全文或密钥行粘贴
- [ ] 附件截图已遮罩密钥与 Cookie
```

### 3.3 禁止项（对齐 G · 违反否决采信）

| 禁止写入简表 / PR / 截图 / issue | 说明 |
| --- | --- |
| API Key / 供应商 Token 原文 | 含「截断证明」半截密钥 |
| `Bearer …` / `Authorization` 头原文 | 含 curl -v 原始头 |
| `.env` 全文或含密钥的行 | 含改名 `dogfood.env` 等 |
| Cookie / 会话原文 | 非本签字所需 |
| 完整供应商原始响应包 | 易夹带密钥或 PII |

允许：模型名、policy_ref、`raw_model_ref`、主机名、HTTP 状态码、错误码名（如 `MODEL_CONFIG_MISSING`）。

---

## 4. 缺钥 / Fake 否决条件

| 条件 | 处置 |
| --- | --- |
| `MODEL_GATEWAY_MODE=fake`（或等价）下跑出的「成功」 | **否决**用作 N-05 签字证据 |
| `live` 但缺钥，业务调用却 **200 + Fake 文案**（静默回退） | **否决**该环境；须先修复为 503 可诊断 |
| `live` 缺钥 → **503 `MODEL_CONFIG_MISSING`** | **符合**边界；但 **不能**据此签字「真钥狗粮通过」（仅证明缺钥可诊断） |
| 画像或课堂任一路径未跑通 / 缺抄录 | **否决**签字（两条均为 P0） |
| 成功路径出现 `fake://`、`*_v0_fake`、`[fake]` 前缀却宣称 live | **否决** |
| 简表 / PR / 截图出现 §3.3 禁止项 | **否决该次 N-05 采信**（G）；密钥须按镇岳流程轮换，本页不展开 |
| 仅「感觉像真人」、无 §2 机读字段 | **否决** |
| 复用 5.2 Fake UAT 截图 | **否决** |

---

## 5. 明镜无钥时：只复核简表完整性

对齐 **B**：持钥 = 北辰；明镜**不**要求本地配置真钥，**不**代跑 live 调用。

### 5.1 明镜复核清单（无钥可完成）

| # | 检查项 | 通过标准 |
| --- | --- | --- |
| M1 | 简表文件存在且落在 initiative 内 | `notes/`（或约定路径）有完整一页 |
| M2 | 必填字段齐全 | §1.2 + §1.3 无空缺；`date` / `signer` / `signoff` 有值 |
| M3 | 机读值形态合法 | 画像 `model_policy_ref` 字面为 `profile_chat_v0_live`；课堂 `raw_model_ref` **不以** `fake://` 开头（字符串检查） |
| M4 | 否定项已勾选 | `negative.fake_markers` 明确「无」三类 Fake 标记 |
| M5 | 路径两条均有摘要 | `path.profile_chat` 与 `path.teaching_reply` 均非空 |
| M6 | G 红线扫描 | 全文检索无典型密钥形态、`Bearer `、`.env` 块、疑似 Key 粘贴；截图说明已遮罩 |
| M7 | 范围诚实 | `out_of_scope` 或正文未宣称 `ready_to_ship` / 对外灰度 |
| M8 | 与本清单一致 | 未用「仅文案体感」替代机读字段 |

### 5.2 明镜不做（无钥边界）

| 不做 | 原因 |
| --- | --- |
| 重放 live API / 付费调用 | 无钥且非持钥职责 |
| 验证供应商侧真实计费 | 超出产品狗粮签字 |
| 因 CI Fake 绿而否决 N-05 | CI 与狗粮正交 |
| 因 Judge Fake 否决 | 规格允许 |

### 5.3 明镜结论口径

- **简表完整且红线通过** → 记录「N-05 证据形完整，采信依赖北辰签字与字段自洽」；可支持产品关闭 N-05（仍须北辰 `signoff`）。
- **缺字段 / 形态不符 / 触犯 G** → **不采信**该次签字；退回北辰补跑或改简表（若触犯 G 先按安全流程处理）。

---

## 6. 流程 / Prompt / 评测 / 风险 / 降级（灵枢交接）

| 项 | 本轮 |
| --- | --- |
| 流程 / Prompt 变更 | **无**代码与 Prompt 变更要求；沿用现网 Gateway + `teaching_reply` |
| 评测集与基线 | 不新开付费评测；CI 仍 Fake。产品基线 = 本页 §2 P0 |
| 指标结果 | 本规格页无实测；签字后由简表承载一次通过痕迹 |
| 风险 | 正式构建无 `debug_context` 误判；`MODE=fake` 惯性签字；密钥写入文档（见 §4） |
| 降级 | live 失败须显式 5xx/业务错误；**禁止**为签字临时改 Fake 冒充成功 |
| 后续实验 | 若下轮要工程 `ready_to_ship`，再补固定 live 评测集与成本预算（超出 5.3） |

---

## 7. 交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | N-05 签字字段清单：路径证据、机读判据（A）、简表模板（B/G）、否决条件、明镜无钥复核 |
| 变更文件 | 本文件；[specs/README.md](./README.md) |
| 验证 | 对照草案 R4/R7/R8、汇总 A/B/G、灵枢/镇岳评审；**未**跑真钥、**未**改代码 |
| 未执行检查 | 真钥狗粮实跑（待北辰） |
| 遗留风险 | 见 §6；简表实例尚未创建 |
| 下一角色 | **北辰**按本清单持钥狗粮并填 `notes/N-05-真钥狗粮简表.md`；**明镜**无钥复核 §5 |
| 下一步动作 | 北辰执行 N-05 → 明镜复核 → 再进入 N-07 |

---

## 修订记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| 0.1.0 | 2026-09-18 | 首版：N-05 签字字段清单（A/B/G 全量采纳后落盘） |
