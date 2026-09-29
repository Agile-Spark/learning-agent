# 北辰 · MVP-5.8 T8 产品收口与 UAT

## 收口范围

- 范围：`review-2026-09-28-0.5`、`design-2026-09-28-0.4`、T7 用户手动完成确认。
- 环境：本地 dev；隔离 PostgreSQL `learning_agent_t7`、Redis DB 14；不执行生产发布、公开灰度或用户数据清理。
- Q-ID：`Q-01`、`Q-02`、`Q-03` 均已关闭，当前无开放问题。

## UAT 与质量证据

| 项目 | 结果 | 证据 |
| --- | --- | --- |
| 后端完整质量门禁 | 通过：`645 passed, 36 skipped` | `.local/codex/backend-u3ikrn3p.log` |
| 前端完整质量门禁与生产构建 | 通过，Next production build 成功 | `.local/codex/frontend-0afmfure.log` |
| 团队级质量门禁 | 通过：`49 tests`，退出码 `0` | `.local/codex/team-j90h1zu6.log` |
| T7 隔离安全矩阵 | 通过：`256 passed, 15 skipped` | `evidence/镇岳-t7-security-acceptance.md`「第二十五轮」 |
| sandbox/outbox/practice/data-rights 矩阵 | 通过：`57 passed` | 同上「第二十五轮」 |
| I-01 教学语义矩阵 | 通过：`59 passed` | 同上「第二十四轮」 |
| 旧入口与旧模块负向 | 通过：v1 路由 404、旧模块不可导入 | T5/T7 收据与安装消费者复测 |

## 启动复核

- `alembic upgrade head` 在 PostgreSQL 上完成；LangGraph 的 `LangChainPendingDeprecationWarning` 仅为警告，不影响迁移退出码。
- API 在 `127.0.0.1:3001` 启动；sandbox worker 进程启动，但未配置 E2B 凭据时执行仍按 fail-closed 规则拒绝。
- 使用 `MODEL_GATEWAY_MODE=live` 且显式清空 `MODEL_API_KEY` 时，agent worker 拒绝启动并报告 `capability_snapshot: snapshot is missing`；这是预期安全门禁，不是迁移故障。
- 本地 dev 的可运行配置为 `MODEL_GATEWAY_MODE=fake`、`SANDBOX_BACKEND=mock`；该组合已通过启动探针。隔离库中已有旧测试 queued run，缺少已锁定课程时会记录 `Classroom curriculum is unavailable` 并收口失败终态，不会阻塞 worker 启动。
- 修复了 orphan `classroom_run_job` 收口时错误触发 goal fencing 的问题，新增回归测试 `test_orphan_job_is_quarantined_without_goal_fence`；相关变更位于 `backend/app/modules/classroom/adapters/pg_uow.py`。

## 产品验收结论

- v2 承接课堂、目标、画像、练习和数据权利主路径；旧 v1 专属运行实现已删除，保留项均有 v2 消费者或退役负向测试证据。
- 权限、CSRF、幂等、SSE 吊销、取消/删除屏障及数据属主隔离均有当前收据覆盖；T7 剩余两项按用户指示手动确认完成。
- 本地 dev 范围内 UAT 通过，交付状态进入 `ready_to_ship`，等待用户最终“验收并生效”确认后迁入 `docs/releases/MVP-5.8/`。

## 未包含范围

- 不执行生产发布、公开灰度、生产数据操作或历史数据重建。
- 当前工作树存在未提交变更；HEAD 为 `caaf07d34a80b43f1e8b7d2b68239e02144ec34d`，工作树 diff SHA-256 为 `3f4e5a02ca0bb9702f5b7832190af40eff325476f6f3e84d16dff9f8fd05ac13`，不能视为发布提交。
- E2B/第三方对象存储的自动化供应商日志未在本地取得；按用户手动完成确认记录，不扩大为生产就绪声明。
