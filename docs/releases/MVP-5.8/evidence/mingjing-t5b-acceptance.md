# 明镜 · MVP-5.8 T5b 验收收据

- 日期：2026-09-28；角色：明镜；工作树 HEAD：`caaf07d34a80b43f1e8b7d2b68239e02144ec34d`
- Packet：`docs/initiatives/MVP-5.8/packets/implementation-t5b.json`，SHA-256 `7de8ad03cf78287810f4bf8c33b487f6064d4cc03579151e89c90782700c96e1`
- 范围：冻结 backend 源码/现有构建输入上的安装后负向、v2 正向回归、幂等/权限/取消恢复/删除屏障；未改业务代码、共享账本、packet，未清理用户数据。

## 已执行

| 用例范围 | 命令 | 结果 |
|---|---|---|
| L2-N1：v1 REST/SSE、旧模块、旧 worker、v2 路由/CSRF/属主 | `uv run pytest tests/contract/test_v1_retired_matrix.py tests/contract/test_v2_route_mapping.py -q` | **64 passed**，退出码 0 |
| L2-P1：课堂 accept/replay、冲突、SSE/取消、删除屏障、goal/profile/practice/project/course/data-rights | `uv run pytest tests/test_classroom_v2_skeleton.py tests/test_classroom_v2_imp5d.py tests/test_classroom_v2_imp8_deletion_barrier.py tests/test_data_rights_t81.py tests/test_project_t7.py tests/test_curriculum.py tests/test_profile.py tests/test_goals.py tests/test_practice_fixed_snapshot.py -q` | **61 passed, 2 skipped**，退出码 0；skip 为测试自身环境条件 |
| L2-A1：Gateway/Worker/TeachGraph 及错误/恢复路径 | `uv run pytest tests/test_model_gateway_factory.py tests/test_model_gateway_contract_integration.py tests/test_classroom_agent_worker_imp4d.py tests/test_classroom_worker_reply.py -q` | **22 passed**，退出码 0 |
| ID-S1～S6 相关 accept/approval/依赖 job/并发契约 | `uv run pytest tests/test_classroom_t2_jobs.py tests/test_dependency_job_imp6.py tests/test_dependency_job_imp9_pg.py -q` | **41 passed, 2 skipped**，退出码 0；PostgreSQL 并发项因真实 DB 条件跳过 |

上述测试合计 188 passed、4 skipped；仅代表当前 Python 测试进程/内存适配器及已有测试夹具，不等价于真实 DB/Redis 零副作用验收。

## 阻断与未执行

- **初次执行阻断（已由追加复测解除）**：`pg_isready -d learning_agent` 曾返回 `/tmp:5432 - no response`；追加复测已确认 accepting connections。
- **初次执行阻断（已由追加复测解除）**：`redis-cli ping` 曾返回 `Operation not permitted`；追加复测已确认 `PONG`。此前及追加复测均未执行 flush、删除或任意队列操作。
- 初次测试 shell 未设置 `DATABASE_URL` 等连接变量；追加复测仅显式加载已批准 dev `.env` 的 `DATABASE_URL` 到 `LA_TEST_DATABASE_URL`，未输出凭据或使用默认目标冒充隔离环境。
- **L3-B1 安装后独立进程未复跑**：工作区未发现可定位的 wheel/sdist 文件，且不能在未确认产物 hash 时以源码 `app` 路径代替安装验证；保留 T6-dev 已有 wheel/sdist 扫描收据，不重复宣称本收据完成。
- 外部模型/沙箱真实外呼、DB/Redis/job/outbox/Gateway/工具/沙箱计数前后快照均未在本轮隔离宿主取得；无计数证据即不记 pass。

## 结论

代码级负向与 v2 回归通过；真实隔离依赖、安装包独立运行及零副作用验收 **阻断**。因此 T5b 不通过发布门禁，建议待 PostgreSQL/Redis 隔离连接和冻结 wheel/sdist 路径可用后重跑 L3-B1/L4-E2 全部矩阵。前端生产构建已知失败沿用 T6-dev 归因，不在本收据重复归因。

## dev 宿主追加复测

- `pg_isready -d learning_agent`：accepting connections；`redis-cli ping`：`PONG`。
- 只读 DB 快照：`alembic_version=0014_mvp56_goal_profile`，schema `langgraph_runtime_dev` 存在；初始业务表计数除 `learning_goal=1` 外均为 0，T5b Redis namespace `learning_agent:t5b:*` 与 `t5b:*` 均为 0。
- 设置已配置的 `LA_TEST_DATABASE_URL` 后执行真实 PostgreSQL 并发/CAS 两项测试，结果 **2 passed**，退出码 0。
- 前后快照差异：`learning_goal` 从 1 增至 2，其余 agent/classroom journal/outbox/job、dependency/idempotency、profile/event 计数不变；Redis 两个 T5b namespace 仍为 0。新增行是测试随机 `goal_concurrent_*` / `usr_concurrent_*` 数据，因本轮禁止清理用户数据未删除，须由环境 owner 后续按测试数据策略处置。
- 真实并发通过不能代表全 API 在真实 DB/Redis 上零副作用；v2 正向矩阵仍主要使用内存 TestClient，Gateway/工具/沙箱计数和真实异步观察窗口未接入。
