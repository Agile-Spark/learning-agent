# 明镜 · RELEASE-1.0 · 切片 6 · 夹具骨架（IMP-7a／7d）

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-7a 证据包＋≥4 可跑挂载；IMP-7d **MAP-15.2** 对账一页 |
| 结论 | **夹具骨架有条件通过**；**≠** YZ／COND-MJ／DRILL 全表绿 |

**硬句：** 本文件只对账「已有测／缺口／阻塞」。自动化骨架 PASS ≠ 演练签字。

**交叉引用（云舟 IMP-7b）：**  
[`specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md`](../specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md)  
— F2a：`LA_DRILL_REDIS_FAULT=notify`；F2b：`session`；**禁止**整 Redis 停冒充 F2a；双开关／DRILL-R1 见该文 §3／附录 A。

---

## 1. 验证命令与结果

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/drills/test_imp7a_fixture_skeleton.py -q` | **5 passed**（0.26s） |
| `cd frontend && yarn vitest run lib/classroom/imp7a-ix-a6.test.ts` | **3 passed**（1 file） |

证据包：`backend/tests/drills/evidence/`（§4 模板＋INDEX）。

---

## 2. MAP-15.2 对账表（IMP-7d）

每行：**已有测／缺口／阻塞**（骨架级；禁止相邻行冒充）。

| MAP ID | §15.2 情形 | 覆盖 ID | 已有测 | 缺口 | 阻塞 |
| --- | --- | --- | --- | --- | --- |
| MAP-15.2-01 | 受理提交前 API 崩溃 | TC-DRILL-ADM-01／DRILL-F7 | IMP-15：`test_imp15_drill_fault.py::test_accept_precommit_*`（commit 前抛＋无半写＋同键重受理）**有条件绿（进程内）** | Compose 真机／进程杀点未跑；≠ YZ | 真机／杀 API 未排 → 见 [切片IMP15-D04抽检](./明镜-RELEASE-1.0-切片IMP15-D04抽检.md) |
| MAP-15.2-02 | 受理提交后响应丢失 | TC-DRILL-ADM-02／DRILL-F8 | IMP-16：`test_imp16_drill_fault.py::test_accept_postcommit_lost_*`（commit **后**抛＋同键回放不双写）**有条件绿（进程内）** | Compose／真客户端丢响应未跑；≠ YZ | 真机未排 → 见 [切片IMP16-D04余抽检](./明镜-RELEASE-1.0-切片IMP16-D04余抽检.md) |
| MAP-15.2-03 | SSE 断开／关页 | DRILL-F3 | IMP-17：`test_sse_disconnect_does_not_cancel_run_recoverable_via_cursor`（断流≠cancel＋游标恢复）**有条件绿（进程内）** | 真浏览器关页／Compose 未排；≠ YZ | 真机关页可选织梦 → 见 [切片IMP17-D04再余抽检](./明镜-RELEASE-1.0-切片IMP17-D04再余抽检.md) |
| MAP-15.2-04 | worker 执行中崩溃 | DRILL-F1-a | IMP-16：`test_worker_crash_reclaim_new_attempt_recovers`（crash→reclaim→attempt=2→再跑）**有条件绿（进程内）** | Compose 真机租约扫描／YZ 未排；≠ 生产全量 reclaim | 真机未排 → 见 [切片IMP16-D04余抽检](./明镜-RELEASE-1.0-切片IMP16-D04余抽检.md) |
| MAP-15.2-05 | Help 已提交，回复失败 | TC-DRILL-HELP-01／F9 | IMP-15：`test_help_reply_keeps_help_accept_no_double_write`（受理保留＋不双写＋补回复）**有条件绿（进程内）** | 独立 Help Command 表未落库；图内 `reply_node`＝最小可证；≠ 整 Run 杀冒充 | Help Command 边界待落库后复核 → 见 [切片IMP15-D04抽检](./明镜-RELEASE-1.0-切片IMP15-D04抽检.md) |
| MAP-15.2-06 | 工具已派发结果未知 | F1-b ∪ SEC-3 | IMP-21：`test_imp21_drill_fault.py`（`tool_unknown`→对账中禁重派；`late_tool_result`→仅 SB-08a 收据＋AC-H2）**有条件绿（进程内）** | Compose／真 sandbox／YZ 未排；Memory 账本≠PG | 真机未排 → **D-04 仍不可全关**；见 [切片IMP21-MAP06抽检](./明镜-RELEASE-1.0-切片IMP21-MAP06抽检.md) |
| MAP-15.2-07 | 助手提交成功，ckpt 写失败 | DRILL-F1-c | IMP-15：`test_ckpt_write_*`（finalize 后注入＋禁二次 Commit／drain）**有条件绿（进程内）** | 真 checkpointer put 中间件故障未注入；≠ YZ／Compose | 真 ckpt 写路径／YZ 未排 → 见 [切片IMP15-D04抽检](./明镜-RELEASE-1.0-切片IMP15-D04抽检.md) |
| MAP-15.2-08 | 增量日志写失败 | TC-DRILL-JRN-01／F10 | IMP-16：`test_journal_write_aborts_no_naked_fragment`（写失败＋禁裸片段／禁假终态）**有条件绿（进程内）** | 真 SSE 路径／Compose 未跑；≠ YZ | 真机未排 → 见 [切片IMP16-D04余抽检](./明镜-RELEASE-1.0-切片IMP16-D04余抽检.md) |
| **MAP-15.2-09** | Redis 不可用 | F2a（N）／F2b（S） | IMP-10：`test_imp10_redis_fault.py` **12p**；N／S 分离＋ready 语义齐 | 真机 Compose F2a／b 未跑；≠ `AC-M6-*` | **有条件绿（进程内）**：禁整 Redis 停冒充 F2a → 见 [切片B-F2冒烟](./明镜-RELEASE-1.0-切片B-F2冒烟.md) |
| MAP-15.2-10 | checkpoint 不兼容 | TC-DRILL-CKPT-01／F11 | IMP-17：`test_ckpt_incompat_safe_fail_no_silent_resume`（invoke 前拒＋drain `failed`；≠ `ckpt_write`）**有条件绿（进程内）** | 真 PG schema／图版本矩阵／YZ 未排 | 真机未排 → 见 [切片IMP17-D04再余抽检](./明镜-RELEASE-1.0-切片IMP17-D04再余抽检.md) |
| MAP-15.2-11 | 停止与完成竞态 | TC-DRILL-STOP-01／F12 | IMP-17：`test_stop_race_unique_terminal_cancel_wins`（竞态窗＋唯一终态；骨架 `test_tc_drill_stop_01_*`）**有条件绿（进程内）** | Compose 双客户端／前端终态联测未排；≠ YZ | 真机未排 → 见 [切片IMP17-D04再余抽检](./明镜-RELEASE-1.0-切片IMP17-D04再余抽检.md) |
| MAP-15.2-12 | 账号删除开始 | F6 ∪ SEC-1（＋02／03） | IMP-8：v2 accept／journal 冻拒＋Fake 对拍＋SQLite PG 骨架（`test_classroom_v2_imp8_deletion_barrier` **3p/1s**）；镇岳 Fake／钩子仍有效 | checkpoint 异库冻检；DRILL-F6 竞态／SEC／H1 取证未跑 | **有条件绿（冒烟）**：D-03 可有条件关闭；≠ SEC／H1 证据关闭 → 见 [切片A-IMP8抽检](./明镜-RELEASE-1.0-切片A-IMP8抽检.md) |

---

## 3. 侧挂（非 MAP 行，本波已跑）

| 夹具 ID | 入口 | 级别 |
| --- | --- | --- |
| TC-FZ-01-hard.fake_citation | drills `test_tc_fz_01_*` | Fake 程序列 P；≠ FZ-05 评阅 |
| OPS-C1 CAS superseded | drills `test_ops_c1_*` | 依赖 Job；≠ 交付全表 |
| TC-IX-A6-01～03 | `imp7a-ix-a6.test.ts` | Store；≠ E2E／IX-C1 文案终对拍 |

---

## 4. 云舟 IMP-7b 引用摘要（MAP-15.2-09）

| 项 | 值 |
| --- | --- |
| 文档 | `specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md` |
| F2a | `LA_DRILL_REDIS_FAULT=notify`（只丢 notify；session 仍有效） |
| F2b | `LA_DRILL_REDIS_FAULT=session`（fail-closed）；整停 Redis **仅**可记 S，禁勾 F2a |
| DRILL-R1 | `LA_ADMIT_NEW_V2_THREAD`／`LA_ADMIT_NEW_EXECUTION_COMMANDS`＝false（附录 A） |
| 本波对账（切片 B） | 进程内拦截＋自动化 **已齐**（明镜冒烟 12p）→ **有条件绿（进程内）**；真机 Compose **未跑**；**不得**勾 `AC-M6-N／S` 交付绿 |

---

## 5. 发布／下一波建议

- **骨架／F2 进程内：** MAP-09 有条件绿；**禁止**宣称 YZ／AC-M6／DRILL 全绿。  
- **D-04（IMP-21d）：** §15.2 **进程内行**（含 **MAP-06**）可标「基本覆盖」；**诚实 — D-04 仍因 Compose／YZ／真机缺口不可全关** → 见 [切片IMP21-MAP06抽检](./明镜-RELEASE-1.0-切片IMP21-MAP06抽检.md)。  
- **下一波（产品门禁）：** 北辰问用户 — N 人工／暂停／其他（Compose 真机等）。
