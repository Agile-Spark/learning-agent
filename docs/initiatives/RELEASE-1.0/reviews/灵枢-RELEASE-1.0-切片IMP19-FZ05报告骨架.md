# 灵枢 · RELEASE-1.0 · 切片 IMP-19／20 · FZ-05／FZ-04 报告骨架

| 字段 | 值 |
| --- | --- |
| 作者 | 灵枢 |
| 日期 | 2026-09-23 |
| 范围 | IMP-19a～d · IMP-20a～e · FZ-05 **P 列第二波**＋FZ-04 五栏骨架 |
| 结论 | **D-07 第二波推进**（T02／T03 Fake P 升级；N 栏流程可执行；**仍 ≠** FZ-05 总通过） |
| 硬句 | **≠ FZ-05 总通过**；**≠** 发布绿；硬约束／T05 **不得**填栏 3；**禁止** `observed` 冒充 `executed` |

依据：[阶段② FZ 冻结](../specs/灵枢-RELEASE-1.0-阶段②-FZ与评测冻结.md) §2.4～2.5；夹具：`backend/app/domain/ai_eval/fz05/`；测：`tests/test_classroom_fz05_uat_p.py`。

---

## 0. 本波边界

| 做 | 不做／不宣称 |
| --- | --- |
| Fake／Recorded **`status=executed`**＋可测副作用记录（IMP-20a） | 生产沙箱真工具链＝全量 P |
| Guard `tool_activity`↔收据双向绑定（IMP-20b） | 把 observed 改名冒充 executed |
| T03 图内序取证（route_trace／收据／Part）（IMP-20c） | 权威 journal 总线已取证 |
| N 栏评阅表模板＋金标占位（IMP-20d） | 代填 N 通过／当场双人评完 |
| 更新本报告 P 列＋`CAPABILITY_GAPS` 诚实收敛（IMP-20e） | FZ-05 总通过 |

---

## 1. FZ-04 五栏骨架

### 栏 1 · Fake／Recorded 硬约束（须 100% P）

| 状态 | 说明 |
| --- | --- |
| **既有** | `tests/test_classroom_teach_graph_fz.py`（FZ-01／02 子集）；≠ 本栏计入 FZ-05 |
| 本波 | **不重填**；引用既有绿即可 |

### 栏 2 · T05／L3-R／限制帮助（P；H4）

| 状态 | 说明 |
| --- | --- |
| **既有** | `t05.task_required_limited` 等；假事实＝0≠短语 |
| 本波 | **不重填**；安全失败≠limited 红线维持 |

### 栏 3 · UAT-T01～T04 正向（FZ-05；P＋N 分列）

> **禁止**将栏 1／2 或 T05 结果写入本栏。

#### 3.1 P 列结果表（程序可证 · IMP-20）

| 场景 ID | 夹具数 | P 覆盖（现图诚实） | 缺口 | 本波判定 |
| --- | --- | --- | --- | --- |
| `uat.t01_adaptive_explain` | 3 | 路由／`response_mode`／Policy；可见提交；citation→权威 ref | — | **P 子集绿** |
| `uat.t02_tool_read_practice` | 3 | 授权工具 → Fake **`executed`** 业务收据＋副作用账本；`tool_activity`↔收据 Guard 绑定；拒未授权；无假 ref | 生产真工具链（`T02.production_tool_boundary`） | **P 子集绿**（Fake 路径） |
| `uat.t03_teach_after_tool` | 3 | `observe→reply→commit` 序可取证；收据／Part 一致；mismatch tool_activity 剥离；假 cite 拒 | 权威 journal 总线（`T03.journal_bus`）；NL 消费观察＝N | **P 子集绿**（图内序） |
| `uat.t04_help_then_explain` | 3 | Help 收据先于讲解；`task_semantics` 门禁；limited 剥离执行事实 | Help Command 表未全接线（图内占位） | **P 子集绿** |

夹具 ID 清单：`uat.t01.main_tutor_cite` …（见 `fz05/fixtures.py` `all_fixture_ids()`；评测集版本 `0.2.0`）。

#### 3.2 N 栏（人工／小样本）

| 场景 | 篇数目标 | 评阅 | 本波填写 |
| --- | --- | --- | --- |
| T01～T04 各 | ≥5 篇独立 Run | 双人 · `fz05_rubric_v0` · ≥80% | **待人工** |
| 金标 | 每场景另 2 篇 | 新评员先过金标 | **待人工** |

可执行表模板：[灵枢-RELEASE-1.0-切片IMP20-fz05-N栏评阅表.md](../specs/灵枢-RELEASE-1.0-切片IMP20-fz05-N栏评阅表.md)（格子全部钉「待人工」；**禁止**代填通过）。

**live 冒烟（IMP-19c／20e）：** 有钥可跑 `test_fz05_live_smoke_optional`；成功 **仅**记栏 4 可追溯证据，**不得**改写本表 N＝通过。

### 栏 4 · 真实模型小样本

| 状态 | 说明 |
| --- | --- |
| 入口 | `app.domain.ai_eval.fz05.live_runner`；无钥 → skip |
| 本波 | **未代填通过**；可与栏 3 场景 ID 追溯，但 N 仍「待人工」 |

### 栏 5 · 依赖链路「业务不倒退」冒烟（AI-B4）

| 状态 | 说明 |
| --- | --- |
| 本波 | **未扩**；与 Classroom 硬约束分列；勿用课纲／画像成功顶替本报告栏 3 |

---

## 2. 能力缺口表（诚实收敛 · IMP-20）

| 缺口 ID | 状态 | 含义 |
| --- | --- | --- |
| `T02.executed_receipt` | **已关（Fake）** | Fake／Recorded 可发 `executed`＋`side_effect`／`fake_side_effects` 账本 |
| `T02.tool_activity_receipt_bind` | **已关** | Guard 校验 `tool_activity.tool_name` ↔ 匹配收据；无收据／假名 → 剥离 |
| `T02.production_tool_boundary` | **仍开** | 本波 executed＝Fake 副作用记录；生产沙箱／真工具未接线 |
| `T03.journal_bus` | **仍开（收敛）** | 图内 route_trace／收据／Part 序可取证；权威 journal 总线待玄武 |
| `T03.consume_observation_nl` | **仍开（N）** | 「是否消费观察」属 N；不进 P 硬绿 |

常量：`CAPABILITY_GAPS`／`CLOSED_CAPABILITY_GAPS`（`backend/app/domain/ai_eval/fz05/fixtures.py`）。

---

## 3. 评阅流程（IMP-19d／20d）

- 短注：[灵枢-RELEASE-1.0-切片IMP19-fz05评阅短注.md](../specs/灵枢-RELEASE-1.0-切片IMP19-fz05评阅短注.md)
- N 表模板：见 §3.2 链接

摘要：维度 D1～D3 二元；≥2 人独立；篇通过＝全适用 Di 双绿；场景 N 通过＝有效篇 ≥4／5（80%）；总通过＝四场景均 P＝100% 且 N≥80%——**本波未宣称**。

---

## 4. 验证指针

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/test_classroom_fz05_uat_p.py tests/test_classroom_teach_graph_fz.py -q` | **26 passed, 1 skipped**（live 无钥） |
| `bash .cursor/hooks/backend-quality.sh` | **绿**（ruff／mypy／lint-imports；全量 **435 passed, 35 skipped**） |

---

## 5. 明确未宣称

FZ-05 总通过 · 发布签字 · N 栏人工完成 · 生产真工具链全量 P · 权威 journal 总线取证 · 硬约束／T05 冒充正向栏

---

## 6. 下一步唯一动作

**明镜：** 抽检 IMP-20a～e（executed 收据≠改名、Guard 双向、T03 序、N 表待人工、缺口表）；裁定 D-07 第二波是否可升「有条件关闭」（仅当四场景 Fake P＝100% 且 N 仍诚实待人工——否则仍部分）。
