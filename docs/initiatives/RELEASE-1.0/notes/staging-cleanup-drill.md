# RELEASE-1.0 staging 与清理演练入口

本页只记录可执行入口和证据位置，不代表 staging 或发布已验收。

## staging PG/Redis 与旧入口

```sh
DATABASE_URL='postgresql+psycopg://…' \
REDIS_URL='redis://…' \
API_BASE_URL='https://staging-api.example' \
FRONTEND_BASE_URL='https://staging.example' \
RUN_WORKER_DRILL=1 \
bash scripts/staging-runtime-check.sh
```

脚本先校验 staging Alembic head（默认 `0012_release10_token_binding`，可用 `EXPECTED_PG_REVISION` 覆盖），再输出健康状态、旧入口 HTTP 状态和 Worker 测试结果；不会打印连接串、响应体或 Token。设置 `FRONTEND_BASE_URL` 后会同时检查旧 v1/fallback 路径和匿名 Worker 内部入口保护；后端也会检查匿名内部结果入口。前端 E2E 额外断言 `/api/backend-v2` 零调用；Worker 结果回写必须经过内部摄取入口。

## 历史清理 dry-run / 回滚

```sh
DATABASE_URL='postgresql+psycopg://…' \
CLEANUP_OWNER_IDS='usr_old_a,usr_old_b' \
CUTOVER_ID='cutover-20260924-a' \
bash scripts/release10-history-cleanup-drill.sh
```

默认只做逐表计数、不可逆哈希和在途 Run 盘点。实删必须显式确认：

```sh
DATABASE_URL='postgresql+psycopg://…' \
CLEANUP_OWNER_IDS='usr_old_a,usr_old_b' \
CUTOVER_ID='cutover-20260924-a' \
RUN_BACKUP_DRILL=1 \
CLEANUP_FREEZE_CONFIRMED=1 \
bash scripts/release10-history-cleanup-drill.sh --execute --confirm cutover-20260924-a
```

执行事务先取得 `cutover_id` advisory lock，并按依赖顺序删除 Classroom/Practice/Learning 历史；存在在途 Run 时拒绝提交。报告写入 `.local/release10-cleanup/`，包含清理前与清理后计数/校验和；审计表为 `release10_cleanup_audit`，事务失败会留下 `incomplete`。`postgresql+psycopg://` 会在调用 `psql`/`pg_dump` 前转换为 CLI 可识别的 PostgreSQL URL。

备份恢复演练必须指向隔离目标库：

```sh
DATABASE_URL='postgresql+psycopg://…' \
CLEANUP_OWNER_IDS='usr_old_a,usr_old_b' \
CUTOVER_ID='cutover-20260924-a' \
RUN_BACKUP_DRILL=1 \
RUN_RESTORE_DRILL=1 \
RESTORE_DATABASE_URL='postgresql://…/restore_isolated' \
bash scripts/release10-history-cleanup-drill.sh
```

提交前恢复使用已演练的 PG dump/PITR 与对象版本；提交后只能切换应用镜像/配置，不能用应用回滚恢复已删历史。

## 当前验证边界

- 本地：Classroom Outbox 失败释放租约、下一 Worker 接管、Classroom/Dependency Job 共享事务回滚测试已覆盖。
- staging：需实际提供 PG/Redis URL、Worker 凭证、备份目标和操作者；未提供前标记 `not_run`。
- Turbopack：命令已执行，但当前环境在 CSS 构建阶段禁止创建进程/绑定端口（EPERM），不能记为通过。
