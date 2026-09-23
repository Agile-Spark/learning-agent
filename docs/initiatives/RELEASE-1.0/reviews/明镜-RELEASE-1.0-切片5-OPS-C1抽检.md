# 明镜 · RELEASE-1.0 · 切片 5 · OPS-C1／CAS 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-6a–d · OPS-C1 §1 · `AC-H3-01～04`（玄武 Memory 路径） |
| 结论 | **有条件通过**；≠ 发布／YZ／DRILL 全绿 |

**硬句：** 本波仅 OPS-C1／CAS 冒烟；不签 YZ-AC；不跑全量演练。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_dependency_job_imp6.py -q` | **10 passed**（1.01s） |

未跑全仓 Hook／YZ／DRILL；未接 PG 真库。

---

## 2. 审读清单（必须项）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| OPS-C1 终名字段 | `DependencyJobView`／`test_ops_c1_contract_fields_present`：`task_type`…`apply_status`／`failure_code` 齐全；默认 `conflict_reject` | **P** |
| `apply_status` ⊥ `failure_code` | 独立字段；模型失败→`not_applied`+`MODEL_TIMEOUT`；成功应用→`applied`+`failure_code=None` | **P** |
| 默认 `conflict_reject` | `DEFAULT_CONCURRENCY_POLICY`；非默认受理 400；在途／版本不符 409 | **P** |
| 模型成功 ≠ `applied` | `apply_model_result`：先 CAS 再写权威；版本 bump→`superseded` 且权威未改 | **P** |
| Worker 无直写权威 | `dependency_drain` 仅 Facade；`test_worker_drain_does_not_import_resource_writes` | **P** |

---

## 3. 覆盖路径 ↔ AC-H3

| 路径／ID | 测／代码 | 判定 |
| --- | --- | --- |
| **`applied`** | `test_e2e_applied_*`／`test_api_accept_then_worker_applied`；`plan_version`+1 | **P** |
| **在途拒绝** | `test_conflict_reject_inflight_*`（Facade＋API 409 `RESOURCE_IN_FLIGHT`） | **P** |
| **`superseded`** | `test_cas_superseded_*`：模型成功仍 `superseded`／`VERSION_MISMATCH`；权威不回写 | **P** |
| **AC-H3-01** | snapshot＋`expected_resource_version` | **通过** |
| **AC-H3-02** | 陈旧→`superseded` | **通过**（本切片） |
| **AC-H3-03** | drain 无 `save_resource` | **通过** |
| **AC-H3-04** | 默认 `conflict_reject` | **通过** |

受理侧版本不符→`RESOURCE_VERSION_CONFLICT`（拒绝入队）亦有测；与 apply 侧 `superseded` 正交。

---

## 4. 遗留风险（缺口，不扩本切片 blocker）

| ID | 说明 | 严重度 |
| --- | --- | --- |
| R-OPS5-01 | `profile_model`／`diagnosis_model` 受理未实现（enum 已留） | 中 |
| R-OPS5-02 | `serial`／`replace_inflight` 拒收未实现 | 低 |
| R-OPS5-03 | Memory≠PG；无迁移；≠生产权威 | 高（发布前） |
| R-OPS5-04 | 未接既有 `plan_generate`／mvp54 权威表；双路径并存 | 中 |

---

## 5. 明确未宣称

YZ-AC · DRILL 全绿 · OPS-C2～C4 取证 · PG／生产接线 · profile／diagnosis 完整路径

---

## 6. 下一步唯一动作

**北辰：排切片 6（演练／夹具）**。本波 CAS 冒烟有条件通过；R-OPS5-* 作债账，勿冒充 OPS-C1 交付全绿。
