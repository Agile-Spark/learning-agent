# 明镜 · RELEASE-1.0 · 切片 IMP-19e · D-07 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-19a～d 第一波（FZ-05 P 夹具＋FZ-04 报告骨架）；IMP-19e 抽检 |
| 结论 | **有条件通过（部分）**；**D-07 有条件部分关闭**（禁止全关）；**≠** FZ-05 总通过／发布签字 |

**硬句：** 独立复跑 FZ-05 P 列相关 pytest 绿；五栏结构诚实；T02／T03 仅「部分 P」与代码缺口表一致，勿抬高为全 P／总通过。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_classroom_fz05_uat_p.py tests/test_classroom_teach_graph_fz.py -q` | **23 passed, 1 skipped**（live 无钥；0.64s） |

未执行：全仓 `backend-quality.sh` 本波重跑（采信灵枢旁证 432p／35s）；有钥 live 冒烟；N 栏双人评阅；真 journal 总线序取证。

---

## 2. FZ-04 五栏结构抽检

对照冻结 §2.4；权威报告：`reviews/灵枢-RELEASE-1.0-切片IMP19-FZ05报告骨架.md`。

| 栏 | 冻结要求 | 报告填写 | 判定 |
| --- | --- | --- | --- |
| 1 · 硬约束 | Fake／Recorded 硬约束 100% P | **既有**引用 `test_classroom_teach_graph_fz.py`；**不重填**进栏 3 | **诚实** |
| 2 · T05／L3-R／限制帮助 | P；H4 | **既有** `t05.*`；**不重填**进栏 3 | **诚实** |
| 3 · UAT-T01～T04 正向 | FZ-05；P＋N 分列；硬约束／T05 **不得**填本栏 | P 结果表独立；N＝**待人工**；明示禁止栏 1／2 冒充 | **诚实** |
| 4 · 真实模型小样本 | 可追溯场景 ID | live 入口存在；**未代填通过**；N 仍待人工 | **诚实** |
| 5 · 依赖链路 AI-B4 | 与 Classroom 硬约束分列 | **未扩**；勿用课纲／画像顶替栏 3 | **诚实** |

**红线复核：** 硬约束／T05 **未**误填 FZ-05 栏 3；N 栏全文「待人工」；live 成功路径钉 `n_column=pending_human`／`fz05_total_pass=False`（`live_runner`＋`test_fz05_live_smoke_optional`）。

---

## 3. T01～T04 夹具与 P 缺口对账

### 3.1 夹具数（须 ≥3／场景 · 主路径＋边界）

| 场景 ID | 夹具数 | fixture_id | 报告判定 | 代码对账 |
| --- | --- | --- | --- | --- |
| `uat.t01_adaptive_explain` | 3 | `main_tutor_cite`／`boundary_fake_cite`／`boundary_explain_ok` | **P 子集绿** | `gaps=()`；路由／mode／citation → **一致** |
| `uat.t02_tool_read_practice` | 3 | `main_authorized_observe`／`boundary_forbidden_tool`／`boundary_fake_ref_after_tool` | **部分 P** | 夹具均挂 `T02.executed_receipt`（及 bind）；`no_executed` 钉占位 → **一致 · 勿抬全 P** |
| `uat.t03_teach_after_tool` | 3 | `main_observe_then_teach`／`boundary_mismatch_activity`／`boundary_cite_after_tool` | **部分 P** | `T03.journal_bus`／`consume_observation_nl`；mismatch 夹具钉 Guard 未绑 → **一致 · 勿抬全 P** |
| `uat.t04_help_then_explain` | 3 | `main_help_then_explain`／`boundary_tutor_skips_help`／`boundary_help_then_limited` | **P 子集绿** | Help 收据序＋`task_semantics` 门禁；Help 全接线未宣称 → **一致** |

`test_fz05_each_scenario_has_at_least_three_fixtures` 与 `test_fz05_capability_gaps_documented` 绿，强制缺口表非空。

### 3.2 `CAPABILITY_GAPS` ↔ 报告 §2

| 缺口 ID | fixtures.py | 报告 | 一致？ |
| --- | --- | --- | --- |
| `T02.executed_receipt` | 有 | 有 | **是** |
| `T02.tool_activity_receipt_bind` | 有 | 有 | **是** |
| `T03.journal_bus` | 有 | 有 | **是** |
| `T03.consume_observation_nl` | 有 | 有 | **是** |

### 3.3 评阅短注（IMP-19d）

`fz05_rubric_v0`：D1～D3、≥5 篇、双人、80%、总通过条件——**流程钉扎**；明示本波≠当场评完／≠总通过。与冻结 §2.5 对齐。

---

## 4. D-07 裁定

| ID | 判定 | 说明 |
| --- | --- | --- |
| **IMP-19a** | **有条件绿** | 每场景 ≥3 Fake／Recorded；T01／T04 P 子集绿；T02／T03 **部分 P** |
| **IMP-19b** | **绿** | 五栏骨架落盘；硬约束／T05 未进栏 3；N＝待人工 |
| **IMP-19c** | **绿（入口）** | 无钥 skip；成功亦不写 N 通过 |
| **IMP-19d** | **绿（流程）** | 评阅短注就绪；≠ 人工评完 |
| **IMP-19e** | **有条件通过（部分）** | 测绿＋结构／缺口诚实 |
| **D-07** | **有条件部分关闭** | **禁止全关**；第一波＝P 夹具＋报告骨架；全量 P／N／总通过属第二波 |

---

## 5. 第二波建议（非本波宣称）

1. **工具收据**：补 `executed` 业务收据；Guard 双向绑 `tool_activity`↔收据 → 解除 T02 全量 P 阻塞
2. **T03 journal**：权威 journal 总线序取证（玄武接线后）→ 解除 `T03.journal_bus`
3. **N 栏人工**：按 `fz05_rubric_v0` 每场景 ≥5 篇双人评；金标 2 篇；禁止脚本代填通过
4. **live**：有钥小样本进栏 4 可追溯证据；仍不得自动改写 N＝通过
5. **Help 全接线**（T04 增强）：Command 表／权威总线（可选，非当前 P 子集 blocker）

---

## 6. 明确未宣称

FZ-05 总通过 · 四场景 P＝100% · N≥80% · 发布／演练签字 · 硬约束／T05 冒充正向栏 · MAP-06 · Compose DRILL 真机 · 全仓 Hook 本波重跑

---

## 7. 覆盖空白／遗留风险

- T02／T03 工具链未达冻结「业务收据／journal 序」全量 P → 抬高口径＝质量事故
- Help 仍为图内占位；权威 journal 总线序未取证
- N 栏零人工样本；live 本环境未跑有钥路径

---

## 8. 下一步唯一动作

**北辰：** 问用户 — D-07 第二波（工具收据／N 人工／live）／MAP-06／或暂停。
