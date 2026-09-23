# 明镜 · RELEASE-1.0 · 切片 A · IMP-8 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | 冻后拒写冒烟（D-03）＋ PG UoW 骨架旁证（D-01 部分） |
| 结论 | **D-03 有条件关闭**；**D-01 仍部分**；≠ SEC／H1／YZ 全绿 |

**硬句：** 本波＝Memory／Fake／SQLite 骨架冒烟；不签演练取证；不宣称 D-01 关闭。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_classroom_v2_imp8_deletion_barrier.py -q` | **3 passed, 1 skipped**（0.48s） |

跳过：`test_pg_skip_locked_claim_when_real_pg`（无 `LA_TEST_DATABASE_URL`）。未跑全仓 Hook／SEC／DRILL。

---

## 2. 审读清单（必须项）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| 冻后 accept／journal 拒写 | `accept_run`／`append_journal_event` 写前 `assert_v2_writes_allowed`；`test_v2_journal_reject_*`：码 `DELETION_IN_PROGRESS`、**409**、`surface=journal`；冻后 `list_journal==[]` | **P** |
| create_thread 业务面拒写 | Fake 对拍测：冻用户 `surface=business` | **P** |
| 无 F6-HANG 生产路径 | `deletion_barrier.py` 仅委托 `assert_user_writes_allowed`；`app/` 无 `LA_F6_HANG`／`hang_after_freeze`；挂起仅 `tests/helpers/f6_deletion_barrier.py` | **P** |
| Fake 对拍 | `FakeDeletionWriteBarrier` 与生产同码／409／surface | **P** |
| PG 骨架旁证 | SQLite `create_all` 下 thread＋run＋journal 可写；同 facade 冻后拒写 | **P**（形状）；≠ 真 PG |

覆盖写面（短注）：create／accept／append／start／finalize／cancel／claim／renew — Application 层均已挂冻检（本波冒烟以 accept／journal／create 为主）。

---

## 3. 债状态（诚实）

| 债 | 本波判定 | 说明 |
| --- | --- | --- |
| **D-03** | **有条件关闭** | v2 权威写路径已接冻检；冒烟绿。**仍缺口：** checkpoint 异库冻检／DRILL-F6 竞态取证／SEC／H1 证据未跑 → **≠** 勾 SEC／H1 全绿 |
| **D-01** | **仍部分** | `PgClassroomV2Store`＋factory＋SQLite 骨架有；**dependency_job 无 PG**；真 PG `SKIP LOCKED` 未对抗；生产零 Memory 端到端未验 → **禁止宣称关闭** |

---

## 4. MAP-15.2-12（指针）

权威行已回写：[`明镜-RELEASE-1.0-切片6-夹具骨架.md`](./明镜-RELEASE-1.0-切片6-夹具骨架.md) §2。

| 变更前 | 变更后 |
| --- | --- |
| BLOCKED：v2 journal／ckpt 未接 | **冒烟有条件绿**：Memory 冻拒＋Fake 对拍＋SQLite PG 骨架；ckpt 异库／SEC／H1 **仍缺口** |

---

## 5. 明确未宣称

SEC／H1／YZ 全绿 · DRILL-F6／F6b／F6c 取证 · D-01 全表迁 PG · 真机 SKIP LOCKED · R-OPS-09 生产镜像 grep checklist

---

## 6. 下一步唯一动作

**北辰：问用户是否开切片 B／C。**
