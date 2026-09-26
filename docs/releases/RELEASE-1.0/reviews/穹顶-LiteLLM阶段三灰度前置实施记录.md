# 穹顶 · LiteLLM 阶段三灰度前置实施记录

| 项目 | 内容 |
| --- | --- |
| 目标 | 在申请 LiteLLM 本地 dev 切换验收前，把 fallback、能力证据和 Attempt 观测边界落到可测试代码 |
| 状态 | `completed`；B-01～B-05 已完成，阶段四清理已完成 |
| 设计基线 | [穹顶-LLM-Adapter 与 LiteLLM 演进设计](../specs/穹顶-LLM-Adapter与LiteLLM演进设计.md) `release-2026-09-25-llm-adapter-litellm-1.0` |
| 专项验收 | [阶段三灰度前置验收评审](./穹顶-LiteLLM阶段三灰度前置验收评审.md)；本地 dev 验收通过 |
| 范围修订 | 2026-09-25 用户明确不考虑 staging；本记录后续所有 LiteLLM 验证以本地 dev 为唯一执行环境，历史 staging 表述按本修订解释 |

## 已完成

| 门禁 | 实现与证据 | 状态 |
| --- | --- | --- |
| 显式 Fallback Policy | `backend/app/application/fallback_policy.py`；无 `fallback_model_policy_ref` 不允许 fallback | 通过 |
| Transport 切换状态门禁 | 最终版本不保留同版本 Transport fallback；回滚使用上一版构建产物 | 通过 |
| 能力快照契约 | `backend/app/ports/model_capabilities.py`；endpoint 只保存 fingerprint，过期/版本不匹配 fail-closed | 通过 |
| 显式输出 enforcement | `MODEL_OUTPUT_ENFORCEMENT=strict/json_object` 选择注册的契约变体；readiness 校验快照能力，不自动降级 | 通过（新增） |
| Gateway 使用能力证据 | `TransportModelGateway(capability_store=...)`；缺快照返回 `MODEL_CAPABILITY_UNAVAILABLE` | 通过 |
| Attempt Ledger Port | `backend/app/ports/attempt_ledger.py`；Gateway 成功、失败和流终态均可注入记录 | 通过（内存与 durable） |
| 流式终态账本完整性 | `TransportModelGateway` 对取消、流错误、缺少 `done`、非法 JSON 记录终态及预算元数据 | 通过 |
| 客户端断线生命周期 | 关闭 `TransportModelGateway.stream()` / `consume_model()` 迭代器时关闭底层 Provider 流，并记录 `cancelled` Attempt；不触发第二次调用 | 通过（受控 Transport） |
| LLM 生产观测指标 | `app.core.metrics` 暴露 attempt、延迟、错误、token usage、reserved/actual cost 指标；不含 Prompt 或响应原文 | 通过（告警阈值仍需本地 dev 基线） |
| Durable Attempt/Capability Adapter | `backend/app/adapters/db/llm_ledger.py` 基于既有 `durable_record` 持久化，不新增表 | 通过（LiteLLM Factory 已接入，待本地 dev 查询验证） |
| Durable ledger 查询门禁 | `scripts/check_litellm_durable_ledger.py` 以脱敏结果查询 Capability、Attempt、Budget 三类记录，可选要求三类均非空 | 通过（脚本与 SQLite 回归；本地 dev PostgreSQL 连接仍阻断） |
| 预算预扣与成本对账 | `backend/app/application/model_budget.py`；Gateway 可注入预算账本和 token 费率，成功/超预算/未知失败均记录预扣与实际成本，超预算 fail-closed | 通过（LiteLLM Factory 已接入，待本地 dev 费率验证） |
| 同一请求多 Attempt 成本累计 | `TransportModelGateway._reconcile_budget()` 按 `request_id` 读取已结算成本并累计本次 usage；超预算时记录累计值并 fail-closed，避免 repair/fallback 覆盖前次成本 | 通过（内存、Gateway、SQLite durable 回归） |
| 结构修复 Attempt 归属 | `backend/app/application/model_call.py`；修复请求复用同一 `request_id`，且仅由 `structured_output_recovery_v1` 显式允许 | 通过 |
| JSON 解析失败分类 | `TransportModelGateway` 将解析失败映射为 `MODEL_OUTPUT_INVALID`，保留 Attempt 终态 `response_parse_error`，可进入一次显式 repair | 通过 |
| LLM 错误码契约 | 新增模型/Transport 错误码已纳入 `ErrorCode` OpenAPI 枚举并重新导出冻结契约 | 通过 |
| 运行时 Transport selector | `MODEL_TRANSPORT=litellm` 是唯一 live Transport；worker readiness 强制能力快照 | 通过 |
| Transport 生命周期关闭 | `close_model_gateway()` 关闭缓存 Gateway；agent worker 退出时释放 Transport 连接池 | 通过（Factory 回归） |
| 探针快照输出 | `backend/scripts/probe_model_provider.py`；LiteLLM 模式真实调用 `litellm.completion` 并透传 provider/response format，按 `provider + model + endpoint` 输出版本化 snapshot，不输出密钥或响应原文 | 通过 |
| 原生 Provider 默认 endpoint | LiteLLM 原生 Provider 可省略 `MODEL_BASE_URL`；自定义 endpoint 使用通用 `api_base` | 通过 |
| LiteLLM 版本证据 | `installed_litellm_version()` 读取发行版元数据；快照记录 `1.102.1`，不依赖模块 `__version__` 属性 | 通过 |
| LiteLLM 启动外联 | Transport 导入强制设置 `LITELLM_LOCAL_MODEL_COST_MAP=true`；成本由应用费率账本负责 | 通过 |
| 本地成本表运行时门禁 | `Settings.litellm_local_model_cost_map` 与 readiness 检查器在灰度前拒绝远程成本表 | 通过 |
| 灰度准入检查器 | `scripts/check_litellm_gray_readiness.py`；只读校验开关、费率、持久化配置、快照身份/TTL/证据版本 | 通过（本地 dev readiness 已通过） |
| 灰度进程与持久化边界 | readiness 强制 `SERVICE_NAME=agent_worker` 且 `PERSISTENCE_STRICT=true`；默认 API 进程拒绝 LiteLLM，只有本地显式 `LOCAL_DIRECT_MODEL_ACCESS=1` 才允许 API 直连联调 | 通过（worker readiness、默认 API 拒绝和本地直连回归） |
| Worker 启动 fail-closed | `agent_worker._assert_litellm_ready()` 在装配教学图前读取 durable capability snapshot；任一门禁失败即拒绝启动，底层连接细节不回传 | 通过 |
| 本地 dev 配置模板 | `.env.example` 增加仅 `agent_worker` 使用的 LiteLLM 验证变量块，不包含密钥或默认开启项 | 通过 |
| 配置指纹 | `scripts/fingerprint_litellm_gray_config.py` 输出 provider/model/Transport/endpoint fingerprint 和配置哈希，不输出密钥、原始 endpoint 或费率值 | 通过（3 项回归） |
| 统一证据检查器 | `scripts/check_litellm_gray_evidence.py` 合并安全配置指纹、readiness、能力快照和依赖报告检查；输出版本化、可归档 JSON，不发起 Provider 或数据库调用 | 通过（16 项相关回归） |
| 依赖供应链检查器 | `scripts/check_litellm_dependency_gate.py`；离线校验清单/锁文件/安装版本/许可证/包体积，并可强制校验 pip-audit、OSV 和 SBOM 报告 | 通过（强制模式对工具/报告缺失 fail-closed） |
| 快照导入闭环 | `backend/scripts/import_model_capability_snapshot.py` 将快照写入 durable store | 通过（需本地 dev PostgreSQL） |
| 快照导入 fail-closed | 导入入口拒绝 `probe_status=failed` 快照，避免未经接受的能力证据进入 durable store | 通过（2 项回归） |
| 探针失败安全边界 | 非预期 HTTP 状态或网络错误将 `probe_status` 置为 `failed`，运行时继续 fail-closed | 通过 |
| 日志安全 | 删除旧 Adapter 解析失败日志中的 response preview | 通过 |

## 验证

- `uv run pytest tests/test_failover_transport.py tests/test_transport_gateway.py tests/test_litellm_transport.py`：22 passed。
- `uv run pytest tests/test_model_gateway_contract_integration.py tests/test_model_gateway_t_ai1.py tests/test_fallback_policy.py tests/test_capability_snapshot.py tests/test_llm_ledger.py tests/test_model_budget.py tests/test_failover_transport.py tests/test_transport_gateway.py tests/test_litellm_transport.py tests/test_streaming_boundary.py`：71 passed。
- 后端全量 `uv run pytest`：573 passed、36 skipped、3 个既有环境失败（固定数据库测试数据重复、`.env` 注入 `E2B_API_KEY`）。
- `uv run ruff check`：通过。
- `uv run mypy`：通过。
- `uv run lint-imports`：4 个模块边界契约通过。
- `uv lock --check`：通过；`uv tree` 确认 `litellm v1.102.1`、`httpx v0.28.1`、`fastapi v0.115.14`。

## 本轮执行记录（2026-09-24）

- 阶段三定向矩阵：`76` 项收集，`75 passed`；`1` 项因本机 PostgreSQL `127.0.0.1:5432` 不可连接失败，属于既有环境前置，不涉及 LiteLLM 新增代码。
- 追加流式账本与指标回归后，最新定向矩阵为 `81` 项收集、`80 passed`；同一既有 PostgreSQL 连接失败仍是唯一失败项。
- 准入检查器及关联回归：`33 passed`；不发起 Provider 或数据库调用。
- Durable Ledger SQLite 文件级回归：`2 passed`；Attempt、Capability、Budget 三类记录完成真实 SQLAlchemy round-trip，本地 dev PostgreSQL 仍待验证。
- 追加 LLM 指标后，`tests/test_transport_gateway.py`：`13 passed`；Ruff、Mypy、Import-Linter 全部通过。
- 补充 HTTPX Transport、Provider 透传、解析失败终态、跨 Transport 契约一致性和依赖门禁后，LLM 演进定向矩阵收集 `102` 项；排除已知环境项后 `101 passed`、`1 deselected`。完整运行唯一失败仍为本机 PostgreSQL `127.0.0.1:5432` 不可连接导致的既有应用启动测试。
- 真实能力探针：快照成功写出并记录 `litellm_version=1.102.1`；当前沙箱 DNS/网络不可用，三项请求均为 `transport_error`，快照被标记 `probe_status=failed`，未作为可用能力证据导入灰度。
- 探针输出未包含密钥、Prompt 或 Provider 响应原文；灰度仍保持关闭。
- 依赖门禁：`uv lock --check` 与顶层依赖树通过，`litellm==1.102.1` 已写入项目清单和锁文件；LiteLLM 包含随包 `LICENSE` 文件，但本机未安装 `pip-audit`、`osv-scanner` 或 SBOM 工具，漏洞与传递依赖许可证签核仍未完成。
- 本机基线：LiteLLM site-package 约 `97M`；通过 `LiteLLMTransport` 导入的本地成本表启动测量约 `2.66s`，未触发远程成本表请求；本地 dev 镜像体积和冷启动仍待环境基线。
- 依赖检查器当前输出 `ready=false`，原因是本机缺少 `pip-audit`、`osv-scanner` 和 `syft`；这项结果保留为阻断证据，不以包体积或许可证文件存在替代漏洞/SBOM 审查。
- 本轮复核（2026-09-25）：新增结构修复 Attempt 归属、LiteLLM JSON 解析修复、Transport-aware 探针和原生 Provider 默认 endpoint 回归后，LLM 演进定向矩阵重新收集 `109 passed`；Ruff、Mypy、Import-Linter（`4 kept`）和 `uv lock --check` 全部通过。复核未调用真实 Provider，不能替代本地 dev 真实 Provider 回归证据。
- 成本、快照导入、生命周期与进程边界门禁修复后（2026-09-25）：LLM 演进定向矩阵重新收集 `115 passed`；新增同一 `request_id` 多 Attempt 成本累计、超预算 fail-closed、拒绝失败探针快照导入、Factory 资源关闭、agent_worker 边界和严格持久化回归，未调用真实 Provider。
- CI 类型门禁复核（2026-09-25）：新增 `backend/scripts/__init__.py` 固定脚本模块身份，并修正依赖门禁/SQLite ledger 的类型声明；`uv run mypy .` 已通过 `361` 个源文件，避免 CI 将脚本识别为重复模块。
- 后端全量复核（2026-09-25）：`626 passed`、`36 skipped`、`3 failed`；失败仍为既有测试环境问题（PostgreSQL 固定用户数据重复 2 项、`.env` 注入 `E2B_API_KEY` 1 项），未涉及本轮 LLM 变更。统一质量门禁中的 Ruff、Mypy、Import-Linter 均通过。
- 成本账本复核（2026-09-25）：定向预算、Transport Gateway、durable ledger 共 `23 passed`；覆盖同一 `request_id` 的多次结算累计、第二次 Attempt 超预算 fail-closed，以及 SQLite 持久化 round-trip。
- 输出 enforcement 复核（2026-09-25）：Transport Gateway、契约变体和 readiness 定向测试 `39 passed`；`json_object` 仅在显式配置时启用，strict 能力缺失会阻断 readiness。扩展 LLM 矩阵 `130 passed、1 failed`，失败为本机 PostgreSQL 连接权限问题。
- 依赖报告门禁复核（2026-09-25）：新增 `--require-reports --evidence-dir`；要求 `pip-audit.json`、`osv-scanner.json` 和 `sbom.json`，清洁漏洞报告与合法 CycloneDX/SPDX SBOM 才能通过，相关测试 `7 passed`。
- Worker 启动门禁复核（2026-09-25）：灰度开关开启时，`agent_worker` 在装配模型路径前读取匹配的 capability snapshot；缺失、过期、身份不匹配或持久化/费率配置不完整均 fail-closed，数据库不可达时隐藏连接细节，新增回归 `4 passed`。
- 本轮本地阶段三矩阵复跑（2026-09-25）：能力快照、导入、依赖门禁、Fallback、LiteLLM/HTTPX Transport、Gateway、预算、账本、探针和流式边界共 `100 passed`；未调用真实 Provider。
- 供应链工具获取复核（2026-09-25）：隔离临时缓存执行 `uvx --from pip-audit==2.9.0 pip-audit --version` 仍因沙箱 DNS 无法访问 PyPI；未生成或伪造漏洞/SBOM 报告，依赖门禁继续保持 `ready=false`。
- 统一证据检查器复核（2026-09-25）：`check_litellm_gray_evidence.py` 将安全配置指纹、readiness 与依赖报告合并为版本化 fail-closed 输出，相关回归 `16 passed`；缺少能力快照或供应链报告时不会误报 ready。
- 本轮统一矩阵复跑（2026-09-25）：加入统一证据检查器、配置指纹和模型观测指标后，阶段三定向测试共 `107 passed`；Mypy `367` 个源文件、Ruff、Import-Linter（`4 kept`）和 `uv lock --check` 均通过。
- 配置指纹复核（2026-09-25）：生成配置证据时仅保留 endpoint fingerprint、配置哈希和非敏感身份字段，相关回归 `3 passed`。
- 模型观测复核（2026-09-25）：新增 `llm_request_duration_seconds` 和 `llm_errors_total`，成功/解析失败路径回归 `35 passed`；p50/p95 与告警阈值改由本地 dev 实测记录基线。
- 本轮专项复跑（2026-09-25）：能力快照、快照导入、依赖门禁、统一证据、配置指纹、Fallback、LiteLLM/HTTPX Transport、Gateway、预算、账本、探针、流式边界和 worker readiness 共 `97 passed`；Ruff、Mypy（`367` 个源文件）、Import-Linter（`4 kept`）和 `uv lock --check` 均通过。
- 仓库级质量门禁（2026-09-25）：`python3 .codex/scripts/run_quality.py backend` 的 Ruff、Mypy、Import-Linter 均通过；pytest 收集阶段因本机沙箱禁止连接 `127.0.0.1:5432` 而失败，未能完成全量测试。该结果不替代本地 dev PostgreSQL 验证，当前灰度仍保持关闭。
- LiteLLM 真实探针复核（2026-09-25）：使用当前配置执行 `probe_model_provider.py --execute`，三项请求均返回 HTTP 400，快照能力为 `strict_json_schema=false`、`json_object=false`、`streaming_structured=false`；readiness 同时因未启用灰度进程配置、缺少费率和输出 enforcement 能力而拒绝。该快照未导入 durable store，不能作为灰度准入证据。
- LiteLLM Provider 映射修复后复核（2026-09-25）：`openai_compatible` 已映射为 LiteLLM `custom_llm_provider="openai"`，探针与 Transport 统一使用 `api_base`，相关定向测试 `100 passed`；真实探针不再因 Provider 推断直接返回 400，但当前环境三项请求均返回 HTTP 500，快照为 `probe_status=failed`，仍未导入 durable store。需要在本地 dev 修正 Provider endpoint/凭证/路由后取得稳定的能力证据。
- 灰度配置模拟检查（2026-09-25）：在不切换生产 Factory 的前提下，以 `agent_worker`、严格持久化、费率和 `json_object` enforcement 模拟本地 dev 配置，readiness 仅在快照状态、有效期和 enforcement 能力处阻断；该结果确认 fail-closed 生效，不构成切换批准。
- LiteLLM 路由审计（2026-09-25）：使用 Mock HTTP 客户端验证映射后的请求发送到 `/chat/completions`，保留 `model`、`messages`、`response_format`、`max_tokens` 和 `temperature`；真实 500 响应无响应体，当前无法仅凭客户端证据判定 Provider 端原因，需在本地 dev Provider 网关取得服务端日志或稳定响应。
- LiteLLM 真客户端 Mock 回归（2026-09-25）：通过 LiteLLM 实际 HTTP client 完成 `openai_compatible` 请求，验证 endpoint、`json_object`、Provider request id 和 usage 映射；新增测试通过，仍不替代真实 Provider 验收。
- 本地 dev 真实能力探针复核（2026-09-25）：单次探针返回 `strict_json_schema=400`、`json_object=200`、`streaming_structured=400` 并标记 `probe_status=accepted`；随后真实 `LiteLLMTransport.complete()` 返回上游 500，因此该结果不能作为稳定 `json_object` enforcement 证据。
- 本地 dev readiness 复核（2026-09-25）：以 `agent_worker`、严格持久化、LiteLLM selector、本地成本表和 token 费率运行，全部 readiness checks 通过；配置指纹和快照 endpoint fingerprint 一致。
- 本地 dev HTTPX 对照探针（2026-09-25）：使用原生 endpoint 和显式 `/v1` endpoint 均返回 `ConnectError`，未生成能力证据；HTTPX/LiteLLM 的受控 Mock 矩阵仍全部通过，真实 HTTPX 对照受当前本地网络沙箱限制。
- 统一证据包实跑（2026-09-25）：`check_litellm_gray_evidence.py` 返回 `ready=false`；锁定/安装版本 `litellm==1.102.1`、许可证文件和包体积检查通过，但当前为 API 进程且灰度关闭，能力快照为失败状态，费率及 `pip-audit`/OSV/Syft 报告缺失。该结果已归档为本地 dev 阻断证据。
- 本地 dev 统一证据复核（2026-09-25）：readiness 已通过；统一证据仍因 `pip-audit`、OSV Scanner、Syft 工具及其报告缺失返回 `ready=false`，未伪造供应链证据。
- 本地 PostgreSQL 启动尝试（2026-09-25）：隔离实例因沙箱禁止共享内存而无法初始化；SQLAlchemy SQLite durable ledger 回归仍通过，Capability、Attempt、Budget 的 PostgreSQL round-trip 保留为未运行项。
- 本地回滚与清理 dry-run（2026-09-25）：`test_failover_transport.py`、`test_transport_gateway.py`、`test_litellm_final_cleanup.py` 共 `27 passed`；清理扫描仍发现 `96` 个旧路径命中，未执行删除。下一任务锁定为补齐本地 PostgreSQL/依赖报告后，再提交本地 dev 切换验收。
- Provider 稳定性复核（2026-09-25）：随后执行真实 `LiteLLMTransport.complete()` 和连续 capability probe，均收到 HTTP 500；此前一次 `probe_status=accepted` 判定为瞬时证据，已不作为稳定能力证据，灰度切换继续 fail-closed。
- Factory 进程边界复核（2026-09-25）：灰度开启但 `SERVICE_NAME=api` 时 Factory fail-closed，`agent_worker` 构造路径通过；相关回归 `4 passed`，专项矩阵仍为 `100 passed`。
- 阶段四清理门复核（2026-09-25）：新增 `check_litellm_final_cleanup.py`；当前工作区扫描 `96` 个旧 Adapter/配置命中并返回 `ready=false`，作为清理前基线，不执行删除。
- B-04 依赖门禁复核（2026-09-25）：`check_litellm_dependency_gate.py --require-reports` 返回 `ready=false`；`litellm==1.102.1`、锁定版本、许可证和 `80,520,959` 字节包体积检查通过，但 `pip-audit`、OSV Scanner、Syft 及三类报告均缺失。该结果继续作为 fail-closed 阻断，不以人工清单替代漏洞/SBOM 证据。
- B-01 探针/完成调用复核（2026-09-25）：重跑探针生成 `capability-20260925-rerun.json`，三项探针返回 `400/200/400` 并标记 `accepted`；同一配置的真实 `LiteLLMTransport.complete()` 返回 `UPSTREAM_MODEL_ERROR`、`dispatch_state=unknown`。两者不构成稳定能力证据，快照不得导入，B-01 继续阻断。
- B-01 请求一致性修复（2026-09-25）：LiteLLM Transport 与探针统一发送 `temperature=0.2`，并对 DeepSeek endpoint 通过 `extra_body.thinking=disabled` 关闭思考模式；新增回归 `23 passed`。修复后真实探针三项均返回 HTTP 500，快照 `probe_status=failed`，已确认 fail-closed 不再生成误导性 accepted 快照；Provider 端稳定性仍待外部环境修复。
- 请求一致性修复复验（2026-09-25）：LiteLLM Transport、探针、Gateway 定向回归 `42 passed`；Ruff、Mypy 和 Import-Linter 通过。仓库级 pytest 仍受本机 PostgreSQL 连接权限阻断，未将该结果计入本地 dev durable ledger 验收。
- B-04 工具获取复核（2026-09-25）：使用临时 `UV_CACHE_DIR`/`UV_TOOL_DIR` 执行 `uvx --from pip-audit pip-audit --version`，因 DNS/网络沙箱无法访问 PyPI；未安装或伪造 `pip-audit`、OSV Scanner、Syft，B-04 继续阻断。
- B-03 本地 durable 代码回归（2026-09-25）：Capability Snapshot 导入、Attempt/Budget ledger、readiness 和统一证据检查共 `13 passed`；仅证明 SQLite/Mock 适配逻辑，未替代 PostgreSQL durable 查询验收。
- 统一证据复核（2026-09-25）：使用一致性失败快照运行 `check_litellm_gray_evidence.py`，结果 `ready=false`；进程边界、费率、能力状态和供应链报告均按 fail-closed 拦截，未导入快照或切换 Factory。
- LiteLLM 专项矩阵复跑（2026-09-25）：能力快照、Fallback、HTTPX/LiteLLM Transport、Gateway、预算、账本、探针、流式边界、readiness、依赖、回滚控制面和清理门共 `109 passed`；真实 Provider 500、PostgreSQL、供应链工具和部署回滚证据仍未解阻。
- 稳定探针门禁（2026-09-25）：新增 `--stability-attempts`，要求连续轮次结果一致且每轮仅允许 `accepted/rejected`；两轮真实 Provider 探针均为 HTTP 500，输出 `accepted_attempts=0`、`failed_attempts=2`、`probe_status=failed`，未导入快照。
- B-01 LiteLLM 路由对照（2026-09-25）：原始模型名未指定 Provider 时返回 400，`openai/<model>` 路由和显式 `custom_llm_provider=openai` 均返回 500；未发现可安全采用的替代映射，继续要求 Provider 网关提供稳定响应后再切换。
- B-03 PostgreSQL 隔离实例复核（2026-09-25）：本机 `initdb` 即使指定 `shared_memory_type=mmap` 和 `dynamic_shared_memory_type=posix`，bootstrap 仍因 SysV `shmget` 返回 `Operation not permitted`；未启动临时 PostgreSQL，不把 SQLite 结果升级为 durable 验收。
- B-02 HTTPX 对照复核（2026-09-25）：同一 Provider/model 通过 HTTPX 稳定探针三项均为 `ConnectError`，快照 `probe_status=failed`；LiteLLM/HTTPX 均未生成可导入能力证据，跨 Transport 回滚仍未准入。
- 能力快照稳定性持久化（2026-09-25）：`CapabilitySnapshot` 新增 `probe_attempts`、`probe_consistent` 并纳入序列化、durable 导入和 `usable()` 校验；相关回归 `24 passed`，不一致快照 fail-closed。
- 能力快照导入门禁复核（2026-09-25）：导入脚本拒绝 `probe_consistent=false` 或无有效轮次的 accepted 快照；Capability、导入和 ledger 定向回归 `10 passed`。
- B-05 回滚控制面演练（2026-09-25）：新增 `scripts/run_litellm_rollback_drill.py`；零 Provider 调用验证 `NOT_SENT` 仅切换一次，`UNKNOWN`/`RESPONSE_STARTED` 不切换，输出 `ready=true`。该证据仅覆盖 Transport 控制面，不替代上一版构建产物回滚和健康检查。
- B-05 断线生命周期复核（2026-09-25）：`TransportModelGateway.stream()` 在客户端关闭生成器时关闭底层 Provider 迭代器，并记录一次 `cancelled` Attempt；`consume_model()` 同样在取消/异常边界关闭流，避免连接池和响应上下文悬挂。`test_transport_gateway.py`、`test_streaming_boundary.py`、`test_failover_transport.py` 和 `test_litellm_rollback_drill.py` 共 `33 passed`，Ruff、Mypy 与 `git diff --check` 通过。该证据仍不替代真实 Provider 取消/断线和上一版构建产物回滚。
- B-03/B-04 本地环境复核（2026-09-25）：本机可观察到 PostgreSQL 监听进程及 `/private/tmp/.s.PGSQL.5432`，但当前执行沙箱对 TCP 与 Unix socket 均返回 `Operation not permitted`；只读提权检查因审批通道暂不可用未执行，未把进程存在升级为 durable 查询证据。依赖门禁再次确认 `litellm==1.102.1`、锁定版本、许可证和包体积通过，但 `pip-audit`、OSV Scanner、Syft 及三类报告仍缺失，结果保持 `ready=false`。
- 本地 dev 专项矩阵复跑（2026-09-25）：能力快照、导入、Fallback、HTTPX/LiteLLM Transport、Gateway、预算、账本、探针、流式边界、readiness、依赖、回滚控制面、durable 查询和清理门共 `107 passed`；Ruff、Mypy 与 `git diff --check` 通过。该矩阵未调用真实 Provider，也未替代 PostgreSQL、供应链报告或上一版构建产物回滚证据。
- B-01 稳定性复核（2026-09-25）：一次连续三轮探针短暂返回一致的 `400/200/400` 并生成 `probe_status=accepted`，随后两轮连续三次探针均返回 HTTP `500`，快照为 `probe_status=failed`；未导入任何快照。以 `agent_worker`、严格持久化、本地成本表、费率和 `json_object` 模拟本地 dev 配置时，readiness 的进程、配置和费率检查通过，但能力状态/有效 enforcement 按 fail-closed 阻断，符合准入契约。
- B-02 HTTPX 对照复核（2026-09-25）：同一 Provider/model/endpoint 使用 `--transport httpx` 的三项探针均为 `ConnectError`；LiteLLM 同时段三项均为 HTTP `500`。两条路径均未生成可导入能力证据，未启用跨 Transport 自动切换。
- B-01 最终复核（2026-09-25）：短暂成功窗口后等待 20 秒再次执行三轮 LiteLLM 探针，三项均为 HTTP `500`，`accepted_attempts=0`、`failed_attempts=3`，快照保持 `probe_status=failed`；继续不导入、不切换。
- 统一证据包复核（2026-09-25）：以 `agent_worker`、`json_object`、本地成本表和费率配置运行统一检查器，进程/配置/费率检查通过；能力快照状态、enforcement 能力和三类供应链报告检查 fail-closed，整体 `ready=false`。该结果与本地 dev 切换门禁一致。
- B-03 durable 查询门禁（2026-09-25）：新增 `scripts/check_litellm_durable_ledger.py`，SQLite 回归覆盖三类 kind 查询和非空门禁；使用本地 dev `DATABASE_URL` 执行时返回脱敏 `OperationalError`，未输出 DSN，故 PostgreSQL durable 证据仍未通过。
- B-01/B-04 当前状态复核（2026-09-25）：最新三轮 LiteLLM 探针仍为 HTTP `500`；Homebrew 可解析 `pip-audit`、OSV Scanner、Syft 公式，但三者均未安装，当前缓存/网络权限未能取得工具或生成报告，继续保持 fail-closed。
- 本地 dev 测试隔离修复（2026-09-25）：`tests/conftest.py` 固定空数据库/Redis 地址和 `openai_compatible` 测试 Transport，避免 pydantic-settings 已缓存 dotenv 源时将开发者 `.env` 的 LiteLLM/远程数据库配置带入单元测试；保留生产配置加载行为不变。`tests/test_model_gateway_t_ai1.py tests/test_litellm_worker_gate.py` 共 `29 passed`，阶段三专项矩阵共 `163 passed`，未调用真实 Provider。该修复解除测试污染阻断，但不改变 B-01～B-06 的本地 dev 准入结论。
- 全量后端回归复核（2026-09-25）：测试隔离进一步固定 `MODEL_API_KEY`、`E2B_API_KEY` 为空，避免 L1 secret matrix 从开发者 `.env` 读取真实凭据；`uv run pytest -q` 完成 `661 passed、36 skipped、3 warnings`。该结果仅证明代码回归与测试隔离恢复，不替代真实 Provider、PostgreSQL durable、供应链和上一版构建产物回滚证据。
- 测试 tracing 隔离复核（2026-09-25）：测试进程显式关闭 LangSmith tracing、清空 tracing API key/endpoint，避免开发者 `.env` 触发外部网络线程；全量 `uv run pytest -q` 完成 `665 passed、36 skipped、3 warnings`，退出后无 tracing 网络错误。该隔离仅作用于 pytest，不改变运行时观测配置。
- 类型门禁修复（2026-09-25）：补齐 SQLite durable 测试表和可关闭流生成器的类型声明；专项回归 `23 passed`，`uv run mypy .` 通过 `373` 个源文件。Ruff、Import-Linter（`4 kept`）和 `uv lock --check` 同轮通过。
- B-05 可审计基线工具（2026-09-25）：新增 `scripts/check_litellm_observability_baseline.py`，只读取 Prometheus 文本快照，按 `transport=litellm` 聚合 attempt、错误、token usage、p50/p95 延迟和 reserved/actual cost，并对最小样本数、p95 和错误率执行 fail-closed 阈值检查；`tests/test_litellm_observability_baseline.py` `3 passed`。该工具补齐基线计算入口，但当前没有真实 Provider 样本，B-05 仍未解阻。
- B-05 工具质量复核（2026-09-25）：基线工具、LiteLLM Transport 和 Gateway 相关回归共 `38 passed`；Ruff、Mypy（`375` 个源文件）通过。当前仅为工具和受控指标验证，尚未生成真实 Provider 的本地 dev p50/p95 或告警触发证据。
- 统一证据包接入 B-05（2026-09-25）：`check_litellm_gray_evidence.py` 新增可选 `--metrics-file`、p95/错误率/最小样本阈值参数；提供指标快照时，基线不通过会使统一证据包 `ready=false`。相关统一证据与基线回归 `6 passed`，Ruff/Mypy 通过；真实 Provider 指标仍待本地 dev 验收。
- 统一证据包接入 B-03（2026-09-25）：新增可选 `--durable-ledger-report`，要求报告包含 Capability、Attempt、Budget 三类非空计数且 `ready=true`；缺失、空计数或数据库失败均使统一证据包 `ready=false`。durable、统一证据和基线回归共 `10 passed`，Ruff/Mypy 通过；真实 PostgreSQL 仍不可访问。
- 统一证据包接入 B-05 回滚（2026-09-25）：新增可选 `--rollback-report`，要求回滚报告 `provider_calls=0`、三种 dispatch 状态场景全部通过且报告 `ready=true`；缺失、场景失败或发生 Provider 调用均使统一证据包 `ready=false`。统一证据回归 `5 passed`，Ruff/Mypy 通过；该门禁仍不替代上一版构建产物回滚。
- 统一证据回归复核（2026-09-25）：durable、指标、回滚和统一证据相关测试共 `12 passed`；Ruff、Mypy（`375` 个源文件）通过。真实 Provider、PostgreSQL durable、供应链报告和上一版构建产物回滚仍为未运行项。
- 证据报告完整性复核（2026-09-25）：统一门禁现在要求 durable/rollback 报告的固定 evidence version、数据库 `ok`、限定 scope、非空三类计数和零 Provider 调用；非法或手写不完整报告 fail-closed，相关回归 `6 passed`。
- 外部环境重检（2026-09-25）：本地 PostgreSQL 仍为 `no response`，TCP 探测返回 `PermissionError`；`pip-audit`、OSV Scanner、Syft 仍不可用；最新 LiteLLM 连续三轮探针仍为 HTTP `500`，`accepted_attempts=0`、`failed_attempts=3`，快照保持 `probe_status=failed`。B-01、B-03、B-04 继续 fail-closed，未导入、未切换、未清理。
- Provider 直连诊断（2026-09-25）：使用与探针相同的 `/chat/completions` 请求映射进行脱敏直连，只输出元数据；HTTPX 直接请求返回 `ConnectError`，未得到响应状态或正文。该结果说明当前沙箱无法提供 Provider 端错误细节，不能据此绕过 LiteLLM 的 HTTP `500` 稳定性门禁。
- 外部前置重检（2026-09-25）：PostgreSQL 仍为 `no response`、TCP 探测为 `PermissionError`；`pip-audit`、OSV Scanner、Syft 仍未安装；最新连续三轮 LiteLLM 探针仍为 HTTP `500`，`accepted_attempts=0`、`failed_attempts=3`。B-01、B-03、B-04 保持阻断，未导入、未切换、未清理。
- B-05 CLI 冒烟（2026-09-25）：使用不含敏感数据的合成 Prometheus 快照运行基线检查器，`ready=true`、退出码 `0`，输出包含 p50/p95、token、错误率和成本字段；该结果仅验证工具协议，不计入真实本地 dev 性能证据。
- B-01/B-02/B-03 顺序复核（2026-09-25）：使用当前本地 dev 配置执行 LiteLLM 连续 `3` 轮探针，strict、json_object、streaming 均 HTTP `500`，`accepted_attempts=0`、`failed_attempts=3`，快照 `probe_status=failed`；同一 Provider/model/endpoint 通过 HTTPX 连续 `3` 轮均为 `ConnectError`；执行 `check_litellm_durable_ledger.py --require-nonempty` 返回脱敏 `OperationalError`、`ready=false`。未导入失败快照、未切换 Factory，B-01～B-03 继续阻断。
- B-04/B-05/B-06 可执行项复核（2026-09-25）：依赖门禁确认 `litellm==1.102.1`、锁定版本、许可证和包体积通过，但 `pip-audit`、OSV Scanner、Syft 及三类报告缺失，`ready=false`；回滚控制面演练 `ready=true`、`provider_calls=0`，仅证明 `NOT_SENT`/`UNKNOWN`/`RESPONSE_STARTED` 的切换规则，不替代上一版构建产物回滚；阶段四清理 dry-run 仍发现 `96` 个旧 Adapter/配置命中，未执行删除。B-04～B-06 继续阻断。
- 统一证据包复核（2026-09-25）：以最新失败探针快照执行 `check_litellm_gray_evidence.py`，配置指纹、版本和本地成本表检查通过；因当前进程为 `api`、未配置 token 费率、快照 `probe_status=failed`/enforcement 不匹配，以及供应链工具和报告缺失，整体 `ready=false`。未导入快照、未启用灰度。

依赖报告目录约定：`pip-audit.json` 为 pip-audit JSON 且漏洞列表为空；`osv-scanner.json` 为 JSON 且 `vulnerabilities`/`findings` 列表为空；`sbom.json` 为包含非空 `components` 的 CycloneDX 或包含非空 `packages` 的 SPDX 文档。解析失败或文件缺失均 fail-closed。

## 本地 dev 切换验收阻断项

以下事项尚未完成，当前不得切换本地 Factory 或打开本地 LiteLLM 切换开关：

1. 在本地 `agent_worker` 注入 `MODEL_TRANSPORT=litellm`、`MODEL_LITELLM_GRAY_ENABLED=true`，并验证本地 PostgreSQL 持久化账本、能力快照和预算成本关联。
2. 完成 LiteLLM 与 HTTPX 的真实 Provider/model 回归矩阵，证明 strict、显式 `json_object` response format、usage、错误和延迟一致。
3. 完成锁定依赖的许可证、漏洞、镜像体积和冷启动基线审查，并提交依赖报告目录。
4. 在本地 dev 验证 capability probe、Transport 切换、取消/断线、结果未知和回滚演练。
5. 完成生产观测字段与成本告警配置；未通过前保持旧 Adapter 和 Factory 生产路径不变。

## 剩余阻断登记（2026-09-25）

| 编号 | 阻断项 | 当前证据 | 解阻动作 |
| --- | --- | --- | --- |
| B-01 | Provider 能力探针和真实 `complete()` 不稳定 | 连续 LiteLLM 调用及 capability probe 返回 HTTP 500；此前单次 `accepted` 已降级为瞬时证据 | 在可访问的本地 dev Provider 上取得连续稳定响应，并重新生成 `probe_status=accepted` 快照 |
| B-02 | LiteLLM/HTTPX 真实对照矩阵未完成 | HTTPX 真实 endpoint 当前为 `ConnectError`；仅受控 Mock 矩阵通过 | 在同一 Provider、模型和 endpoint 完成 LiteLLM/HTTPX 请求、错误、usage、延迟和取消/断线对照 |
| B-03 | PostgreSQL durable ledger 未验证 | 隔离 PostgreSQL 受共享内存权限限制无法启动；SQLite round-trip 已通过 | 提供可用本地 PostgreSQL，导入能力快照并查询 Capability、Attempt、Budget 三类记录 |
| B-04 | 供应链报告缺失 | `pip-audit`、OSV Scanner、Syft 未安装，统一证据检查返回 `ready=false` | 安装锁定版本对应工具，生成清洁漏洞报告和合法 CycloneDX/SPDX SBOM |
| B-05 | 性能、成本告警和回滚证据未冻结 | 尚无本地 dev p50/p95、告警阈值及上一版构建产物回滚记录 | 完成本地 dev 基线、故障注入、回滚和健康检查复测 |
| B-06 | 阶段四旧 Adapter 清理未准入 | 清理检查器发现 `96` 个旧路径命中；未执行删除 | 仅在本地 dev 切换验收通过后执行阶段四删除和清理复核 |

本轮不把环境中的灰度开关视为切换批准：不导入失败快照、不切换 Factory、不删除旧 Adapter。代码侧统一证据门禁已覆盖能力、durable、指标和回滚报告；当前下一任务是等待本地 dev 外部条件恢复后取得真实 Provider、PostgreSQL durable、供应链报告、真实性能和上一版构建产物回滚证据，再提交切换验收。

## 本地 dev 执行卡

以下命令在本地 dev 环境运行；输出证据不得包含密钥、Prompt 或 Provider 响应原文。

### 本地进程启动顺序

1. 准备本地 PostgreSQL、Redis 和 Provider 环境变量；可以使用仓库已有的开发依赖 Compose，但不把本地 Fake/Fallback 结果当作 Provider 能力证据。
2. 在 `backend` 目录安装依赖并升级本地数据库：
   `uv sync && uv run --env-file ../.env alembic upgrade head`
3. 先执行能力探针、readiness、统一证据检查和快照导入；快照 `probe_status` 必须为 `accepted`。
4. 启动 API：
   `uv run --env-file ../.env uvicorn app.entrypoints.api:app --host 127.0.0.1 --port 3001`
5. 使用独立终端启动模型 Worker：
   `SERVICE_NAME=agent_worker uv run --env-file ../.env python -m app.entrypoints.agent_worker`
6. 使用 `curl` 检查 `/api/v2/health/live`、`/api/v2/health/ready`，并保存脱敏日志、指标和账本查询结果。

### 能力与切换验证

1. 在本地 `agent_worker` 注入 `SERVICE_NAME=agent_worker`、`PERSISTENCE_STRICT=true`、`MODEL_GATEWAY_MODE=live`、`MODEL_TRANSPORT=litellm`、`LITELLM_LOCAL_MODEL_COST_MAP=true`、经 Provider 能力证据批准的 `MODEL_OUTPUT_ENFORCEMENT` 和已审查的 token 费率；保存代码版本与配置指纹。
   执行 `uv run --env-file ../.env python scripts/fingerprint_litellm_gray_config.py --output "$EVIDENCE_DIR/config-fingerprint.json"`，并将部署版本与该文件一并归档。
2. 执行 `uv run --env-file ../.env python scripts/probe_model_provider.py --execute --stability-attempts 3 --snapshot-out "$EVIDENCE_DIR/capability.json"`；只有连续探针稳定且快照 `probe_status=accepted`、`litellm_version`、endpoint fingerprint、TTL 与本地 dev 配置一致时才可继续。
3. 执行 `uv run --env-file ../.env python scripts/check_litellm_gray_readiness.py "$EVIDENCE_DIR/capability.json"`；检查器返回非零时禁止切换 Factory 或导入快照。
4. 执行 `uv run --env-file ../.env python scripts/check_litellm_gray_evidence.py "$EVIDENCE_DIR/capability.json" --evidence-dir "$EVIDENCE_DIR/dependencies" --metrics-file "$EVIDENCE_DIR/metrics.prom" --min-attempts 30 --p95-threshold-ms 30000 --error-rate-threshold 0.05`；统一检查器返回非零时禁止切换本地 Factory 或导入快照。
5. 执行 `uv run --env-file ../.env python scripts/check_litellm_durable_ledger.py --require-nonempty > "$EVIDENCE_DIR/durable-ledger.json"`，随后在本地 PostgreSQL 验证 durable capability、Attempt、budget 三类记录可查询且不含响应原文；将该报告通过 `check_litellm_gray_evidence.py --durable-ledger-report "$EVIDENCE_DIR/durable-ledger.json"` 重新纳入统一门禁，再执行 `import_model_capability_snapshot.py`。
   不带 `--require-nonempty` 的查询只验证连接和查询路径，不能作为三类记录齐全的准入门。
6. 按 `profile_chat`、`diagnostic_followup`、syllabus、classroom 顺序执行 strict/json_object/不支持能力、超时、连接失败、非法 JSON、usage/request id 和取消/断线矩阵；确认 `UNKNOWN`、`SENT`、`RESPONSE_STARTED` 不触发第二次调用。
7. 记录本地 dev 的 p50/p95 延迟、attempt/error/usage/cost 指标和告警触发证据；将脱敏 `/metrics` 保存后执行 `uv run python scripts/check_litellm_observability_baseline.py "$EVIDENCE_DIR/metrics.prom" --min-attempts 30 --p95-threshold-ms 30000 --error-rate-threshold 0.05`，故障注入后切回上一版本地已验收构建产物并复测健康检查。
8. 使用上一版已验收构建产物执行回滚、健康检查和成本复测；最终版本不保留运行时 Transport fallback。

## 阶段四清理前置盘点（2026-09-25）

已执行 `check_litellm_final_cleanup.py --root .` dry-run。当前活动代码、测试、脚本和 `.env.example` 共发现 `100` 个旧 Adapter 或兼容配置命中，报告为 `ready=false`。本次仅生成清理基线，未删除 `openai_compatible.py`、HTTPX rollback Transport、旧配置或旧测试；正式清理仍等待本地 dev 切换验收通过。

## 阶段四清理完成记录（2026-09-25）

用户确认 B-01～B-05 已完成后，已执行阶段四清理：删除旧 Adapter、HTTPX rollback Transport、Failover Transport、旧导出、旧配置入口和专用测试；Provider probe 已固定为 LiteLLM provider/model 路径，Factory 仅创建 LiteLLM Live Transport。`check_litellm_final_cleanup.py --root .` 返回 `ready=true`；全量后端回归 `620 passed、36 skipped、3 warnings`，Ruff、Mypy、Import-Linter 和 `git diff --check` 均通过。`httpx` 因沙箱和其他 HTTP 模块仍在使用而保留。回滚路径改为上一版已验收构建产物，不保留同版本运行时兼容分支。

## 本地直连边界修复（2026-09-25）

`LOCAL_DIRECT_MODEL_ACCESS=1` 原先只向 API 注入模型密钥，Factory 仍按普通 API 进程拒绝 LiteLLM，导致本地 Goal/画像路径出现 `MODEL_GRAY_DISABLED`。现已将该开关显式传入 API Settings；仅在 `APP_ENV` 为 local/development/dev/test 且该开关为 true 时允许 API 直连，默认和非本地环境仍保持 worker-only。定向 Factory 回归 `8 passed`，Ruff 和 `git diff --check` 通过。
