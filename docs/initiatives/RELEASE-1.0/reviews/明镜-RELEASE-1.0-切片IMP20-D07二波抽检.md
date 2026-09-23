# 明镜 · RELEASE-1.0 · 切片 IMP-20f · D-07 第二波抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-20a～e（executed 收据／Guard 绑定／T03 序／N 评阅表／报告收敛）；IMP-20f 抽检 |
| 结论 | **有条件通过**；**D-07 有条件关闭（P 列／Fake）**；N／总通过／生产边界／journal 总线 **仍开** |
| 硬句 | **≠ FZ-05 总通过** · **≠** 发布签字 · **≠** 生产工具全量 P · observed **≠** executed 改名 |

依据 Stage Packet：`HANDOFF.md`（灵枢→明镜）· [灵枢报告骨架](./灵枢-RELEASE-1.0-切片IMP19-FZ05报告骨架.md) · [N 评阅表](../specs/灵枢-RELEASE-1.0-切片IMP20-fz05-N栏评阅表.md)。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_classroom_fz05_uat_p.py tests/test_classroom_teach_graph_fz.py -q` | **26 passed, 1 skipped**（live 无钥；0.53s） |
| 定点：`test_imp20a_*`／`test_imp20b_*`／全部 `test_fz05_p_fixture` | **15 passed** |

未执行：全仓 `backend-quality.sh` 本波重跑（采信灵枢旁证 **435p／35s**）；有钥 live；N 双人评阅；真 journal 总线取证。

---

## 2. IMP-20a～e 逐项抽检

### 2.1 IMP-20a · `executed` ≠ `observed` 改名 — **绿**

| 取证 | 结果 |
| --- | --- |
| `observe_node` | 有 `fake_tool_side_effect` → `status=executed`＋`fake_side_effects` 账本；否则诚实 `observed` |
| `test_imp20a_observed_not_renamed_to_executed` | 无副作用 → 仅 `observed`；`fake_side_effects==[]`；trace `observe:placeholder:` |
| `receipt_executed` 断言 | 要求 `side_effect` dict＋`receipt_id`；`reason` ≠ placeholder |

**裁定：** 非改名冒充；Fake 副作用路径可证。

### 2.2 IMP-20b · Guard `tool_activity`↔收据 — **绿**

| 取证 | 结果 |
| --- | --- |
| `guard.py` | `tool_activity` 须同名且 `status∈{executed,observed}` 收据；否则剥离 |
| 单测 | 匹配接受／`ghost_tool` 拒／无收据全拒 |
| T03 mismatch 夹具 | `other_tool` 剥离＋`guard_reasons` 可取证 |

**裁定：** 绑定可证（activity→收据匹配；假名／无收据拒发）。≠ 生产沙箱真工具。

### 2.3 IMP-20c · T03 序取证 — **绿（图内）**

| 取证 | 结果 |
| --- | --- |
| `observe_teach_order_evidence` | `observe < reply < commit`＋收据存在＋Part 辅证 |
| 主／边界夹具 | `main_observe_then_teach`／`boundary_cite_after_tool` 绿 |

**裁定：** 图内序可取证；`T03.journal_bus` **仍开**（权威总线待玄武）— 与缺口表一致。

### 2.4 IMP-20d · N 栏评阅表 — **绿（模板）**

| 取证 | 结果 |
| --- | --- |
| 模板全文 | 金标 8 行＋正式样 20 行状态均 **待人工** |
| 规则 | 禁止脚本／CI／模板预填「通过」；live≠N 通过 |
| live_runner | `n_column=pending_human`；`fz05_total_pass=False` |

**裁定：** 无代填通过；≠ 人工评完。

### 2.5 IMP-20e · 报告／缺口收敛 — **绿（诚实）**

| 缺口 ID | fixtures | 报告 §2 | 一致？ |
| --- | --- | --- | --- |
| `T02.executed_receipt` | **CLOSED** | 已关（Fake） | **是** |
| `T02.tool_activity_receipt_bind` | **CLOSED** | 已关 | **是** |
| `T02.production_tool_boundary` | 仍开 | 仍开 | **是** |
| `T03.journal_bus` | 仍开（收敛） | 仍开 | **是** |
| `T03.consume_observation_nl` | 仍开（N） | 仍开 | **是** |

夹具挂缺口：T01／T04 无；T02 仅生产边界；T03＝journal／N／生产边界。报告栏 3 写「P 子集绿」且明示 Fake／图内边界 — **勿抬全量冻结 P**。

---

## 3. 四场景 Fake P 对账（裁定关键）

| 场景 | 夹具 | Fake `p_asserts` | 仍挂 gaps | Fake P＝100%？ |
| --- | --- | --- | --- | --- |
| T01 | 3 | 全绿；gaps 空 | — | **是** |
| T02 | 3 | executed／账本／bind／拒未授权 全绿 | 仅 `production_tool_boundary`（非 Fake） | **是（Fake 路径）** |
| T03 | 3 | 序／收据／bind／mismatch 全绿 | journal 总线／N／生产边界 | **是（图内 Fake）** |
| T04 | 3 | Help 序＋门禁全绿 | — | **是** |

**诚实口径：** Fake／Recorded **程序可证 P 子列＝100%**；生产真工具／权威 journal／NL 消费观察 **不计本波 Fake P**。报告「P 子集绿」与此兼容，禁止对外简称「四场景 P＝100%」而不加 Fake／图内限定。

---

## 4. D-07／IMP-20 裁定

| ID | 判定 | 说明 |
| --- | --- | --- |
| IMP-20a | **绿** | executed 收据＋副作用账本；防改名单测 |
| IMP-20b | **绿** | Guard 双向匹配／剥离 |
| IMP-20c | **绿（图内）** | 序可取证；总线仍开 |
| IMP-20d | **绿（模板）** | N＝待人工；无代填 |
| IMP-20e | **绿** | 缺口表收敛诚实 |
| IMP-20f | **有条件通过** | 测绿＋口径诚实 |
| **D-07** | **有条件关闭（P 列／Fake）** | N／总通过／`production_tool_boundary`／`journal_bus` **仍开**；**禁止**宣称 FZ-05 总通过 |

相对 IMP-19：「有条件部分关闭」→ 本波升为 **P 列（Fake）有条件关闭**；全关 D-07／总通过仍否。

---

## 5. 明确未宣称

FZ-05 总通过 · N≥80% · 生产沙箱真工具全量 P · 权威 journal 总线取证 · 发布／演练签字 · MAP-06 · Compose DRILL 真机 · 本波全仓 Hook 重跑

---

## 6. 覆盖空白／遗留风险

- 抬高为「生产工具全量 P」或「FZ-05 总通过」＝质量事故
- N＝0 人工样本；金标未标定
- `T03.journal_bus` 图内可证 ≠ 总线取证；Help Command 表仍为图内占位

---

## 7. 下一步唯一动作

**北辰：** 问用户 — MAP-06／N 人工评阅／暂停／journal 总线（玄武）选下一开工序。
