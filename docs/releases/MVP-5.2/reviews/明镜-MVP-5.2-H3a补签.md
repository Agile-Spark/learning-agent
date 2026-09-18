# 明镜 · MVP-5.2 · H3-a 补签（真 PG / `.env` 宿主路径）

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-18 |
| 作者 | 明镜 |
| 对照 | [北辰-MVP-5.2-H3a本地依赖狗粮口径](./北辰-MVP-5.2-H3a本地依赖狗粮口径.md) · QD-1A |
| 工作区 | `/Users/wangshunquan/work/overseas/LearningAgent` |
| **结论** | **通过** |

---

## 1. 结论摘要

在**宿主** Postgres + Redis（根目录 `.env` 指向 `127.0.0.1:5432` / `6379`）、**禁止** Compose 起库的前提下：课堂 ≥2 轮 turns → **杀掉并重启**同套 `.env` 的宿主 API → 同 `thread_id` 的 `GET .../history` 与 thread 快照中 **phase / current_node_id / UI turns（event_id + 文案）一致**。

- `/health/ready`：`database=ok`、`redis=ok`、`session_backend=redis`（**非** Memory / skipped）
- LLM：`MODEL_GATEWAY_MODE=fake`（持久化验收不依赖真钥）
- **未**执行 `docker compose ... up postgres redis`（含 deps）

---

## 2. 执行环境

| 项 | 值 |
| --- | --- |
| OS | darwin 25.6.0 |
| API | 宿主 `uv run uvicorn app.main:app --host 127.0.0.1 --port 3001` |
| 配置 | `set -a && source ../.env && set +a`；覆盖 `MODEL_GATEWAY_MODE=fake` |
| DATABASE_URL | `postgresql+psycopg://…@127.0.0.1:5432/learning_agent`（本机进程监听 5432） |
| REDIS_URL | `redis://127.0.0.1:6379/0`（本机 redis-server） |
| PERSISTENCE_STRICT | `true` |
| 迁移 | `uv run alembic upgrade head`（已在 head） |
| Compose 库 | **未使用** |

### ready 证据（重启前后均同形）

```json
{"status":"ok","checks":{"config":"ok","database":"ok","redis":"ok","session_backend":"redis","sandbox":"mock","model_gateway":"skipped"}}
```

---

## 3. 狗粮步骤与对象

1. 注册用户 `h3a_1789695339@example.com` → 建目标 → clarify(`LLM prompt`) → 诊断 4 题 → plan confirm → `POST .../classroom/thread`
2. 同 thread **2 轮** `POST .../turns`（Fake LLM）
3. 记录重启前 snapshot / history
4. **kill** 监听 3001 的 uvicorn → 用**同一套** `.env` + `MODEL_GATEWAY_MODE=fake` 再起
5. 复用 Redis 会话 Cookie（仍 200）→ 再 `GET` thread + history，逐项比对

| 字段 | 值 |
| --- | --- |
| `goal_id` | `goal_xm9KbRPBnCtCSBXHu2yrKA` |
| `thread_id` | `thr_2ODywR3gy4YoGnN5CyEQCQ` |
| `course_version_id` | `cv_mock_c1_llm_v0` |
| 重启前 phase / node | `REMEDIATING` / `sk_c1_01_api_call` |
| 重启后 phase / node | `REMEDIATING` / `sk_c1_01_api_call` |

---

## 4. 比对结果

| 检查项 | 重启前 | 重启后 | 结果 |
| --- | --- | --- | --- |
| ready.database / redis | ok / ok | ok / ok | 通过 |
| session_backend | redis | redis | 通过（非 Memory） |
| thread.phase | REMEDIATING | REMEDIATING | 通过 |
| thread.current_node_id | sk_c1_01_api_call | sk_c1_01_api_call | 通过 |
| history.events 条数 | 5 | 5 | 通过 |
| history.types 序 | opening 助教 → user → 助教 → user → 助教 | 同左 | 通过 |
| event_id 序 | 见下表 | 完全一致 | 通过 |
| data.text 文案 | 见下表 | 完全一致 | 通过 |
| learning_progress（goal/thread） | path_index_v1；completed=0；total=5；phase/node 同上 | 同左 | 通过 |

### history 摘要（UI 可展示 turns）

| seq | type | event_id | text（截断） |
| --- | --- | --- | --- |
| 1 | assistant_message | `evt_av2s1fbo_phOeXqO` | 今天目标是：用最少代码打通一次聊天模型调用…（opening） |
| 2 | user_message | `evt_4vVB-ygqmsfDwfUy` | 请用 Python 例子讲一下 API 调用 |
| 5 | assistant_message | `evt_r7mLQbDmvRTLAWXp` | 收到你的回答「请用 Python 例子讲一下 API 调用」… |
| 6 | user_message | `evt_uU8xZ62JoeOcJl9k` | 还是用类比再讲一遍吧 |
| 9 | assistant_message | `evt_UQAGPjznCpxrO0Bi` | 针对你刚说的「还是用类比再讲一遍吧」… |

中间 seq（3–4、7–8）为非 UI 展示事件，history hydrate 仅返回可展示 turns，与 N-03 口径一致。

---

## 5. 通过 / 失败统计（本补签）

| 类别 | 通过 | 失败 | 跳过 |
| --- | --- | --- | --- |
| H3-a（真 PG 重启恢复） | **1** | 0 | — |
| Compose deps 库路径 | — | — |  intentionally 未跑（≠ 签字路径） |
| 真钥 LLM | — | — | Fake 覆盖（本项不要求） |
| 浏览器 UAT | — | — | 未跑（API 级签字） |

**阻断缺陷**：**无**。

---

## 6. 观察项（不挡 H3-a）

| 项 | 说明 |
| --- | --- |
| `checkpoint_ref` | 重启前后 thread 快照中 checkpoint 引用字符串可能变化；**H3-a 验收口径为 turns + phase/node**，未将 checkpoint 字符串稳定性列为通过条件 |
| 会话 Cookie | Redis 会话跨 API 重启仍有效；若仅测登录持久化亦可 login 重取 Cookie |

---

## 7. 未执行项

| 项 | 原因 |
| --- | --- |
| 前端刷新 / 浏览器重进课堂 | 本补签为 API 宿主路径；IX-B3 前端三态仍以既有质量结论为准 |
| 真 LLM 多轮文案质量 | `MODEL_GATEWAY_MODE=fake` |
| Compose Path B / deps 起库 | 北辰口径明确禁止作为 H3-a 签字路径 |

---

## 8. 发布 / 交接建议

| 项 | 内容 |
| --- | --- |
| **H3-a / QD-1A** | **签字通过**（真 PG + `.env` 宿主；非 Memory） |
| 下一角色 | **北辰**（更新 STATUS / 是否收口 DELIVERY；可选短 UAT） |
| 变更文件 | 本文件；[明镜-MVP-5.2-质量结论.md](./明镜-MVP-5.2-质量结论.md) 旁注 |
| 遗留风险 | 浏览器级恢复体验未在本补签复测；checkpoint_ref 字符串漂移若产品要钉死需另开项 |
