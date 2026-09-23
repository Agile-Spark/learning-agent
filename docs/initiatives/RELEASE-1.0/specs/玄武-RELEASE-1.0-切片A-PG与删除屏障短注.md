# 玄武 · RELEASE-1.0 · 切片 A · PG UoW 与删除屏障短注

| 项 | 值 |
| --- | --- |
| 日期 | 2026-09-23 |
| 债 | **D-01 有条件关闭**／D-03（v2 写路径，先前有条件关闭） |
| ≠ | SEC／H1／YZ 全绿；≠ 灰度；≠ 生产零 Memory 已验；≠ checkpoint 异库冻检已联测 |

## 接线（IMP-8＋IMP-9）

| 面 | 状态 |
| --- | --- |
| Memory UoW | pytest／无 `DATABASE_URL` 默认 |
| Classroom `PgClassroomV2Store` | factory：URL＋engine 就绪 |
| dependency_job `PgDependencyJobStore` | `adapters/{orm,pg_uow}.py`；迁移 `0006`；**勿** re-export 进 `db.models`（环导入）；Alembic `env.py` 侧载 |
| Facade／API／drain | `get_dependency_job_facade` → resolve；API v2；`dependency_drain` 只经 Facade CAS |
| agent_worker | **`_bootstrap_persistence` → `init_engine`**（防 worker 静默 Memory 与 API 分裂） |
| Claim | PG：`FOR UPDATE SKIP LOCKED`；SQLite 普通 SELECT |
| 冻检 | Application 写前 `assert_user_writes_allowed`；冻后 `DELETION_IN_PROGRESS` |
| CAS／conflict_reject | accept 在途／版本冲突 409；apply `applied`／`superseded`／`not_applied` |

## 增量（续 A+ · 真 PG 对抗）

- 测试库 `learning_agent_test`：`alembic upgrade head` → `0006_release10_dependency_job`。
- `LA_TEST_DATABASE_URL` 对抗绿（**passed，非 skip**）：
  - `test_pg_skip_locked_and_cas_when_real_pg`（SKIP LOCKED＋并发 claim＋CAS）
  - `test_pg_skip_locked_claim_when_real_pg`（classroom claim）
- IMP-8 真 PG 测后清行；测数据已清理。

## D-01 判定：**有条件关闭**

- Memory＋SQLite 骨架绿；ORM／迁移／factory／API／drain／冻检／CAS 已接线。
- **真 PG** `SKIP LOCKED`／CAS 对抗已跑绿（独立测试库＋迁移至 0006）。
- **仍保留条件**：生产「仅 PG、零 Memory」端到端未验；checkpoint 异库冻检待联测；≠ SEC／YZ。

## 测

```bash
# 真 PG（须先 upgrade head）
LA_TEST_DATABASE_URL=postgresql+psycopg://…@…/learning_agent_test \
  uv run pytest tests/test_dependency_job_imp9_pg.py \
                tests/test_classroom_v2_imp8_deletion_barrier.py -q

# 从仓库根目录运行
python3 .codex/scripts/run_quality.py backend
```
