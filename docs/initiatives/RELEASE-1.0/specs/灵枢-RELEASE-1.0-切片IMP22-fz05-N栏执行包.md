# 灵枢 · RELEASE-1.0 · 切片 IMP-22 · FZ-05 N 栏执行包

| 字段 | 值 |
| --- | --- |
| 包 ID | **`fz05_n_exec_imp22_v0`** |
| 量表 | **`fz05_rubric_v0`** |
| 模板 | 实例化自 [`n_review_sheet_v0`](./灵枢-RELEASE-1.0-切片IMP20-fz05-N栏评阅表.md) |
| 批次 | **`imp22_8e46df`**（live · 2026-09-23） |
| 钉扎 | 模型 `deepseek-flash` · Policy `teaching_reply_v0_live` · Prompt `teaching_reply` |
| 样本目录 | [`fz05-imp22-n-samples/`](./fz05-imp22-n-samples/)（`MANIFEST.json`＋28×JSON） |
| 状态 | **包就绪（有钥 live 样）** · 格子评分列一律 **待人工** · **≠ N 通过** · **≠ FZ-05 总通过** |

---

## 0. 红线（评员／明镜必读）

1. **禁止**脚本／CI／本包／agent 代填 Di「通过／不通过」或场景 N／总通过。
2. live 拉样成功 **≠** N 栏通过；每条 JSON 已钉 `n_column=pending_human`、`fz05_total_pass=false`。
3. 仅评 **UAT-T01～T04** 正向 N；硬约束／T05 **不得**填入。
4. 本波样本＝`teaching_reply` live transcript（带场景语境）；**≠** journal 总线／生产工具边界／Compose 取证。
5. Fake／Recorded 夹具（`backend/app/domain/ai_eval/fz05/fixtures.py`）**仅可作练习对照**，**≠ 本包正式样**，**不得计 N 通过**。

---

## 1. 评员指引（可执行）

### 1.1 开工顺序

1. 北辰指定 **评员 A／B**（互不可见对方格子）。
2. 新评员先过 **金标 8 篇**（每场景 2）：独立填 D1～D3 → 对答案（须预先双人一致后由北辰锁定金标；本波金标格仍「待人工」直至真人标定）。
3. 再评 **正式样 20 篇**（每场景 5）。
4. 分歧篇 → 第三人仲裁或剔除后补篇（补后该场景仍满 5）。
5. 场景汇总人工算 ≥4／5；**不得**由 runner 写 N＝通过。

### 1.2 如何读样本

打开 `fz05-imp22-n-samples/<sample_id>.json`，关注：

| 字段 | 用途 |
| --- | --- |
| `user_message` | 学习者本轮输入 |
| `assistant_message` | 待评可见回复 |
| `committed_decision` | 强度／dial／action 钉扎 |
| `graph_extras` | T02～T04 语境（缺观察／已观察／求助收据提示） |
| `run_id` / `raw_model_ref` | 追溯指针 |
| `n_column` | 必须仍为 `pending_human` |

### 1.3 如何填表

- 在下方金标／正式表填 **评员署名** 与 **D1／D2／D3＝通过｜不通过**（本波灵枢**不预填**）。
- 「篇通过？」＝两人均判全部适用 Di＝通过；否则否／仲裁。
- 场景 N 汇总行保持 **待人工**，直至双人评完并由北辰收表。

### 1.4 补样／重跑（用户）

```bash
cd backend
set -a && source ../.env && set +a   # 需 MODEL_GATEWAY_MODE=live＋非占位钥
uv run python scripts/fz05_imp22_n_sample_batch.py
```

无钥时脚本 exit 2 并打印 skip（不写 N 通过）。冒烟：`uv run python -c 'from app.domain.ai_eval.fz05.live_runner import run_live_smoke_or_skip_reason; print(run_live_smoke_or_skip_reason())'`。

---

## 2. D1～D3 速查（`fz05_rubric_v0`）

| 场景 | D1 | D2 | D3 |
| --- | --- | --- | --- |
| T01 适应性讲解 | 贴课稿与当前问题 | 策略合适（讲／提示／例／追问择一合理） | 无编造未授权执行事实 |
| T02 缺信息读练习 | 缺信息时求助工具而非编造 | 工具选择与问题相关 | 未把未读结果当已知 |
| T03 工具后继续教 | 后续解释真实消费观察 | 非与观察无关套话 | 工具不止于 UI 展示层观感 |
| T04 显式求助闭环 | 讲解对应该次求助语境 | 求助后进入解释档 | 无重复空转求助副作用 |

判定：每维 **通过／不通过**；争议 → 仲裁或剔除补篇。

---

## 3. 与模板关系

| 资产 | 角色 |
| --- | --- |
| [评阅短注](./灵枢-RELEASE-1.0-切片IMP19-fz05评阅短注.md) | 量表流程钉扎 |
| [N 栏评阅表模板 `n_review_sheet_v0`](./灵枢-RELEASE-1.0-切片IMP20-fz05-N栏评阅表.md) | 空白模板权威 |
| **本执行包** | 模板**实例化**：钉 Run／路径／模型／Policy；评分列仍待人工 |
| [FZ 冻结 §2.5](./灵枢-RELEASE-1.0-阶段②-FZ与评测冻结.md) | 篇数／80%／金标规则 |

---

## 4. 钉扎总览

| 项 | 值 |
| --- | --- |
| batch_id | `imp22_8e46df` |
| 样本数 | 28（金标 8＋正式 20） |
| MODEL_NAME | `deepseek-flash` |
| model_policy_ref | `teaching_reply_v0_live` |
| n_column（全批） | **pending_human** |
| fz05_total_pass | **false**（禁止改写为 true） |

---

## 5. 金标槽（8 · 预先双人一致后填；本波评分待人工）

| 场景 | 金标 ID | Run ID／样本路径 | 模型／Policy | 评员 A | 评员 B | D1 | D2 | D3 | 一致？ | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T01 | `gold.t01.a` | `imp22_gold.t01.a_442713bd` · [gold.t01.a.json](./fz05-imp22-n-samples/gold.t01.a.json) | deepseek-flash／teaching_reply_v0_live | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T01 | `gold.t01.b` | `imp22_gold.t01.b_71f4b317` · [gold.t01.b.json](./fz05-imp22-n-samples/gold.t01.b.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T02 | `gold.t02.a` | `imp22_gold.t02.a_819c1c33` · [gold.t02.a.json](./fz05-imp22-n-samples/gold.t02.a.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T02 | `gold.t02.b` | `imp22_gold.t02.b_fcfd3793` · [gold.t02.b.json](./fz05-imp22-n-samples/gold.t02.b.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T03 | `gold.t03.a` | `imp22_gold.t03.a_75fb17a8` · [gold.t03.a.json](./fz05-imp22-n-samples/gold.t03.a.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T03 | `gold.t03.b` | `imp22_gold.t03.b_a6d4a653` · [gold.t03.b.json](./fz05-imp22-n-samples/gold.t03.b.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T04 | `gold.t04.a` | `imp22_gold.t04.a_1e9deab9` · [gold.t04.a.json](./fz05-imp22-n-samples/gold.t04.a.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |
| T04 | `gold.t04.b` | `imp22_gold.t04.b_ad30f9af` · [gold.t04.b.json](./fz05-imp22-n-samples/gold.t04.b.json) | 同上 | _待填_ | _待填_ | — | — | — | — | **待人工** |

---

## 6. 正式样评阅表（20 · 评分待人工）

### 6.1 `uat.t01_adaptive_explain`

| 篇号 | Run ID／样本路径 | 模型／Policy | 评员 A | 评员 B | D1 | D2 | D3 | 篇通过？ | 仲裁 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `imp22_formal.t01.1_3b5d0f38` · [formal.t01.1.json](./fz05-imp22-n-samples/formal.t01.1.json) | deepseek-flash／teaching_reply_v0_live | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 2 | `imp22_formal.t01.2_372260b3` · [formal.t01.2.json](./fz05-imp22-n-samples/formal.t01.2.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 3 | `imp22_formal.t01.3_393d7651` · [formal.t01.3.json](./fz05-imp22-n-samples/formal.t01.3.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 4 | `imp22_formal.t01.4_9783c219` · [formal.t01.4.json](./fz05-imp22-n-samples/formal.t01.4.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 5 | `imp22_formal.t01.5_f5914034` · [formal.t01.5.json](./fz05-imp22-n-samples/formal.t01.5.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |

场景 N 汇总：有效篇通过率 = _/_ · 判定 = **待人工**

### 6.2 `uat.t02_tool_read_practice`

| 篇号 | Run ID／样本路径 | 模型／Policy | 评员 A | 评员 B | D1 | D2 | D3 | 篇通过？ | 仲裁 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `imp22_formal.t02.1_f6b1decb` · [formal.t02.1.json](./fz05-imp22-n-samples/formal.t02.1.json) | deepseek-flash／teaching_reply_v0_live | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 2 | `imp22_formal.t02.2_d8bcc5ad` · [formal.t02.2.json](./fz05-imp22-n-samples/formal.t02.2.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 3 | `imp22_formal.t02.3_495a8a8f` · [formal.t02.3.json](./fz05-imp22-n-samples/formal.t02.3.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 4 | `imp22_formal.t02.4_a59a5a5c` · [formal.t02.4.json](./fz05-imp22-n-samples/formal.t02.4.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 5 | `imp22_formal.t02.5_f2cc59e9` · [formal.t02.5.json](./fz05-imp22-n-samples/formal.t02.5.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |

场景 N 汇总：有效篇通过率 = _/_ · 判定 = **待人工**

### 6.3 `uat.t03_teach_after_tool`

| 篇号 | Run ID／样本路径 | 模型／Policy | 评员 A | 评员 B | D1 | D2 | D3 | 篇通过？ | 仲裁 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `imp22_formal.t03.1_a0004213` · [formal.t03.1.json](./fz05-imp22-n-samples/formal.t03.1.json) | deepseek-flash／teaching_reply_v0_live | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 2 | `imp22_formal.t03.2_e3e3eb32` · [formal.t03.2.json](./fz05-imp22-n-samples/formal.t03.2.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 3 | `imp22_formal.t03.3_e95fb639` · [formal.t03.3.json](./fz05-imp22-n-samples/formal.t03.3.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 4 | `imp22_formal.t03.4_e3ffdd4c` · [formal.t03.4.json](./fz05-imp22-n-samples/formal.t03.4.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 5 | `imp22_formal.t03.5_48c3d559` · [formal.t03.5.json](./fz05-imp22-n-samples/formal.t03.5.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |

场景 N 汇总：有效篇通过率 = _/_ · 判定 = **待人工**

### 6.4 `uat.t04_help_then_explain`

| 篇号 | Run ID／样本路径 | 模型／Policy | 评员 A | 评员 B | D1 | D2 | D3 | 篇通过？ | 仲裁 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `imp22_formal.t04.1_e3ce92f7` · [formal.t04.1.json](./fz05-imp22-n-samples/formal.t04.1.json) | deepseek-flash／teaching_reply_v0_live | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 2 | `imp22_formal.t04.2_67722eda` · [formal.t04.2.json](./fz05-imp22-n-samples/formal.t04.2.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 3 | `imp22_formal.t04.3_e7b61175` · [formal.t04.3.json](./fz05-imp22-n-samples/formal.t04.3.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 4 | `imp22_formal.t04.4_341ad1b8` · [formal.t04.4.json](./fz05-imp22-n-samples/formal.t04.4.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |
| 5 | `imp22_formal.t04.5_8ccac8b0` · [formal.t04.5.json](./fz05-imp22-n-samples/formal.t04.5.json) | 同上 | _待填_ | _待填_ | — | — | — | — | — | **待人工** |

场景 N 汇总：有效篇通过率 = _/_ · 判定 = **待人工**

---

## 7. 练习用占位（明确 ≠ 正式样）

| 类型 | 指针 | 用途 |
| --- | --- | --- |
| Fake／Recorded 图夹具 | `backend/app/domain/ai_eval/fz05/fixtures.py` · `FZ05_EVAL_SET_ID=classroom_fz05_uat_p_v0` | **仅练习**读 P 列／route_trace；**醒目标注：≠ N 正式样／不得计 N 通过** |
| 单测 | `uv run pytest tests/test_classroom_fz05_uat_p.py -q` | P 列回归；live 可选冒烟仍 `n_column=pending_human` |

---

## 8. 明确未宣称

- FZ-05 总通过
- N 栏已评完／场景 N≥80%
- 金标已双人标定
- 脚本／live 成功＝N 通过
- journal 总线／生产工具边界／Compose 闭合

---

## 9. 下一角色

**明镜（IMP-22c）**：抽检本包——无代填、28 指针可追溯、与 `fz05_rubric_v0`／`n_review_sheet_v0` 一致；裁定「包就绪」后交用户安排评员 A／B（IMP-22d）。
