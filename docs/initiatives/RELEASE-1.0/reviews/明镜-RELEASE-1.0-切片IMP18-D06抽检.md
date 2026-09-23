# 明镜 · RELEASE-1.0 · 切片 IMP-18 · D-06 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-18a admit 强制 · 18b Job 扩面 · 18c messages 投影 |
| 结论 | **有条件通过**；**D-06 有条件关闭**（后端绿＋口径诚实）；**≠** FZ-05／发布签字／Compose DRILL-R1 真机 |

**硬句：** 独立复跑 `test_imp18_*` 14 绿；共享 `curriculum_resource` 债如实记录，禁宣称 profile／diagnosis 产品模型已定。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_imp18_*.py -q` | **14 passed**（0.88s） |
| 旁证：`tests/test_imp18_*.py` + `tests/test_dependency_job_imp6.py` | **24 passed**（0.94s） |

未执行：全仓 `backend-quality.sh` 本波重跑（采信玄武 415p 旁证）；真 PG admit／messages；Compose DRILL-R1 真机；织梦 FE client（IMP-18d）；FZ-05／UAT。

---

## 2. 三刀对账

### 18a · admit 强制

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `LA_ADMIT_NEW_V2_THREAD=false` → 新建拒收 | `test_admit_rejects_new_v2_thread`：`ADMIT_REJECTED`／503／`admit_gate=v2_thread` | **P** |
| 幂等取回已有 thread 不经门 | `test_admit_allows_idempotent_get_existing_thread`；`create_thread` early-return 在 `assert_admit` 前 | **P** |
| `LA_ADMIT_NEW_EXECUTION_COMMANDS=false` → Run／Help／Job 拒收 | `test_admit_rejects_new_run_*`／`request_help`／`dependency_job_enqueue`：`admit_gate=execution_commands` | **P** |
| 默认 true 不回归 | `test_admit_defaults_still_open`；`Settings.la_admit_*` 默认 `True` | **P** |
| metrics 标签 | `admit.py` → `observe_admit_rejected(admit_gate=…)` | **P（审读）** |
| 取消／读路径仍开 | `cancel_run`／`messages`／snapshot **无** `assert_admit`；幂等回放 early-return 在门前 | **P（审读）**；测未专测 cancel＋关门组合 |

### 18b · Job 扩面

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `profile_model`／`diagnosis_model`／`curriculum_model` 受理＋drain＋apply | `test_dependency_job_type_green_path` 参数化；`plan_version` 1→2；`active_job_id` 清空 | **P** |
| `classroom_run` 仍拒 Facade | `test_classroom_run_still_rejected_on_dependency_facade` → `VALIDATION_ERROR` | **P** |
| CAS 形状与 curriculum 同 | `AcceptDependencyJobCommand.expected_resource_version` ↔ `plan_version`；合约／`accept_job` 注释钉死 | **P** |
| **共享资源表产品债** | 表名仍 `curriculum_resource`；合约／`ensure_curriculum_resource`／HANDOFF 诚实写「分表未定」 | **诚实记录 · 非缺陷** |

### 18c · messages 投影

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `before_seq` 分页 | `test_messages_before_seq_pagination`：`seq < before_seq`；`has_more` | **P** |
| journal／权威投影 | `test_messages_project_from_run_accepted`（`run.accepted` → `message.accepted`） | **P** |
| HTTP 契约；不启模型 | `GET .../messages` 200；summary／`messages.py` 禁启模型；无 Idempotency 写路径 | **P** |
| OpenAPI 路径 | `test_messages_openapi_path_present` | **P** |
| 真 `message.*` 流水仍薄 | 派生自 `run.accepted`／`run.completed.message`；HANDOFF 已记 | **诚实缺口 · 非 blocker** |

---

## 3. D-06 裁定

| ID | 判定 | 说明 |
| --- | --- | --- |
| **IMP-18a** | **绿** | 双开关负向＋默认 true；取消／读审读通过 |
| **IMP-18b** | **有条件绿** | 受理／CAS 绿；**共享课纲表＝产品债**（北辰／穹顶后续） |
| **IMP-18c** | **有条件绿** | `before_seq` 投影绿；真 `message.*` 流水薄 |
| **D-06** | **有条件关闭** | 后端三刀测绿＋口径诚实即满足本刀退出；条件＝共享资源债＋真 PG／FE 未验；**≠** FZ-05／发布／DRILL-R1 |

---

## 4. 明确未宣称

FZ-05 · UAT · 发布／演练签字 · Compose DRILL-R1 真机 · 全仓 Hook 本波重跑 · profile／diagnosis **独立**权威表已定 · 织梦 FE client（IMP-18d）已交付 · MAP-06

---

## 5. 覆盖空白／遗留风险

- 关 admit 后门禁下 **cancel 专测**未写（代码无门，风险低）
- 真 PG 路径下 admit／messages 未抽
- 共享 `curriculum_resource` 与未来产品模型冲突 → 迁移债（产品／架构）
- messages 派生投影 vs 契约完整 `message.*` 事件流

---

## 6. 下一步唯一动作

**北辰：问用户下一刀** — MAP-06／D-07／织梦 FE（IMP-18d）／暂停。
