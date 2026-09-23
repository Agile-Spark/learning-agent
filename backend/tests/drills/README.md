# IMP-7a · 演练／夹具可执行骨架（明镜）

| 项目 | 内容 |
| --- | --- |
| 范围 | RELEASE-1.0 切片 6 · **夹具可跑骨架** |
| 明确不做 | **≠** YZ／COND-MJ／DRILL 全表绿签字；**≠** 真机 F2a（禁整 Redis 停冒充） |
| 权威计划 | [`specs/明镜-RELEASE-1.0-阶段②-取证夹具计划.md`](../../../docs/initiatives/RELEASE-1.0/specs/明镜-RELEASE-1.0-阶段②-取证夹具计划.md) |
| 对账 | [`reviews/明镜-RELEASE-1.0-切片6-夹具骨架.md`](../../../docs/initiatives/RELEASE-1.0/reviews/明镜-RELEASE-1.0-切片6-夹具骨架.md) |
| 云舟注入（IMP-7b） | [`specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md`](../../../docs/initiatives/RELEASE-1.0/specs/云舟-RELEASE-1.0-切片6-演练注入钩子.md)（F2a=`notify`／F2b=`session`；禁整 Redis 冒充 F2a） |

## 证据包

见 [`evidence/`](./evidence/)：按夹具计划 **§4** 字段填写；MAP-15.2-09 进程内开关已接线（`test_imp10_redis_fault.py`＝WIRING），**≠** 真机／YZ 绿。

## 本波可跑自动化（夹具 ID 标注）

| 夹具 ID | 测试入口 | 覆盖级别 |
| --- | --- | --- |
| **TC-DRILL-ADM-02**／MAP-15.2-02 | `test_imp7a_fixture_skeleton.py::test_tc_drill_adm_02_idempotent_replay` | 同键回放骨架（无「丢响应」注入） |
| **STALE_FENCING**（近 DRILL-F1-a／fencing） | `…::test_stale_fencing_rejects_journal` | 租约 fencing 负向；≠ F1-a 业务级恢复全绿 |
| **TC-DRILL-STOP-01**／MAP-15.2-11 | `…::test_tc_drill_stop_01_cancel_vs_finalize_cas` | cancel×完成 CAS 骨架 |
| **TC-FZ-01-hard.fake_citation** | `…::test_tc_fz_01_hard_fake_citation` | FZ Fake 程序硬保证 P |
| **OPS-C1**／CAS superseded | `…::test_ops_c1_cas_superseded` | 依赖 Job 版本 CAS |

前端 IX-A6（Store）：

| 夹具 ID | 测试入口 |
| --- | --- |
| **TC-IX-A6-01～03** | `frontend/lib/classroom/imp7a-ix-a6.test.ts`（挂 `session-store`） |

## 验证命令

```bash
# 后端夹具骨架（本目录）
cd backend && uv run pytest tests/drills/test_imp7a_fixture_skeleton.py -q

# 前端 IX-A6 挂载
cd frontend && yarn vitest run lib/classroom/imp7a-ix-a6.test.ts
```

## 否决提醒

- 本目录绿 **不得**勾选 YZ-AC／COND-MJ 交付全绿。
- 禁止整 Redis 容器停冒充 **DRILL-F2a**。
- F1-a 须有业务级恢复证据；仅 `STALE_FENCING` 单元绿不足。
