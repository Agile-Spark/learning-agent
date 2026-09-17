# 明镜 · MVP-5.1 W2 Auth / i18n / ready 验证报告

| 项目 | 内容 |
| --- | --- |
| 文档版本 | **0.3**（含 D-06 复测） |
| 文档状态 | **质量过程件**（非整版发布结论） |
| 作者 | 明镜（测试工程师） |
| 日期 | 2026-09-17 |
| 对应任务 | T-QA-1 / T-QA-2（specs/06）；对照产品 §6、流光 AC、镇岳 AC |
| 输入 | 产品 §6；流光交互 AC；镇岳 Auth 控制要求 / 威胁模型 §5；玄武 D-01/D-06 修复交接 |

---

## 0. 发布建议（本切片 · v0.3）

| 范围 | 结论 |
| --- | --- |
| **W2 Auth 主路径** | **通过（有条件）** |
| **合并级后端 pytest 门禁** | **通过**（**257 passed, 4 skipped**） |
| **完整 `backend-quality.sh`（ruff+mypy+pytest）** | **通过**（明镜复测 **exit 0**；D-06 已关） |
| **前端 quality / `yarn test`** | **通过** |
| **ready / Redis 严格会话（单测）** | **通过** |
| **CI Fake 策略（workflow 配置）** | **通过（配置抽检）** |
| **整版 MVP-5.1 可发布** | **否决宣称** — Compose 冒烟 / 浏览器 E2E / 真 LLM 狗粮 / 掌握·练习未迁 PG 等仍遗留 |

> **W2「有条件」现指**：Auth/i18n/ready 自动化与合并级 hook 已绿；仍缺 Compose api/web 冒烟、浏览器 E2E、AC-06/10/12、T-BE-5 真 LLM。  
> **不得**解读为「可对外发布」或「生产认证就绪」。
---

## 0.1 复测附录（2026-09-17 · 玄武修 D-01 后）

### 复测动机

玄武报告：服务延迟解析全局 store；`backend-quality` pytest **257 passed, 4 skipped**；D-02 已对齐 `profile_chat_v0_fake`；D-03 README 已清。明镜独立复跑。

### 复测环境

| 项 | 值 |
| --- | --- |
| 仓库 | `/Users/wangshunquan/work/overseas/LearningAgent` |
| Compose | 仅 `learningagent-postgres` Up；**api:3001 / web:3000 仍未监听** |
| 说明 | Compose/浏览器冒烟 **继续未执行**（进程未起，非假绿） |

### 复测命令与结果

| 套件 | 命令 | 结果 |
| --- | --- | --- |
| 后端 quality hook（v0.2） | `bash .cursor/hooks/backend-quality.sh` | 当时 **exit 1**（D-06）；pytest 已 257✓ |
| 后端 quality hook（**v0.3 现行**） | 同上 | **exit 0**：ruff✓ mypy✓ pytest **257 passed, 4 skipped** |
| pytest 全量（hook 内） | `uv run pytest` | **257 passed, 4 skipped**（含 `test_store_singleton_d01.py`） |
| Auth+ready+Gateway+contract | `uv run pytest tests/test_auth_session.py tests/test_health.py tests/test_persistence_strict.py tests/test_model_gateway_t_ai1.py tests/contract -q` | **80 passed, 4 skipped** |
| 前端单测 | `yarn test` | **54 passed** |
| 前端 quality hook | `bash .cursor/hooks/frontend-quality.sh` | **通过**（lint 0 error / 10 warnings；typecheck；test；build） |
| Compose ready 冒烟 | `docker compose ps` + curl `:3001`/`:3000` | **未执行完整冒烟**：api/web 未起 |

### 修复证据（D-01）

- `GoalService` 改为 `_store` 属性延迟 `get_goal_store()`（构造仅保留 override）
- 防回归：`backend/tests/test_store_singleton_d01.py`（goal + classroom）在复测全量中 **通过**
- 此前因 store 脱节红掉的 goals/plan/diagnostic/classroom/project 等用例已绿

### 缺陷状态变更（复测）

| ID | 原严重度 | 复测结论 |
| --- | --- | --- |
| **D-01** | 高 | **关闭** — 功能回归 + 防回归单测通过 |
| **D-02** | 中 | **关闭** — `test_profile` 断言 `profile_chat_v0_fake` |
| **D-03** | 低 | **关闭** — `backend/README.md` 无 `AUTH_DEV_LOGIN` /「开发登录」 |
| **D-04** | 低 | **仍开** — AC-06 会话固定无专用自动化 |
| **D-05** | 信息 | **仍开** — next-intl deprecated warnings |
| **D-06** | 中 | **关闭**（v0.3）— 完整 hook exit 0 |

### D-06 · quality hook 静态检查（v0.2 开 → v0.3 **关闭**）

| 项 | 内容 |
| --- | --- |
| 原问题 | ruff I001/UP038；mypy fixture `Generator` 注解 |
| 复测（2026-09-17） | `bash .cursor/hooks/backend-quality.sh` → **exit 0**：ruff All checks passed；mypy Success（168 files）；pytest **257 passed, 4 skipped** |
| 状态 | **关闭** |

### 0.2 D-06 复测附录（简记）

明镜独立再跑完整 hook：**通过**。W2 维持「通过（有条件）」；**合并级完整 backend-quality hook：通过**；整版仍不可发布。

---

## 1. 测试范围

### 1.1 In Scope

| 域 | 覆盖 |
| --- | --- |
| Auth API | register / login / logout、统一失败码、CSRF、限流、`dev/login`→410、夹具 `login_as` |
| ready / 会话严格 | `PERSISTENCE_STRICT` 行为与 ready 诚实性（单测） |
| 契约 | `tests/contract` |
| 前端 Auth/i18n | vitest + messages 对等 + 无开发登录残留 |
| CI Fake | workflow 显式 Fake |
| Gateway 骨架 | `test_model_gateway_t_ai1.py` |
| D-01 回归 | `test_store_singleton_d01.py` + 全量业务用例 |

### 1.2 仍未测 / 阻塞

| 项 | 原因 |
| --- | --- |
| T-BE-5 画像+课堂真实 LLM | 装配未宣称完成 → **阻塞/未测** |
| Compose api/web + ready 真连 | 进程未起 |
| 浏览器 E2E | 未起前端联调 |
| AC-10 日志 scrub | 未采样 |
| AC-12 重启后 PG 用户登录 | 需起 api + 迁移 |
| 掌握/练习等未迁 PG 的重启演示 | 产品/架构遗留，非本轮 Auth 门禁 |

---

## 2. 执行环境

| 项 | 值 |
| --- | --- |
| 主机 | darwin 25.6.0 |
| 后端 | Python 3.12 + uv |
| 前端 | Yarn Berry + Vitest 5 |
| Compose | postgres healthy；api/web **未起** |

---

## 3. 执行结果统计

### 3.1 初测（v0.1 · 留档）

| 套件 | 结果 |
| --- | --- |
| Auth/ready/Gateway 子集 | 36 passed |
| contract | 44 passed, 4 skipped |
| 后端全量 pytest | **29 failed**, 226 passed（D-01） |
| 前端 `yarn test` | 54 passed |

### 3.2 复测（v0.2 · 现行）

| 套件 | 结果 |
| --- | --- |
| Auth+ready+Gateway+contract | **80 passed, 4 skipped** |
| 后端全量 pytest | **257 passed, 4 skipped** |
| `backend-quality.sh` 整体（v0.3） | **通过**（exit 0） |
| 前端 `yarn test` / frontend-quality | **通过**（54 tests + build） |
| Compose 冒烟 | **未执行**（api/web 未起） |

---

## 4. 用例矩阵（Auth / ready · 现行有效）

镇岳 AC-01～05、07～09、13～14：**通过（自动化）**。  
AC-06 / AC-10 / AC-11（Compose 真连）/ AC-12：**缺口或未执行**（同 v0.1）。  
流光浏览器态 AC：仍以静态/单测代替。

---

## 5. 缺陷列表（现行）

| ID | 严重度 | 状态 | 摘要 |
| --- | --- | --- | --- |
| D-01 | 高 | **关闭** | store 单例捕获；已延迟解析 + 防回归测 |
| D-02 | 中 | **关闭** | policy_ref 断言已为 `profile_chat_v0_fake` |
| D-03 | 低 | **关闭** | README 开发登录开关文案已清 |
| D-04 | 低 | 开 | AC-06 会话固定无专用测 |
| D-05 | 信息 | 开 | next-intl deprecated lint warnings |
| D-06 | 中 | **关闭** | ruff/mypy 已修；完整 hook exit 0 |

---

## 6. 覆盖空白与遗留风险

| 空白 | 风险 | 处理 |
| --- | --- | --- |
| T-BE-5 真 LLM | 本地切真未验收 | 阻塞未测；装配后复测 |
| 掌握/练习等未迁 PG | 重启演示不完整 | 写入 DELIVERY 未实现；不挡 W2 Auth |
| 浏览器 E2E / Compose 狗粮 | 交互/运维路径漏测 | P1；拉起 api+web 后补 |
| AC-06/10/12 | 安全/持久化边角 | 补测或镇岳抽检 |

---

## 7. W2 结论（明确）

### 7.1 W2 Auth + i18n/ready 切片

**升为：通过（有条件）。**

有条件项（**不含**已关闭的 D-01～D-03、D-06）：

1. 无 Compose api/web 现场冒烟、无浏览器 E2E  
2. AC-06 / AC-10 / AC-12 仍缺口  
3. T-BE-5 真实 LLM **未测**

### 7.2 合并级后端质量门禁

| 门禁口径 | 结论 |
| --- | --- |
| **`uv run pytest`** | **通过** — 257 passed, 4 skipped |
| **`bash .cursor/hooks/backend-quality.sh` 全量** | **通过** — exit 0（ruff + mypy + pytest） |
| **前端合并门禁（frontend-quality）** | **通过**（v0.2 已核实） |

### 7.3 整版发布

**仍不可宣称 MVP-5.1 整版可发布。**

---

## 8. 交接

| 项 | 内容 |
| --- | --- |
| **完成内容** | D-06 复测关闭；完整 backend-quality hook **通过**；报告 v0.3 |
| **变更文件** | `docs/initiatives/MVP-5.1/reviews/明镜-MVP-5.1-W2-Auth-i18n-ready验证.md` |
| **验证** | `bash .cursor/hooks/backend-quality.sh` → **exit 0**；ruff✓ mypy✓ pytest **257 passed, 4 skipped** |
| **未执行** | Compose api/web 冒烟；浏览器 E2E；真 LLM；AC-06/10/12 |
| **遗留** | T-BE-5；未迁 PG 实体；无全路径狗粮；D-04/D-05 |
| **下一角色** | **灵枢/玄武**推进 T-BE-5；**北辰**认 W2 有条件通过，**勿**整版 shipped |
| **下一步** | Compose 冒烟（可选）；T-BE-5 后明镜复测 LLM |
