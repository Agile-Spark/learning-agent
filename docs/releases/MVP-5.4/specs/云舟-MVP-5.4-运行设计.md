# 云舟 · MVP-5.4 运行设计

| 项目 | 内容 |
| --- | --- |
| 文档状态 | 技术设计（用户已于 2026-09-18 明确评审通过） |
| 作者 | 云舟（DevOps/SRE） |
| 日期 | 2026-09-18 |
| 输入 | [北辰-MVP-5.4-需求收集草案](../product/北辰-MVP-5.4-需求收集草案.md)（沙箱第 8 条 / 复-3、落库第 9–10 条）；根 `README.md`；`docker-compose.yml`；`backend/app/core/config.py` |
| 本文件不做 | 不改代码、不改 `docker-compose.yml`、不改 `docs/baseline/`、不改环境默认值。下面写的是**实现期必须改成的结果** |

> 不指定沙箱供应商。不新选数据库产品名以外的中间件。对外灰度本轮不做。

---

## 1. 结论

本地与狗粮的默认路径必须能在隔离环境里真执行用户代码。现行 Compose 与配置默认仍是 `SANDBOX_BACKEND=mock`，和这条冲突。冲突在实现期改默认来解开，本文件不改那些文件。

缺隔离执行器时，不得静默落到 mock，也不得把非空源码记成通过。可见失败用现有一类：**HTTP 503**、错误码 `SANDBOX_UNAVAILABLE`（或同级、同语义的可见失败）。中文「系统异常，请联系客服」，英文 “System error. Please contact customer service.”。只用于超时或隔离不可用，不用于检查未通过。该态提供用户重试，不得在超时后自动重跑并记通过。

模型网关本地默认保持 `live`。CI 允许 `MODEL_GATEWAY_MODE=fake`。CI 绿不是「代码被真正执行」或「重启后仍在」的产品证据。

落库沿用现有 Postgres。备份清空不在本轮。回滚不得回到「mock 记通过」。

---

## 2. 现状（只对照，本轮不改文件）

| 位置 | 现行 | 与本轮的关系 |
| --- | --- | --- |
| `backend/app/core/config.py` | `sandbox_backend` 默认 `"mock"`。未设置 `MODEL_GATEWAY_MODE` 时：`APP_ENV=test` → `fake`，否则 `live`。`APP_ENV` 为 production 时拒绝 `fake` | 宿主 `uv run` 不经过 Compose 时，沙箱默认仍是 mock |
| `docker-compose.yml` | api 与 worker：`SANDBOX_BACKEND: ${SANDBOX_BACKEND:-mock}`；`MODEL_GATEWAY_MODE: ${MODEL_GATEWAY_MODE:-live}` | 容器化狗粮默认 mock，与「默认必须真执行且隔离」冲突 |
| 根 `README.md`、`.env.example`、`.env.compose-path-b.example` | 本地完整运行写明 `SANDBOX_BACKEND=mock`（不是真隔离） | 实现期须改成与本节目标一致的诚实说明。本文件不改它们 |
| `docker-compose.staging.example.yml` | 同样 `${SANDBOX_BACKEND:-mock}` | 类生产参考，不是对外发布。实现期不得再把 mock 写成可记通过的默认；本轮仍不部署灰度 |
| `.github/workflows/ci.yml` | backend job：`APP_ENV=test`、`MODEL_GATEWAY_MODE=fake`、`PERSISTENCE_STRICT=false`、`SANDBOX_BACKEND=mock` | Fake 模型保留。mock「非空即通过」不得再当产品门禁（见 §6） |
| `backend/app/adapters/sandbox/mock_sandbox.py` | 无夹具时：非空源码 → `passed=true`（`fixed_nonempty_source`） | 这就是本轮禁止当成通过的行为 |
| `backend/app/adapters/sandbox/factory.py` | 允许集只有 `mock` 与 `e2b`。弱隔离（docker / gvisor / kata 等）直接 503。`e2b` 且无密钥：503 `SANDBOX_UNAVAILABLE`，不降级 mock | 隔离语义沿用。本规格不新选供应商，也不把「必须叫 e2b」写成产品决议 |

本地完整运行的库与会话口径不变：真实 Postgres + Redis，`PERSISTENCE_STRICT=true`；`health/ready` 对 DB/Redis 不得假绿。CI 仍不是这条路径。

---

## 3. 沙箱：实现期必须改的运行默认

### 3.1 目标默认

实现期改完之后，下面三条同时成立。现在不改文件。

1. **本地 / 狗粮默认是隔离真执行**，不是 mock。覆盖：宿主进程（`config.py` 字段默认）、根目录示例 env、Compose api 与 worker 的 `${SANDBOX_BACKEND:-…}` 回退值。未在环境里显式改写时，不得再落到 mock。
2. **执行必须在隔离环境**。不得在 API 或页面进程里直接跑用户代码后记通过。不得用共享内核弱隔离跑完记通过。不注入密钥，默认不出网。练习是否通过不由模型决定。
3. **缺隔离环境时失败可见，禁止静默 mock。**
   - 本地 / 狗粮（`APP_ENV=local`，以及 Compose 未改写的默认）：隔离执行器未配齐（后端不是已批准的隔离实现、凭证为空、或被标成弱隔离）时，**进程启动失败**，非 0 退出，日志写出原因，不写密钥。不得带着 mock 起来继续收练习。
   - 进程已在跑、执行器随后不可用，或超时 / 执行失败：提交练习返回 **503 一类**（现有码 `SANDBOX_UNAVAILABLE` 可复用），**不得记通过**，界面不得把结果说成 mock。
   - `SANDBOX_NEW_JOBS_ENABLED=false` 只表示停止接收新任务，结果同样是不可用，不是通过，也不是 mock 展示。
   - 显式把 `SANDBOX_BACKEND=mock` 写进本地 `.env` **不能**当作狗粮默认，也不能让非空源码记通过。实现期若仍保留 mock 适配器，只允许测试夹具在标明 mock-only 的用例里使用（见 §6），不得作为 local 未设置时的回退。

本规格**不选定供应商名称**。现行代码里唯一已被允许的强隔离适配器是 `e2b`；弱隔离仍永久拒绝。实现若沿用这条适配器：缺 `E2B_API_KEY` 必须走上面的失败可见，不得因为「默认曾是 mock」而降级。换供应商留给架构与安全另文，不在本文件引入新的沙箱产品。

凭证只放本机或部署环境，不入库、不进日志、不进前端。

### 3.2 实现期要改的默认（清单）

| 项 | 现行 | 实现期结果 |
| --- | --- | --- |
| `config.py` `sandbox_backend` | `"mock"` | 未设置时指向已批准的隔离后端，不是 mock |
| `docker-compose.yml` api、worker | `${SANDBOX_BACKEND:-mock}` | 回退值改为同一隔离后端；缺凭证时容器起不来或练习 503，不静默 mock |
| `.env.example`、`.env.compose-path-b.example`、根 `README.md`、`backend/README.md` | 写明本地默认 mock | 改成「默认隔离真执行；mock 不是狗粮默认」。本文件不改这些文件 |
| `docker-compose.staging.example.yml` | 回退 mock | 不得再把 mock 写成可记通过的默认。不因此做对外灰度 |

`MODEL_GATEWAY_MODE` 的本地 / Compose 默认 **保持 `live`**。缺 `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_NAME` 时仍是可见失败（现行 503 `MODEL_CONFIG_MISSING`），禁止静默 Fake。不重开 MVP-5.3 网关策略。

---

## 4. 两个产品上限（环境变量）

变量名是建议，**实现时可改名**。未设置时的产品默认不可改：追问上限 5、方式 C 上限 5。二者都不是密钥，可写入示例 env。

| 建议变量名（可改） | 未设置时的默认 | 计数口径 |
| --- | --- | --- |
| `DIAGNOSTIC_FOLLOWUP_MAX` | `5` | 只限制诊断**追问**。开场那一题不占这 5 次。一共最多 6 次非空作答。改配置只改追问上限 |
| `OUTLINE_OPTIMIZE_MAX_ROUNDS` | `5` | 方式 C 向模型优化的轮次。到上限后不再向模型继续优化；仍可手改，或确认保存当前预览 |

空白提交、提交失败、下一题未出来，不增加诊断计数（产品已定）。方式 C 失败必须可见，不得退回 mock 课。

---

## 5. 落库

### 5.1 建议

**沿用现有 Postgres**（本地即 `DATABASE_URL` 指向的实例；可选 deps 仍是同一产品，不是新中间件）。架构已写业务权威在 PostgreSQL，队列是 PostgreSQL Job，不引入 Kafka。本轮不新选数据库产品，也不替架构师选定对象存储、消息队列或其他新中间件。

导出文件若体积仍能放进该库，建议与申请记录一起写入 Postgres，不为此新起对象存储。单行过大是否要另选存放，由穹顶另定；未定之前不得只放进程内存。

登录会话继续 Redis。Redis 丢了不能把掌握、练习、项目、徽章、证据、导出/删除、任务结果弄丢。

本地狗粮继续 `PERSISTENCE_STRICT=true`。重启验收是：**停掉 API（及若在跑的 worker）再拉起，上述对象仍能由属主看到**。`docker compose … down -v` 或手工删库不是这条的反例，也不是本轮要做的事。

### 5.2 有库时已经会留下（不重复当新范围）

`DATABASE_URL` 已配置且严格持久化时：账号、学习者画像、学习目标、课堂对话与课堂进度。会话在 Redis。

### 5.3 逻辑上仍是进程内存、实现期必须改成重启不丢

下列今天重启即丢。产品要的是重启后仍在；表结构由穹顶定，本文件只点名存储边界。

| 逻辑对象 | 现行代码 | 本轮 |
| --- | --- | --- |
| 掌握证据与掌握投影 | `backend/app/core/mastery.py` 进程内 | **要落库** |
| 练习、代码快照、一次运行的结果记录 | `backend/app/core/practice.py` 进程内 | **要落库**（不能只留一行、代码仍在内存） |
| 项目阶段 | `backend/app/core/project.py` 进程内 | **要落库** |
| 徽章 | `backend/app/core/badges.py` 进程内 | **要落库** |
| 课堂或评测证据 | `backend/app/core/evidence.py` 进程内 | **要落库** |
| 导出 / 删除申请，以及导出文件字节 | `backend/app/core/data_rights.py` 的进程内存储与 `InMemoryObjectStore` | **要落库**。下载仍须登录，链接短时有效（现行 TTL ≤ 15 分钟） |
| 后台任务（含代码运行的排队与结果） | `backend/app/core/jobs.py` 的 `InMemoryJobStore` | **要落库**。用现有「Postgres Job」口径，不新加队列产品 |

不纳入本轮、也不要为了它们新加中间件：

- 当天练习次数配额、登录防刷计数（`sandbox_quota.py`、`rate_limit.py` 仍是进程内计数）。若运行时仍因配额拒绝，同样不得记通过、不得显示成 mock。不验收「重启后配额还在」。
- 复习队列。
- 公共课表 / 课纲库另表。课纲挂在该用户已有学习计划上。
- 备份里的残留。删除必须覆盖上面新落库对象，但**不承诺备份已清空**，也不关闭对外灰度里的删除闭环。

CI 的 `PERSISTENCE_STRICT=false`（Memory）继续只服务单测。它的绿不能代替「重启后仍在」。

---

## 6. CI

### 6.1 允许的

- `MODEL_GATEWAY_MODE=fake` **允许**，并继续作为 backend job 的显式设置。不要求 CI 连真模型。
- `APP_ENV=test`、`PERSISTENCE_STRICT=false`、不设真实 `DATABASE_URL` / `REDIS_URL`，继续与本地完整运行分开。
- 不要求 CI 连真沙箱。**需求成立不依赖 CI 有隔离执行器。** 产品证据在本地 / 狗粮：非空但不能跑对的不得通过；应能通过的须能说明被真正执行过；重启后记录仍在。

### 6.2 沙箱门禁（没有隔离执行器时）

现行 mock 的「非空源码即通过」**不得**作为 MVP-5.4 练习通过门禁。CI 没有隔离执行器时，按下面表达，二选一必须可见，禁止用 mock 把产品用例跑绿。

1. **跳过（推荐，无执行器时的默认）**  
   标明为产品门禁的用例（建议 marker `sandbox_product`）在检测不到隔离执行器时 **skip**，原因固定、可在日志里搜到，例如：`SKIP sandbox product gate: isolated executor absent`。  
   跳过不是通过。CI 摘要必须能看出这些用例被跳过，而不是断言 `passed=true`。

2. **失败**  
   若该用例被标成产品门禁，却在无隔离执行器时仍执行并断言通过（包括走到 `fixed_nonempty_source`），该 job **失败**。不得把这种绿当作门禁通过。

mock 适配器自身的单测可以留下，但必须标成 mock-only（建议 marker `sandbox_mock_only`），与产品门禁分开。它们只证明 mock 类的旧行为，**不能**写进「练习真执行已验收」。

实现期改 `.github/workflows/ci.yml` 时：可以继续导出 `MODEL_GATEWAY_MODE=fake`；不要为了绿而把 `SANDBOX_BACKEND=mock` 接上产品门禁。无执行器时不要新增「必须连真沙箱否则整条 CI 失败」的步骤。

---

## 7. 发布、灰度、回滚

- **对外灰度仍不做。** 不出现「可发布」宣传。开放项里的灰度前置不因本轮关闭。真执行不等于开放灰度。
- 本轮无生产发布、无灰度百分比、无备份清空、无对外删除闭环收口。
- 正式生产部署仍不在本地 Compose 路径里。

回滚与止损：

| 动作 | 允许 | 禁止 |
| --- | --- | --- |
| 停新沙箱任务 | `SANDBOX_NEW_JOBS_ENABLED=false`。用户可见为不可用，不记通过 | 停任务后改记通过，或界面写成 mock |
| 事故时临时假模型 | 仅调试可设 `MODEL_GATEWAY_MODE=fake`；production 仍拒绝启动 | 把 `.env.example` / Compose 默认改回 fake；用假模型填课纲或画像并当成成功 |
| 沙箱回退 | 回到上一版**仍拒绝 mock 记通过**的配置；不可用就 503 | 把 `SANDBOX_BACKEND` 调回 `mock`，或恢复「非空即通过」 |
| 数据 | 回滚应用版本时不把新落库行当成止损删掉。迁移的向前兼容由实现按穹顶方案做 | 用清库、`down -v` 或「备份已清空」充当本轮交付 |

---

## 8. 监控与操作手册（实现期补，本文件不改 baseline）

最低可见，不新选监控产品。沿用现有 JSON 日志（`request_id`、`route`、`error_code`、`latency_ms`）和 `GET /metrics`。

- 隔离不可用、超时、执行失败：日志有 `error_code`（503 一类为 `SANDBOX_UNAVAILABLE`），**不含**密钥、源码全文、Cookie。
- 不得把这类失败打成成功或 `passed=true`。
- 告警在对外灰度前不新开值班。实现期至少保证：本地日志能看出 503 与「未记通过」。Job 积压 / 死信沿用既有口径，本轮不因落库改成新队列。

操作手册（根 `README.md` 等）在实现期更新，不在本文件改：

- 本地默认改为隔离真执行；缺执行器时进程起不来或练习 503。
- 两个上限变量的建议名与默认 5，并写明变量名可改。
- CI 段写明：Fake 模型允许；无隔离执行器时产品沙箱门禁是跳过或失败，不是 mock 通过。
- 回滚段删掉「切回 mock 即安全」的暗示。止损只有停新任务，且不得记通过。

---

## 9. 风险

| 风险 | 处理 |
| --- | --- |
| 实现时漏改某一处默认（只改 Compose、没改 `config.py`，或相反） | §3.2 清单全部改完才算狗粮默认成立。只改一处仍会静默 mock |
| 有人用 CI 绿宣称真执行或重启不丢 | §6 写明证据在本地 / 狗粮。跳过必须可见 |
| 落库时顺手加对象存储或新队列 | 禁止。沿用 Postgres；放不下的导出字节由穹顶另定 |
| 回滚图省事改回 mock | §7 禁止。不可用就停任务 + 503 |
| 配额进程内计数被当成「今天还能跑多少次」的产品能力 | 不验收。拒绝时不得记通过 |

---

## 10. 交接

- **完成内容**：MVP-5.4 运行与发布口径。只新增本文件。
- **变更文件**：`docs/initiatives/MVP-5.4/specs/云舟-MVP-5.4-运行设计.md`。
- **验证**：对照草案沙箱 / 落库验收与现行 `config.py`、`docker-compose.yml`、CI。未执行构建、测试、部署。未改代码与 Compose，故无运行时验证。
- **未执行检查**：质量 Hook、镜像构建、健康检查、真沙箱、重启落库。均留给实现期。
- **遗留风险**：见 §9。供应商名称与表结构不在本文件拍板。
- **下一角色**：穹顶（表结构 / 接口；本文件不代选库以外的中间件）、玄武（实现期改默认与落库）。明镜验收时：CI 跳过或失败的写法，与本地狗粮的真执行、重启不丢分开看。
- **下一步**：实现期按 §3.2 改运行默认；按 §5 把仍在内存的对象写入现有 Postgres；按 §6 改 CI 门禁表达。本轮不发布、不开灰度。
