# 明镜 · RELEASE-1.0 · 切片 A+ · IMP-9 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | dependency_job PG（IMP-9）冒烟；D-01 诚实性 |
| 结论 | **代码收口旁证通过**；**D-01 仍部分**；≠ 签关闭／SEC／YZ 全绿 |

**硬句：** 本波＝Memory／SQLite 骨架＋factory／worker bootstrap 冒烟；**无真 PG 绿 → 禁止宣称 D-01 关闭**。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_dependency_job_imp6.py tests/test_dependency_job_imp9_pg.py -q` | **15 passed, 1 skipped**（1.07s） |

跳过：`test_pg_skip_locked_and_cas_when_real_pg`（`LA_TEST_DATABASE_URL` unset）。未跑全仓 Hook／Compose 零 Memory／SEC／YZ。

---

## 2. 审读清单（必须项）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| factory：无 URL→Memory | `resolve_dependency_job_store_factory`；`test_resolve_factory_memory_without_database_url` | **P** |
| factory：有 URL 未 init→Memory；init→PG | `database_url and factory is not None`；`test_resolve_factory_pg_when_engine_ready` | **P**（防 silent half-wire） |
| CAS／conflict_reject | imp6＋imp9：在途 `RESOURCE_IN_FLIGHT`；bump 后 apply→`superseded`／`VERSION_MISMATCH` | **P**（SQLite／Memory） |
| 冻检 | Application accept／claim／apply 写前 `assert_user_writes_allowed`；骨架测冻后 `DELETION_IN_PROGRESS` | **P** |
| worker bootstrap 防权威分裂 | `_bootstrap_persistence`→`init_engine`；`test_agent_worker_bootstrap_wires_engine` | **P** |
| 环导入约束 | `db.models` 明确勿 re-export；Alembic `env.py` 侧载 `dependency_job.adapters.orm`；迁移 `0006` | **P** |

Claim：代码路径 PG 方言 `FOR UPDATE SKIP LOCKED`；本环境仅 SQLite 普通 SELECT 旁证，**≠** 真机对抗绿。

---

## 3. 债状态（诚实）

| 债 | 本波判定 | 说明 |
| --- | --- | --- |
| **D-01** | **仍部分** | ORM／迁移／factory／API／drain／CAS／冻检／worker init 已接线；Memory＋SQLite 骨架绿。**未**真 PG 跑绿；生产「仅 PG、零 Memory」端到端未验；checkpoint 异库冻检待联测 → **禁止关闭**；证据不足「有条件关闭」 |

---

## 4. 明确未宣称

D-01 关闭 · SEC／H1／YZ 全绿 · 真机 SKIP LOCKED／CAS 对抗绿 · Compose／生产零 Memory · DRILL 取证

---

## 5. 下一步唯一动作

**北辰：问用户是否开切片 B／C／真 PG 对抗／D。**
