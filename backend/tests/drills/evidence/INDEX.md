# IMP-7a · 证据包 INDEX（夹具挂载）

| 夹具 ID | 自动化入口 | 本波结果 | 备注 |
| --- | --- | --- | --- |
| TC-DRILL-ADM-02／MAP-15.2-02／DRILL-F8 | `tests/drills/test_imp16_drill_fault.py::test_accept_postcommit_lost_*` | **有条件绿（进程内）** | IMP-16c；commit **后**注入；≠ Compose／YZ；条目 `MAP-15.2-02.md` |
| STALE_FENCING（近 F1-a） | `test_imp7a_fixture_skeleton.py::test_stale_fencing_rejects_journal` | PASS（骨架） | 负向 fencing；恢复证据见下行 F1-a |
| DRILL-F1-a／MAP-15.2-04 | `test_imp16_drill_fault.py::test_worker_crash_reclaim_new_attempt_recovers` | **有条件绿（进程内）** | IMP-16c；reclaim→新 attempt；≠ 只杀即失败／真机租约；条目 `MAP-15.2-04.md` |
| TC-DRILL-STOP-01／MAP-15.2-11／DRILL-F12 | `test_imp17_drill_fault.py::test_stop_race_unique_terminal_cancel_wins`（骨架旁证 `test_tc_drill_stop_01_*`） | **有条件绿（进程内）** | IMP-17c；竞态窗＋cancel-wins；≠ Compose 双客户端；条目 `MAP-15.2-11.md` |
| TC-FZ-01-hard.fake_citation | `…::test_tc_fz_01_hard_fake_citation` | PASS（骨架） | Fake 图；≠ FZ-05 评阅 |
| OPS-C1 CAS superseded | `…::test_ops_c1_cas_superseded` | PASS（骨架） | 依赖 Job |
| TC-IX-A6-01～03 | `frontend/lib/classroom/imp7a-ix-a6.test.ts` | PASS（骨架） | Store 断言 |
| DRILL-F2a／MAP-15.2-09（N） | `tests/drills/test_imp10_redis_fault.py`（notify／ready／journal） | **有条件绿（进程内）** | 明镜冒烟 12p；≠ AC-M6／真机 Compose；**禁**整 Redis 停冒充 |
| DRILL-F2b／MAP-15.2-09（S） | `…::test_session_fault_*`／`test_f2b_ready_*` | **有条件绿（进程内）** | fail-closed；ready not-ready；真机 Compose 未跑 |
| DRILL-R1 双开关 | 云舟钩子 §3／附录 A | 叙事齐 | 负向自动化未挂本目录 |
| DRILL-F6／SEC-1／MAP-15.2-12 | — | BLOCKED／待镇岳 | IMP-7c F6 钩子若未齐 |
| DRILL-F7／MAP-15.2-01 | `tests/drills/test_imp15_drill_fault.py::test_accept_precommit_*` | **有条件绿（进程内）** | IMP-15c；≠ Compose／YZ；条目 `MAP-15.2-01.md` |
| DRILL-F3／MAP-15.2-03 | `test_imp17_drill_fault.py::test_sse_disconnect_does_not_cancel_run_recoverable_via_cursor` | **有条件绿（进程内）** | IMP-17c；断流≠cancel；≠ 真浏览器关页；条目 `MAP-15.2-03.md` |
| DRILL-F9／MAP-15.2-05 | `…::test_help_reply_keeps_help_accept_no_double_write` | **有条件绿（进程内）** | Help＝图内最小可证；≠ Command 表；条目 `MAP-15.2-05.md` |
| DRILL-F1-c／MAP-15.2-07 | `…::test_ckpt_write_*`／drain | **有条件绿（进程内）** | finalize 后注入；≠ 真 ckpt put；条目 `MAP-15.2-07.md` |
| DRILL-F10／MAP-15.2-08 | `test_imp16_drill_fault.py::test_journal_write_aborts_no_naked_fragment` | **有条件绿（进程内）** | IMP-16c；禁裸片段／假终态；≠ Compose／真 SSE；条目 `MAP-15.2-08.md` |
| DRILL-F11／MAP-15.2-10 | `test_imp17_drill_fault.py::test_ckpt_incompat_safe_fail_no_silent_resume` | **有条件绿（进程内）** | IMP-17c；≠ `ckpt_write`；≠ 真 PG 矩阵；条目 `MAP-15.2-10.md` |
| DRILL-F1-b ∪ SEC-3／MAP-15.2-06 | `tests/drills/test_imp21_drill_fault.py`（`tool_unknown`／`late_tool_result`） | **有条件绿（进程内）** | IMP-21d；对账中禁重派＋SB-08a 仅收据；≠ Compose／YZ／D-04 全关；条目 `MAP-15.2-06.md` |
| Compose／YZ／真机缺口 | — | **仍开** | D-04 因真机／YZ 缺口仍不可全关 |

填写单条：复制 `_TEMPLATE.md` → `<夹具ID>.md`（或子目录）。  
云舟权威：`docs/initiatives/RELEASE-1.0/specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md` · IMP-15／16／17／21：`specs/云舟-RELEASE-1.0-切片IMP15|16|17|21-*-演练注入钩子.md`。
