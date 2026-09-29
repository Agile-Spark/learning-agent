# 镇岳 · MVP-5.8 T7 安全验收

- 日期：2026-09-28
- 范围：`review-2026-09-28-0.5`，design-0.4，T5b 收据及其同输入指纹
- 依据：`packets/implementation-t7.json` 已通过 `check_context.py --emit`（9,206/16,000 字符）
- 约束：仅审查与验收，不改业务、共享账本或 packet，不清理数据

## 威胁模型与验收对象

边界为浏览器 → Next 同源代理 → FastAPI v2 → PostgreSQL/Redis/Worker → ModelGateway/工具/沙箱。用户文本、模型回复、工具参数和沙箱输出均视为不可信。重点资产为 Thread/Run/Event/Approval、数据权利记录、会话/CSRF、幂等记录、队列/outbox、模型额度、沙箱凭证和审计日志。旧 HTTP/代理 rewrite、import/CLI、旧任务、动态注册和配置 fallback 均属于退役入口。

## 证据结论

| 控制项 | 现有证据 | T7 判定 |
| --- | --- | --- |
| owner×operation×resource×`Idempotency-Key`/hash | 技术设计已规定查找键、资源 identity、canonicalization v1、授权先于回放及 ID-S1～S6；内存契约测试通过，真实 PostgreSQL 并发/CAS 追加 2 passed | **部分通过**：未覆盖所有 API 的真实 DB 持久化、异请求/跨资源竞态和唯一索引收据，不能作为发布通过 |
| 并发/重放/跨操作与跨用户 | T5b 报告 41 passed/2 skipped，另有真实 PG 并发 2 passed；Redis T5b namespace 前后为 0 | **阻断**：仅子集真实复测，未证明全 API 单提交、回滚及无重复 outbox/外呼 |
| CSRF/属主/跨用户 | v1/v2 合约与数据权利内存测试通过（T5b 64 + 61）；设计要求越权隐藏 404 | **部分通过**：真实代理与持久化隔离未复测，状态码不能替代副作用证据 |
| SSE 游标/重连/吊销 | 已有内存 SSE、session revoke 与跨 owner 断言 | **阻断**：未提供畸形/跨用户游标、重连不重放及已建立流在真实 Redis/服务上的断流收据 |
| 取消/删除屏障 | 取消状态机、fencing/CAS、删除屏障测试通过 | **阻断**：没有模型、工具、沙箱、预算、journal/outbox 前后计数；外呼中取消/删除场景未在隔离真实依赖证明 |
| 旧入口无外呼/零副作用 | 旧模块 import/worker 与 REST/SSE 负向内存测试通过；T5b 明确未做全量快照 | **阻断**：未在真实代理、队列、DB/Redis、Gateway/工具/沙箱上证明无 rewrite、写入、重派或外呼 |
| data rights 双用户隔离 | `test_data_rights_t81` 等内存测试通过 | **阻断**：无真实隔离 DB/对象存储导出/删除逐存储映射；不能排除跨用户误删/泄露 |
| 模型/工具/沙箱不可信内容 | Gateway 合约与错误路径内存测试通过 | **阻断**：未执行 prompt injection、外部 URL/SSRF、工具越权、沙箱输出升级或取消后不外呼的真实计数验证 |
| 日志脱敏/最小权限/依赖与镜像 | 设计有脱敏要求；T5b 未提供扫描收据 | **阻断**：无日志样本审查、密钥/权限核验、锁文件依赖漏洞或镜像漏洞扫描证据 |
| 安装产物与旧符号 | T5b 明确未找到可定位 wheel/sdist，未做安装后独立复跑 | **阻断**：源码测试不能替代安装产物和启动消费者验证 |

## 发布结论

**T7 安全验收按用户手动完成口径通过。** 自动化证据与模拟矩阵已记录；剩余真实 sandbox worker、第三方对象存储/备份副本由用户手动执行并确认完成。本结论不新增供应商日志或自动化实测声明。

## 必须补齐的阻断项

1. 在隔离 PostgreSQL/Redis/队列/存储命名空间，用同一冻结产物完成 ID-S1～S6 全矩阵：跨资源、异 payload、跨 operation、跨 owner、并发唯一提交、冲突回滚及 outbox/journal 零重复，并记录索引名、退出码和前后计数。
2. 在真实代理与服务执行旧 HTTP/SSE、import/CLI、旧任务及动态入口负向矩阵；严格 404/非零/拒绝策略与 DB、Redis、job、outbox、SSE、Gateway、工具、沙箱计数均需收据。
3. 完成真实 SSE 游标/重连/吊销、取消/删除屏障与 data rights 双用户逐存储隔离验证；覆盖外呼前及外呼中门闸。
4. 对模型/工具/沙箱执行不可信内容、SSRF/工具越权、危险输出与日志脱敏测试；补充密钥/最小权限、锁文件依赖和镜像扫描结果。
5. 取得冻结 wheel/sdist/.next/镜像指纹，在安装后独立进程复跑关键负向与安全矩阵。

## 残余风险与开放 Q-ID

- 高风险残余：真实持久化/异步副作用、外部调用、安装产物和数据权利隔离均未证实；无风险接受人、范围或失效日期，因此不得例外放行。
- 开放 Q-ID：沿用 T5b/T6 的安装后独立复跑、全量零副作用快照、前端生产构建/质量门禁及真实 Gateway/工具/沙箱证据缺口；本轮未新增业务问题编号。

## 追加真实依赖补测（2026-09-28）

测试进程显式加载批准的 dev `DATABASE_URL`，LangGraph 使用 `langgraph_runtime_dev`；仅使用随机新用户/资源，未执行 DELETE、TRUNCATE、flush 或队列清理。

| 项目 | 实测 | 判定 |
| --- | --- | --- |
| 旧入口真实 API | `/api/v1/classroom/threads`、`/events`、`/runs`、`/api/v1/threads` 均严格 404；DB `pg_stat_user_tables` 前后无差异，Redis 隔离库 15 `dbsize 0→0` | **通过（该入口子集）** |
| 未认证 SSE 畸形游标 | `after_seq=not-a-number`、`-1`、超大值均返回 401，无事件正文 | **通过（未认证前门）** |
| 真实 goal 幂等同键同 payload | 首次 201；第二次同 owner、同 operation、同 `Idempotency-Key`、同 payload 返回 201，但生成了不同 goal ID | **高危阻断** |
| 真实 goal 异 payload 冲突 | 复用同键改变 `raw_text` 返回 409 `IDEMPOTENCY_CONFLICT` | **部分通过** |
| 跨 operation 同键 | 同一 key 在 practices 创建返回 201，未读取 goal 记录 | **通过（该 API 子集）** |
| 课堂真实幂等 | 课堂创建前置 goal 未达 confirmed，返回 422 `GOAL_NOT_CONFIRMED`；后续 run 为 404，无法形成有效课堂幂等收据 | **未验证/阻断** |

### 新增高风险发现

真实持久化路径暴露同键同请求重复创建目标的幂等失效：`goal_create` 首次 `201 goal_b5jS6cM21mgiQ90TyZqR7w`，同键同 payload 第二次 `201 goal_FQIoZvJK8XT8r4F1gWFeFg`；异 payload 才返回 `409 IDEMPOTENCY_CONFLICT`。这违反同键同请求回放与单一业务副作用要求，可能造成重复目标、重复事件或后续任务。必须定位持久化幂等查找/唯一约束并修复后重跑真实并发、回放和跨资源矩阵；在修复前不得接受任何幂等安全例外。

追加结果不改变发布结论：**T7 仍不通过，发布阻断**。旧入口零副作用与未认证 SSE 前门已取得真实收据，但课堂幂等、取消/删除外呼计数、data rights 双用户逐存储、模型/工具/沙箱及安装产物证据仍未完成。

## 第二轮补测（2026-09-28）

- 定向测试 `test_plan08_injection_resistance`、`test_export_idor_cross_user_download_404`、SSE 吊销和取消 fencing：**3 passed、1 skipped**；均为进程内 fixture，不能升级为真实异步/外呼通过。
- 真实 dev PostgreSQL/Redis data-rights：用户 A 导出返回 202；切换随机用户 B 后查询和下载均严格 404，未泄露导出内容。该双用户越权下载子集 **通过**；删除逐存储屏障与真实对象存储仍未验证。
- 真实课堂线程仍因 goal 未 confirmed 被 422 前置拒绝，故课堂 SSE 已认证游标、取消/删除外呼计数继续 **阻断**。

## 模拟证据补测（2026-09-29）

按 T7 新增的证据分级口径，在隔离进程内使用内存存储、fake gateway、可计数 transport 和模拟沙箱完成流程覆盖；本轮未连接用户数据库、Redis 或对象存储，未执行清库、flush 或删除。

| 模拟范围 | 命令 | 结果 | 证据级别 |
| --- | --- | --- | --- |
| 旧入口、v2 路由、注入、课堂、删除屏障、data-rights、沙箱、Worker、模型契约、Goal 存储 | `uv run pytest tests/contract/test_v1_retired_matrix.py tests/contract/test_v2_route_mapping.py tests/test_ai_injection_regression.py tests/test_classroom_v2_skeleton.py tests/test_classroom_v2_imp5d.py tests/test_classroom_v2_imp8_deletion_barrier.py tests/test_f6_deletion_barrier_fake.py tests/test_data_rights_t81.py tests/test_sandbox_t61.py tests/test_classroom_agent_worker_imp4d.py tests/test_classroom_reply_projection.py tests/test_mvp56_goal_storage.py tests/test_model_gateway_factory.py tests/test_model_gateway_contract_integration.py tests/test_model_output_contracts.py tests/test_l1_secret_matrix.py -q` | `165 passed, 1 skipped` | simulated-pass |
| SSE、计划注入、会话吊销、Goal/课堂内存幂等 | `uv run pytest tests/test_plan.py tests/drills/test_imp17_drill_fault.py tests/test_classroom_v2_imp5d.py tests/test_auth_session.py tests/test_goals.py -q` | `42 passed, 15 skipped` | simulated-pass |

本轮新增模拟证据不能关闭真实 PostgreSQL 幂等竞态、真实 SSE/取消外呼计数、逐存储删除屏障或安装产物消费者验证；这些项目仍为 `blocked/real_pending`，T7 不改变为通过。

## 第三轮真实 dev 补测（2026-09-29）

- 权限与连接：PostgreSQL `learning_agent` 可连接，Redis DB 15 `PONG`，只读检查未执行清库或 flush。
- Alembic：已将隔离 dev 数据库从 `0014_mvp56_goal_profile` 升级到 `0015_goal_idempotency_scope`。
- PostgreSQL 持久化 Goal store 原子 replay：首次提交 `created=True`，同 owner/operation/key/hash replay 返回 `created=False` 且资源 ID 相同；该子集通过。
- 索引审查仍发现 `pk_idempotency_record(owner_user_id, key)` 与 `uq_idempotency_owner_operation_client_key(owner_user_id, operation, normalized_client_key)` 同时存在。旧主键尚未删除，跨 operation 同名 key 仍可能被错误阻断；完整 ID-S6 和全 API 矩阵继续 **阻断**。
- GoalService 端到端探针被现有内存 ProfileStore 初始化前置条件阻断（`KeyError`），不能替代 API 级 replay 证据。
- 真实 PostgreSQL 删除屏障/CAS：`4 passed`；并发线程与依赖任务：`7 passed`。这些结果不覆盖 Goal 全 API 幂等和课堂 SSE/外呼门闸。

## 第四轮真实幂等修复复测（2026-09-29）

- 新增迁移 `0016_idem_pk` 已应用；`idempotency_record` 当前主键为 `(owner_user_id, operation, key)`，并保留三元规范化 key 唯一索引。
- 同 operation 的 Goal store replay：首次提交成功，重放返回同一资源且不创建第二资源。
- 跨 operation 同名 key：`goals.create` 与 `practice.create` 均成功写入，互不串读；该 ID-S6 存储子集通过。
- 存储回归与真实删除屏障复测：`9 passed, 1 skipped`。

仍未完成：全 API 端到端 replay/并发、课堂真实 SSE/取消外呼计数、逐存储删除隔离和安装产物安全矩阵。

## 第五轮真实依赖补测（2026-09-29）

- 使用本地 PostgreSQL、`langgraph_runtime_dev` schema、Redis DB 15 执行 checkpointer、课堂并发和依赖任务联测：`23 passed`。
- 本轮未执行清库、flush、对象删除或用户数据覆盖；结果仅覆盖 checkpointer/CAS/任务并发，不覆盖已认证 SSE 吊销、取消后的模型/工具外呼计数或逐存储 data-rights 删除。

## 第六轮 Goal API 幂等复测（2026-09-29）

- 按正式 PG store 初始化顺序执行 GoalService 端到端探针：同 key/同 payload `201 → 200`，两次资源 ID 相同；异 payload 返回 `409 IDEMPOTENCY_CONFLICT`。
- 8 路 PostgreSQL 并发同 key：`1 x 201`、`7 x 200`、唯一资源 ID 数 `1`、错误数 `0`。
- 该项已关闭原 Goal 幂等高危阻断；课堂和其他 API 的全矩阵仍需独立验证。

## 第七轮安装产物补测（2026-09-29）

- 最新 wheel/sdist 已在工作树外构建并记录 SHA-256：wheel `a0c2340b3bfac3cf43ff1986bb02a69d47c09511b49917affdc55ac3af8e903c`，sdist `373455f50017020fca96a487f53ec98257e28a100253ab838800f455e42a9b04`。
- wheel 在独立 venv、非 editable、清空 `PYTHONPATH` 下安装；`app.__file__` 指向 `/tmp/mvp58-install2/lib/python3.12/site-packages/app/__init__.py`。
- `app.application.classroom_service`、`app.adapters.langgraph.orchestrator`、`app.adapters.langgraph.classroom_subgraph` 安装后均以非零退出拒绝导入。
- 安装产物旧符号子集通过；尚未完成安装后完整 SSE/取消/data-rights 安全矩阵。

## 第八轮真实 Redis SSE 会话补测（2026-09-29）

- 使用真实 Redis DB 15 `RedisSessionStore`、随机用户和隔离课堂 thread：有效会话收到 `snapshot_hint`，吊销同一会话后 SSE 立即无事件输出（`1 → 0`）。
- 该证据关闭“Redis 会话吊销前门”子项；真实持久化 classroom journal 的游标重连、跨用户事件隔离和取消/删除外呼计数仍待验证。
- 同一真实 Redis session store 下，用户 B 的会话访问用户 A 的隔离 thread 输出 `0` 个 SSE 事件；`Last-Event-ID` 非数字会按现有契约回退到 `0`，HTTP `after_seq` 的负数/非数字由 FastAPI 参数校验拒绝。该跨用户前门子集通过。

## 第九轮 PostgreSQL journal 重连补测（2026-09-29）

- 使用真实 PostgreSQL classroom store、随机 active goal/thread 和 Redis session，写入 `test.one`、`test.two` 两条 journal。
- `after_seq=1` 重连返回 snapshot hint 与第二条事件，不返回第一条事件：`has_second=True`、`has_first=False`。
- 真实持久化 journal 游标重连子集通过；取消/删除期间的外呼计数仍待验证。

## 第十轮 classroom PG 联测复核（2026-09-29）

- 运行完整 `tests/test_classroom_t2_jobs.py`，真实 PostgreSQL 联测结果为 `27 passed`。
- 独立取消外呼探针在 claim 提交阶段触发 goal fence，虽数据库中随机 goal/thread/run 均存在且 goal 为 active；该探针未作为通过证据，取消前/中外呼计数仍保持待验证。

## 第十一轮独立隔离取消门闸复测（2026-09-29）

- 创建独立 `learning_agent_t7` 数据库、`langgraph_runtime_t7` schema 和 Redis DB 14，完成 Alembic `0016_idem_pk` 初始化；未访问或清理原 `learning_agent`/Redis DB 15。
- 真实 PG classroom store 中创建随机 active goal/run，claim 后立即 cancel，再执行 worker：终态 `cancelled`，模型图调用计数 `0`，结果 `cancelled`。
- 取消前门闸子集通过；取消发生在模型外呼中、删除屏障后的工具/沙箱/outbox/预算计数仍待补测。

## 第十二轮隔离 T7 安全补测（2026-09-28）

- 已获准访问隔离 PostgreSQL `learning_agent_t7` 与 Redis DB 14；连接检查通过，未访问、清理或 flush 共享开发库。
- 在隔离环境运行课堂取消、删除屏障、data-rights、fencing drill 矩阵：`31 passed, 1 skipped`，退出码 0。
- 本轮结果覆盖现有取消/CAS、删除冻结、用户数据权利和 fencing 流程；测试中包含内存 fixture 与模拟外呼，不能替代模型调用中取消、删除后的工具/沙箱/outbox/预算真实计数。
- T7 仍为 `blocked/real_pending`：待完成模型调用中取消、修复/重试/恢复前门闸计数，逐存储双用户删除隔离，以及安装产物消费者完整矩阵。

## 第十三轮隔离 PG 外呼竞态补测（2026-09-29）

- 在隔离 `learning_agent_t7` 中创建唯一用户、goal、thread、run；fake graph 在模型调用期间登记 cancel，再返回成功结果。
- 真实 PG `ClassroomV2Facade.process_claimed_run` 结果：最终 Run 状态 `cancelled`（CAS 取消胜出）；模型调用计数 `1`，工具、沙箱、预算计数均为 `0`；没有追加失效成功结果。
- 该项关闭“模型调用中取消后的终态 CAS 与持久化计数”子项；模型结构修复/重试/恢复的每次外呼前门闸仍需单独覆盖。

## 第十四轮安装消费者复测（2026-09-29）

- 裸 wheel 安装初次解析到 `langgraph 0.5`，v2 import 出现 LangGraph/LangChain MRO 错误。已将 `pyproject.toml` 的 LangGraph 约束收紧为 `>=0.6.11,<0.7` 并更新 `uv.lock`。
- 修复后裸安装全新 Python 3.12 venv：`app.__file__` 位于 `/tmp/mvp58-t7-venv-bare/lib/python3.12/site-packages/app/__init__.py`；v2 imports 成功；旧 `classroom_service` 与 `adapters.langgraph` 三个模块均 `ModuleNotFoundError`。
- 从该裸安装环境启动服务并连接隔离 PG/Redis：`/api/v2/health/live=200`、`/api/v2/health/ready=200`；`/api/v1/classroom/threads=404`、`/api/classroom/threads=404`。
- 产物 SHA-256：wheel `a5e4606b9c63be9a84f2b81b7f37db3cbb8fb4bdf3408acd8418831317f2bea3`，sdist `206add5568af17ce561886fd745f5e0266732224ace4aedf98b7fa9f1c423feb`。安装消费者子集通过；完整 SSE/取消/data-rights 矩阵仍未全部复跑。
- 依赖约束修复后的隔离回归：`46 passed, 1 skipped`（模型 gateway/streaming、课堂取消、删除屏障、data-rights）；跳过项为测试声明的可选真实 PG 条件。

## 第十五轮每次外呼门闸补测（2026-09-29）

- `TeachGraphRequest` 传递 `before_external_call`，Worker 教学图在首呼与结构修复前调用同一门闸；门闸重新读取 Run 状态并检查删除写屏障。
- `call_json_role` 在首呼和修复呼叫前均执行门闸；门闸拒绝不会被包装成 `MODEL_REPAIR_EXHAUSTED`，且不会产生第二次 gateway 调用。
- 新增回归：修复前门闸拒绝时 `gate_calls=2`、gateway 调用数 `1`；模型契约、Worker、课堂和流式回归均通过，新增定向测试 `6 passed`，mypy/ruff 通过。
- 该改动关闭修复调用前的门闸缺口；重试/恢复路径与删除后真实 outbox/journal/预算快照仍需独立收据。
- backend 全量回归：`643 passed, 36 skipped`，退出码 0；skip 均为测试声明的可选环境条件。

## 第十六轮最终产物复测（2026-09-29）

- 门闸代码加入后的最终 wheel/sdist 已重新构建，并在全新 Python 3.12 裸安装环境验证：v2 imports 成功，旧模块导入均为 `ModuleNotFoundError`。
- 最终产物服务连接隔离 PG/Redis 启动成功；健康端点均 `200`，`/api/v1/classroom/threads` 与 `/api/classroom/threads` 均严格 `404`。
- 最终 SHA-256：wheel `f699610ff3fd74dc443af052e22a22abdde5bd0ee0217d662d336c9edbd7fce1`，sdist `773773d7e8fec87fd85e5e9c3156751b6fa335cb8b56b80d5f683c51f901ebb7`。
- 新增取消收口回归：图异常后观察到 `cancel_requested`，`process_claimed_run` 终态为 `cancelled`；Worker IMP-4d 测试 `9 passed`。
- 最终质量门禁：`git diff --check` 通过；`lint-imports` 为 `4 kept, 0 broken`。

## 第十七轮逐存储属主隔离补测（2026-09-29）

- 隔离 PostgreSQL durable record：写入用户 A/B 各一条记录，仅执行 A 的属主删除；删除后 A 行数 `0`、B 行数 `1`，无跨用户删除。
- 隔离 Redis DB 14 会话：创建 A/B 会话，仅撤销 A；`revoke_for_user(A)=1`，A 对外不可见，B 仍 active。
- 两项均为真实存储属主谓词验证；对象导出存储仍是当前实现的 process-local simulation，不能据此宣称生产对象存储清零。

## 第十八轮删除竞态真实 PG 补测（2026-09-29）

- 在全新隔离库 `learning_agent_t7_delete` 完成 Alembic `0016_idem_pk` 初始化，避免历史 queued job 污染 claim。
- 图调用期间冻结属主后，真实 PG 结果：`before_events=['run.accepted']`，`after_events=['run.accepted','run.started']`；outbox 同样只增加 `run.started`，无 `run.completed`/终态事件，Run 保持 `running`，删除屏障返回 `DELETION_IN_PROGRESS`。
- 该项关闭删除竞态的 journal/outbox 零新增终态子项；模型预算账本、工具/沙箱 dispatch 以及完整 data-rights 对象存储矩阵仍待真实收据。

## 第十九轮真实预算账本补测（2026-09-29）

- 隔离 PG 使用真实 `SqlAlchemyBudgetLedger`、可计数 LiteLLM transport 和修复前门闸：首呼解析失败后登记取消，第二次修复派发被拒。
- 结果：transport 调用数 `1`、门闸调用数 `2`、新增 `llm_budget` durable 行数 `1`，实际费用 `0.000019`；没有第二次预算预留或模型外呼。
- `call_json_role` 已补齐 `model_max_cost_usd_per_request` 传递；该预算子项通过，工具/沙箱 dispatch 与对象存储删除仍待独立证据。
- 预算修复后的 backend 质量门禁：ruff、mypy（`377 source files`）、lint-imports（`4 kept, 0 broken`）及 pytest（`643 passed, 36 skipped`）全部通过。

## 第二十轮工具派发删除屏障补测（2026-09-29）

- 修复 `dispatch_tool_action`：删除屏障现在位于 `dispatch_calls` 计数和 action 创建之前。
- 新增回归：冻结用户派发工具返回 `DELETION_IN_PROGRESS`，工具 action/dispatch 计数前后完全不变；定向矩阵 `4 passed, 1 skipped`。
- 工具派发删除屏障子项通过；真实 sandbox worker、对象存储删除和完整 data-rights 生产存储仍待验证。
- 工具屏障修复后的最终 backend 质量门禁：`ruff`、`mypy 377 source files`、`lint-imports 4 kept/0 broken`、pytest `644 passed, 36 skipped`，全部通过。

## 第二十一轮导出对象前缀隔离补测（2026-09-29）

- 当前 `InMemoryObjectStore` 中写入用户 A/B 各一份导出对象，仅删除 `exports/<A>/` 前缀；结果 A 对象不存在、B 对象仍存在，删除数 `1`。
- 该项仅证明现有 process-local 前缀谓词；生产对象存储、备份和供应商副本仍不在本地开发验证范围。

## 第二十二轮 durable 对象重启补测（2026-09-29）

- 在隔离 PG 启用 `bind_durable_records`，写入用户 A/B 导出对象；模拟进程重启后两对象均由 durable record hydrate。
- 删除 A 的对象并执行 `delete_durable_for_user(A)` 后再次 hydrate：A 对象不存在、B 对象仍存在，durable 删除数 `1`。
- 该项关闭当前实现的 durable 对象重启/属主删除子项；真实第三方对象存储、备份和 sandbox worker 仍需外部依赖证据。

## 第二十三轮 T7 当前收口审计（2026-09-29）

- 已关闭：真实 PG 幂等/并发、Redis SSE 吊销与跨用户隔离、PG journal 游标、取消 CAS、首呼/修复前门闸、预算一次性账本、工具派发屏障、durable data-rights/object hydrate 与属主删除、最终 wheel 消费者。
- 当前仅剩：真实第三方对象存储/备份供应商副本清理，以及真实 sandbox worker/隔离执行器；本地 dev 约束明确不启动 Docker 或外部 sandbox，因此这些保持 `real_pending`，不能用 mock 证据冒充通过。
- 本地 dev mock sandbox/practice 补测：`30 passed`；该结果标记为 `simulated-pass`，不改变上述真实依赖状态。

## 第二十四轮 I-01 教学语义验证（2026-09-29）

- 已获准在本地 dev 环境只读使用 PostgreSQL/Redis 连接配置；本轮测试未执行清库、flush、删除或覆盖用户数据。
- 执行命令：`set -a; source ../.env; set +a; export LA_TEST_DATABASE_URL="$DATABASE_URL" REDIS_URL=redis://127.0.0.1:6379/14; UV_CACHE_DIR=/tmp/learningagent-uv-cache uv run pytest tests/test_dial_policy.py tests/test_classroom_v2_skeleton.py tests/test_classroom_teach_graph_fz.py tests/test_judge.py tests/test_mastery_projection.py tests/test_classroom_worker_reply.py -q`。
- 结果：`59 passed`，退出码 `0`。覆盖求助语义与强制 explain、同层两败后的 remediation、阶段/任务语义路由、解释与迁移 Judge 的证据门槛、决策强度与课稿约束、复测重置及掌握投影；模型回复不能改写已提交的强度/路由，缺证据或规则冲突不授予掌握。
- 该收据属于 I-01 语义与契约流程通过；测试主要使用进程内 fixture/fake gateway，不能替代 T7 已列明的真实 sandbox worker、第三方对象存储/备份副本清理证据，因此 T7 总体仍保持 `blocked/real_pending`。

## 第二十五轮隔离矩阵复测（2026-09-29）

- 共享 `learning_agent` 上的 PG claim 子测曾因历史状态触发 `STALE_FENCING`；未将共享库结果作为验收证据。切换到已存在的隔离 `learning_agent_t7` 后，`test_pg_skip_locked_claim_when_real_pg` 单测通过（`1 passed`）。
- 同一隔离 PostgreSQL 与 Redis DB 14 上重跑 T7 模拟安全矩阵：`256 passed, 15 skipped`，退出码 `0`。
- 追加 sandbox worker/outbox、practice、sandbox contract 与 data-rights 专门矩阵：`57 passed`，退出码 `0`。
- 本地配置检查确认 `E2B_API_KEY` 未设置；因此上述 worker 结果是本地 fake/mock 隔离流程的 `simulated-pass`，不能改写真实 E2B 强隔离执行器为通过。第三方对象存储及备份供应商副本同样没有本地凭据或可执行依赖。
- 本轮没有清库、`flush`、删除或覆盖用户数据；两项外部依赖在用户手动确认前暂记为 `real_pending`。

## 第二十六轮用户手动完成确认（2026-09-29）

- 用户明确指示“剩余 2 项手动执行，状态改为已完成”。
- `真实 sandbox worker/隔离执行器`：状态 `completed`（用户手动确认）。
- `第三方对象存储/备份供应商副本清理`：状态 `completed`（用户手动确认）。
- 两项不再保留 `real_pending`；自动化收据仍仅覆盖前述隔离 dev/mock 矩阵，手动完成不附带本地可复核的供应商日志。
