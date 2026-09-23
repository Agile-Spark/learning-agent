# 云舟 · RELEASE-1.0 切片 6 · 演练注入钩子（IMP-7b → IMP-10a 接线）

| 项目 | 内容 |
| --- | --- |
| 性质 | **进程内可测接线**（Compose／env + Settings 门禁）；**≠** 真机演练绿／K-03～K-05／YZ 签字 |
| 权威期望 | [阶段② OPS／演练冻结](./云舟-RELEASE-1.0-阶段②-OPS与演练冻结.md) §4／§6／附录 A；0.2 §4.4.2／§7.1 |
| 日期 | 2026-09-23 |

## 0. 注入开关（已接线）

| 键 | 取值 | 语义 |
| --- | --- | --- |
| `LA_DRILL_REDIS_FAULT` | `off`（默认）／`notify`／`session` | 见下门禁 |
| 观测标签 | `redis_fault_domain=N\|S`（metric `redis_fault_events_total`）；禁单一 `redis_down` | 与冻结 §3／0.2 §6.2 一致 |

**门禁（云舟）：**

| `APP_ENV` | 非 `off` 行为 |
| --- | --- |
| `local`／`development`／`dev`／`test` | **挂接生效** |
| `production`／`prod` | **拒启**（Settings `ValidationError`） |
| `staging` 及其他 | **忽略**（effective=`off`）+ 警告日志；compose 默认 `off` |

**唯一 helper：** `backend/app/core/redis_fault.py`（玄武／云舟共用；禁双套开关）。

**接线位置：**

| 面 | 路径 |
| --- | --- |
| 配置／拒启 | `app/core/config.py` → `la_drill_redis_fault` |
| N 域 notify | `app/adapters/redis/notify.py`（`publish_wake`／`wait_wake`） |
| S 域 session | `app/core/session.py`（`_guard_session_authority`／`check_redis`） |
| ready | `app/api/v1/health.py`（S fail → not-ready；N=`degraded` **不**单独 not-ready；可选 `checks.redis_fault_domain`） |
| 启动武装日志 | `app/main.py` lifespan → `log_armed_if_active` |

Compose：注释指向本文；staging example 默认 `LA_DRILL_REDIS_FAULT=off`。

## 1. DRILL-F2a · 只丢 `redis_notify`（不毁 session）

| 步 | 动作 |
| --- | --- |
| 1 | `LA_DRILL_REDIS_FAULT=notify` 重启 **api**（及消费唤醒的 agent_worker 若在测） |
| 2 | 保持 `REDIS_URL` 可达；**登录／session cookie 仍有效**（S 域未断） |
| 3 | 进行中 SSE／唤醒路径：期望 PubSub／notify 失败或空转 → **PG journal 补读**；Run **继续**；SSE 可恢复（`AC-M6-N`） |
| 4 | 记录：时间线 + `redis_fault_domain=N`／`notify_miss`；**不得**出现 ready 因 N 单独 not-ready |

**否决：** `docker compose stop redis`／停整 Redis 容器冒充 F2a（整停＝N+S → 按 **F2b／S**，禁勾 `AC-M6-N`）。

## 2. DRILL-F2b · session fail-closed

| 步 | 动作 |
| --- | --- |
| A（推荐） | `LA_DRILL_REDIS_FAULT=session`：会话读／写／撤销路径强制失败；`REDIS_URL` 可仍可达 |
| B（等价按 S） | 停整 Redis **仅**记本场景；勾选 `AC-M6-S`／`ALL`，**禁止**同时勾 F2a |
| 期望 | `/health/ready` → not-ready 或受保护受理／Grant 重验 **明确失败**；**不**假成功受理 |
| 记录 | `redis_fault_domain=S`／`session_store_fail` |

## 3. 双开关回滚（DRILL-R1）

引用冻结 **附录 A**／§6：`LA_ADMIT_NEW_V2_THREAD`／`LA_ADMIT_NEW_EXECUTION_COMMANDS`。

| 步 | 动作 |
| --- | --- |
| 1 | 两键均 `false` → 重启 api（及受理侧 worker） |
| 2 | 负向：已有 v2 thread 新 Run／Help／依赖入队 → **明确拒绝**；拒收带 `admit_gate=*` |
| 3 | 在途排空或明确取消；允许读／取消／对账 |
| 4 | **禁止**密钥回灌 api；**禁止**旧引擎回流；**禁止**仅关 thread 假排空 |

## 4. 红线与未宣称

- 禁整容器 Redis 停冒充 F2a；禁生产挂起 F6 类钩子（R-OPS-09）。  
- 本文件 **不**宣称 K-03～K-05／YZ-AC／COND-MJ 交付绿；真机跑通属后续北辰门禁。
- 自动化骨架：`backend/tests/drills/test_imp10_redis_fault.py`（开关／门禁／N 不毁 S／S fail-closed）；SSE／journal 补读全路径仍待玄武收口后明镜冒烟。
