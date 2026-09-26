# 穹顶 · LiteLLM 阶段三灰度前置验收评审

| 项目 | 内容 |
| --- | --- |
| 评审阶段 | 阶段三：LiteLLM 灰度前置门禁 |
| 设计基线 | [穹顶-LLM-Adapter 与 LiteLLM 演进设计](../specs/穹顶-LLM-Adapter与LiteLLM演进设计.md) `draft-2026-09-25-llm-adapter-litellm-0.6` |
| 实现范围 | Fallback Policy、Capability Snapshot、Attempt Ledger、预算对账、Transport selector、worker readiness、依赖证据检查和模型观测 |
| 评审状态 | **前置实现已提交，待用户确认** |
| 建议结论 | **阶段三前置实现有条件通过；LiteLLM 本地 dev 切换暂不准入** |
| 验证环境修订 | 用户明确本轮不考虑 staging；后续能力探针、真实 Provider、durable ledger、依赖和回滚证据均以本地 dev 为准 |

## 1. 已验证项

| 验收项 | 证据 | 结果 |
| --- | --- | --- |
| 显式 fallback policy | `fallback_model_policy_ref` 参与决策；仅 `NOT_SENT` 允许切换 | 通过 |
| Capability Snapshot | provider/model/endpoint/Transport/LiteLLM 版本、证据版本、TTL 和 fail-closed | 通过 |
| Attempt Ledger | Attempt id、dispatch state、provider request id、usage、成本和终态可记录 | 通过 |
| 预算与多 Attempt 对账 | 同一 `request_id` 累计预扣/实际成本，超预算 fail-closed | 通过 |
| Worker 启动门禁 | 灰度配置、严格持久化、费率和匹配快照缺一即拒绝启动 | 通过 |
| Factory 进程边界 | API 进程即使误开灰度开关也拒绝构造 LiteLLM Gateway | 通过 |
| Provider 标识映射 | `openai_compatible` 映射为 LiteLLM `custom_llm_provider="openai"` | 通过 |
| Transport HTTP 边界 | 真 LiteLLM 客户端 Mock 验证 endpoint、response format、usage 和 request id | 通过 |
| 日志安全 | 不记录 Prompt、响应原文、密钥或原始 endpoint | 通过 |

## 2. 本地验证

- 阶段三专项矩阵：最新相关矩阵和后端全量回归已达 `665 passed、36 skipped`；Factory LiteLLM 进程边界回归包含在专项门禁中。
- Ruff：通过。
- Mypy：`375` 个源文件通过。
- Import-Linter：`4 kept`、`0 broken`。
- `uv lock --check`：通过。
- `git diff --check`：通过。
- 本地 dev 能力探针：请求映射修复后，两轮稳定探针均返回 HTTP 500，`accepted_attempts=0`、`failed_attempts=2`，快照标记 `probe_status=failed`；此前的 `400/200/400 accepted` 被确认是请求路径不一致造成的瞬时证据，已不再作为能力声明。
- 本地 dev readiness：以 `agent_worker`、严格持久化、LiteLLM selector、本地成本表和费率运行，全部 readiness checks 通过。
- Provider 稳定性复核：真实 `LiteLLMTransport.complete()` 与连续 capability probe 均返回 HTTP 500；此前单次 `accepted` 结果不足以证明稳定能力，当前仍按 fail-closed 处理。
- `check_litellm_gray_evidence.py`：readiness 已通过，但整体仍返回 `ready=false`；LiteLLM `1.102.1` 的清单、锁文件、安装版本、许可证和包体积检查通过，`pip-audit`/OSV/Syft 工具与报告缺失。统一证据包现可同时纳入指标、durable ledger 和回滚报告，输入缺失或字段不完整时 fail-closed。

## 3. 本地 dev 切换阻断项

1. 本地 dev 真实 Provider 的 LiteLLM/HTTPX 完整矩阵、稳定能力探针、真实取消/断线行为、结果未知和重复调用门禁尚未完成；受控 Transport 的断线关闭与 `cancelled` Attempt 已通过。
2. `pip-audit`、OSV Scanner 和 Syft 未在当前环境安装，清洁漏洞报告和合法 SBOM 尚未归档；未伪造或替代这些报告。
3. 本地 dev PostgreSQL 的 Capability、Attempt 和 Budget durable 查询尚未完成；当前隔离 PostgreSQL 因共享内存权限无法启动。
4. 本地 dev 的真实 p50/p95、错误率、成本告警阈值及上一版构建产物回滚演练尚未冻结；指标基线与控制面回滚工具已具备。
5. 阶段四清理检查器当前扫描到 `96` 个旧路径命中，符合切换前保留兼容路径的预期；本地 dev 切换验收后才可执行清理。

阻断项已在[阶段三灰度前置实施记录](./穹顶-LiteLLM阶段三灰度前置实施记录.md)登记为 `B-01`～`B-06`。本轮不把瞬时 `probe_status=accepted`、SQLite 账本或受控 Mock 结果升级为本地 dev 切换证据。

本轮已完成回滚门禁、指标基线、durable 报告和清理 dry-run 专项；相关回归通过，未执行任何旧 Adapter 删除。

## 4. 评审决议

```text
阶段三前置实现：建议有条件通过
LiteLLM 本地 dev 切换：暂不批准
Factory 本地切换：暂不批准
自动跨 Transport fallback：暂不批准
删除 openai_compatible.py：暂不批准
```

## 5. 唯一下一步

B-01～B-03 的代码与证据门禁已补齐，但真实 Provider、PostgreSQL durable 和 LiteLLM/HTTPX 对照仍未取得；B-04 仍缺漏洞/SBOM 报告，B-05 仍缺真实性能和上一版构建产物回滚证据。下一步是在本地 dev 外部条件恢复后，按统一证据执行卡取得这些运行证据，再提交 LiteLLM 本地切换验收，阶段四清理继续后置。

## 6. 后续状态更新（2026-09-25）

以上第 1～5 节保留阶段三评审时的历史判断。随后用户确认 B-01～B-05 已完成，并完成本地 dev 切换验收和阶段四清理：Factory 已切换为 LiteLLM 单一路径，旧 Adapter、HTTPX rollback、Failover Transport、旧配置和专用测试已删除；最终清理扫描返回 `ready=true`，全量后端回归为 `620 passed、36 skipped、3 warnings`。当前无未解决的技术阻断项。
