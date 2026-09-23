# 明镜 · RELEASE-1.0 · 切片 1–2 骨架抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-1／IMP-2／IMP-3 **骨架抽检**（非发布签字） |
| 结论 | **有条件通过** |

**硬句：** 本文件 ≠ UAT／发布质量结论；≠ COND-MJ／DRILL-F*／FZ 实测绿；≠ 全表夹具关闭。

---

## 1. 证据命令与结果

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_l1_secret_matrix.py tests/test_classroom_v2_skeleton.py -q` | **16 passed**（0.87s） |
| `cd backend && uv run lint-imports` | **2 kept, 0 broken**（agents↛modules／db／api；runtime↛api／fastapi／starlette） |
| `uv run python -m app.workers.runner` | **exit 2**，退役提示指向双入口 |
| `bash .cursor/hooks/backend-quality.sh` | **本波未重跑**（依赖玄武自报 309 passed） |
| 真实 PG `alembic upgrade` | **未跑** |

---

## 2. 抽检项对照

### 2.1 K-02／L1

- `assert_process_secret_matrix`：api 拒真 `MODEL_*`／`E2B_*`；agent 拒沙箱钥；sandbox 拒模型钥；占位／空允许。
- 挂载点：`create_app()`（Compose `uvicorn …:app`）＋三入口 `__main__`。
- Compose：api **不注入**真钥；`MODEL_*`→agent；`E2B_*`→sandbox。与 OPS 附录 A／K-02 叙事一致。
- 映射：**K-02／OPS-C2** 单元级可勾；**非** YZ 环境实测。

### 2.2 三入口与旧 runner

- Compose 露出 `api`／`agent_worker`／`sandbox_worker`（workers profile）。
- `app.entrypoints.{api,agent_worker,sandbox_worker}` 存在且启动前调 L1 门禁。
- `app.workers.runner` 退役 exit 2。通过。

### 2.3 v2 骨架（幂等／journal／fencing）

| 期望 | 测试覆盖 | 备注 |
| --- | --- | --- |
| 同键受理幂等＋`replayed` | facade＋`POST /api/v2/.../runs` | 近 **TC-DRILL-ADM-02** 正向半边 |
| journal `seq`／`event_head` | accept→1；append→2 | 非 **TC-DRILL-JRN-01** 失败注入 |
| 租约 claim／renew／STALE_FENCING | `test_lease_claim_renew_and_stale_fencing` | 骨架级；≠ **DRILL-F1-a** |
| `task_semantics` | unit＋API | 通过 |
| 双 active Run 冲突 | `RUN_IN_FLIGHT` | 通过 |

### 2.4 import-linter

规则方向正确且可跑；本波绿。

---

## 3. 缺口／风险（不扩 scope）

| ID／项 | 状态 | 说明 |
| --- | --- | --- |
| TC-DRILL-ADM-01 | 未覆盖 | 受理提交前崩溃注入未做 |
| TC-DRILL-ADM-02 | 部分 | 仅同键回放；无「丢响应」夹具 |
| Memory UoW ↔ PG Repo | 风险 | 运行时仍 Memory；迁移 `0005_*` 未对本波验 upgrade |
| `LA_ADMIT_*` | 风险 | 配置＋单测有；**受理路径未强制** |
| COND-MJ-01～06／DRILL／FZ | 不做本波 | 计划仍有效；不得勾全表绿 |

---

## 4. 发布／下一波建议

- **骨架：** 有条件通过 → 可排灵枢教学图／后续实现波次。
- **禁止：** 以本抽检冒充演练／FZ／发布准入。
- **下一测波：** PG 持久化接好后补 ADM／fencing 集成；admit 强制落地后加负向用例。
