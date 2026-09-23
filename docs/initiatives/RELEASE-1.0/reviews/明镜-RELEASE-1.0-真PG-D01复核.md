# 明镜 · RELEASE-1.0 · 真 PG 对抗 · D-01 复核

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | 独立复跑真 PG 对抗；审 D-01「有条件关闭」口径 |
| 结论 | **同意 D-01 有条件关闭**；**≠ SEC／YZ／H1 全绿** |

**硬句：** 本波＝独立测试库真 PG `SKIP LOCKED`／CAS **PASSED（非 skip）**；生产零 Memory 端到端与 checkpoint 异库冻检 **仍缺口，须保留条件**。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `LA_TEST_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:5432/learning_agent_test` | 库可用 |
| `pytest …::test_pg_skip_locked_and_cas_when_real_pg …::test_pg_skip_locked_claim_when_real_pg -v` | **2 passed**（0.79s，**非 skip**） |
| 同 env 两文件全量 | **10 passed**（0.78s） |

未跑：全仓 Hook、Compose 零 Memory、SEC／YZ、DRILL 取证。

---

## 2. 审读清单

| 项 | 证据 | 判定 |
| --- | --- | --- |
| SKIP LOCKED（dependency_job） | 双会话锁行：B 见 `None`；并发 claim 恰一胜 | **P** |
| CAS applied | 真 PG 路径 `process_claimed_job` → `applied`／version bump | **P** |
| classroom claim 走 PG 方言 | `list_queued_runs` 在 `postgresql` 加 `skip_locked`；真机 claim 成功 | **P**（薄：无双会话对抗） |
| 测后清理 | DELETE 按 `usr_pg_live_*`；复跑后抽检 residual／orphan＝**0** | **P** |
| 清理韧性 | 断言失败时清理不在 `finally` → 共享库偶发残留风险 | **观察**（非 blocker） |
| 生产零 Memory／ckpt 异库 | 本波未验 | **缺口保留** |

代码：`pg_uow.py`（classroom／dependency_job）方言门控与短注一致。

---

## 3. D-01 口径

| 债 | 本波判定 | 说明 |
| --- | --- | --- |
| **D-01** | **有条件关闭** | 相对 A+／IMP-9 抽检「仍部分」升级：真 PG 对抗已绿。条件＝生产「仅 PG、零 Memory」E2E 未验；checkpoint 异库冻检待联测。**禁止**扩读为全关或 SEC／YZ 绿。 |

对照玄武短注：条件句与「≠ SEC／YZ」表述 **不过度**；同意采纳。

---

## 4. 明确未宣称

SEC／H1／YZ 全绿 · Compose／生产零 Memory 已验 · checkpoint 异库冻检联测 · DRILL 取证 · classroom 双会话 SKIP LOCKED 对等对抗

---

## 5. 下一步唯一动作

**北辰：问用户是否开切片 B／C／LangGraph／D。**
