# STATUS · MVP-5.8

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-5.8 |
| 状态 | `accepted`；已确认归档，本次不发布 |
| 负责人 | 主调度 `/root` |
| 流程档位 | 完整：全站旧运行实现退役、跨模块依赖与数据处置风险 |
| 当前子阶段 | T8 产品收口完成 / 已归档 |
| 唯一账本写入者（writer） | 北辰 `/root/beichen_requirements`（受委派） |
| 写入权交接 | 主调度 → 北辰；2026-09-28，当前任务消息授权 |
| 下一角色 / 唯一下一动作 | 无；后续生产发布须另行授权 |
| 暂停处置 | 无；不影响 MVP-5.6 实现 |
| 开始日期 | 2026-09-28 |
| 目标一句话 | 用 v2 完整承接现行能力，本地一次性清理 v1 专属实现，保留有明确 v2 引用的通用逻辑并清理冗余。 |

## 审批与生效账本

| 门禁 / 决议 | 结果与日期 | 审批人及原话 | 证据 | 获批范围 / 排除项 |
| --- | --- | --- | --- | --- |
| 新建草案 | 已登记，2026-09-28 | 用户明确要求新建需求；核心范围按任务消息确定 | 当前会话 | 仅启动收集；不等于结束收集、评审通过或开发授权 |
| Q-01 处理 | 已确认，2026-09-28 | 用户：“列出缺口，由我逐项决定是否保留” | 当前会话 | 缺口逐项决策；不自动补齐或删除 |
| Q-02 方向 | 部分确认，2026-09-28 | 用户：“清理旧链路专属数据，具体清单确认后执行” | 当前会话 | 仅旧链路专属数据；具体清单须执行前确认；v1 专属代码本轮不得延期 |
| 本地清理范围 | 已补充，2026-09-28 | 用户：“补充一点，本地要清理干净 v1 版本遗留的逻辑代码，不能存在后续处理的场景” | 当前会话 | 清零确认的 v1 专属可执行逻辑及其引用；有效契约、退役负向测试、历史 release/审计和必要迁移保留 |
| 结束收集 | 已确认，2026-09-28 | 用户：“需求收集结束” | 当前会话 | 冻结 `product/v2全面替代v1需求草案.md` `draft-2026-09-28-0.3`；SHA-256 `fa7b9d4d8d2cda7fed4d49923fc227590c58b8b816a7669742500da99a3171a2`；仅进入需求评审 |
| 需求评审意见 | 已汇总，2026-09-28 | 五角色初审差分见 `reviews/需求评审汇总.md` | 当前会话主调度归并 | `review-2026-09-28-0.4`；有条件/补齐后通过，明镜保留暂不通过原稿证据；不等于用户通过 |
| 确认项复评 | 已记录，2026-09-28 | 用户：“重新进行确认项评审” | `reviews/需求评审汇总.md`「确认项复评」 | 穹顶 1/2 有条件、3 通过、4 阻断；镇岳矩阵有条件且数据清理阻断；灵枢 AI 1–4 通过但实施需证据；明镜/云舟门槛未满足；Q-02 仍 open |
| 用户评审确认项 | 已确认，2026-09-28 | 用户原话：“确认”；确认对象为逐文件逐符号判定账本 + 四层清零证据包 | `reviews/需求评审汇总.md`「用户评审确认项」 | 锁定评审口径；不等于整体需求评审通过 |
| 用户手动数据清理 | 已报告，2026-09-28 | 用户：“数据已经全部手动改清理，数据库，redis 全部重建” | 当前会话；`OPEN-QUESTIONS.md` Q-02 | Q-02 关闭；本轮不再计划旧数据删除或重复重建。仅用户报告，未独立验证外部存储或备份恢复；须保护重建后新数据 |
| 0.5 五角色正式复评 | 已完成，2026-09-28 | 独立角色结论，非用户审批 | [评审汇总](./reviews/需求评审汇总.md)「0.5 正式复评收口」及五份独立报告 | 目标 `review-2026-09-28-0.5`；SHA-256 `3372a973db4cb8e57cfee753684ee9b1ed851636ca5327499c4c7814dfbad3b0`；穹顶/灵枢/明镜/云舟通过，镇岳有条件通过且无新增需求阻断；条件留技术设计与实施验收，不代表测试或发布通过 |
| 需求评审通过 | 已确认，2026-09-28 | 用户：“评审通过” | 当前会话；[0.5 正式复评汇总](./reviews/需求评审汇总.md) | 获批 `product/v2全面替代v1需求草案.md` `review-2026-09-28-0.5`；SHA-256 `3372a973db4cb8e57cfee753684ee9b1ed851636ca5327499c4c7814dfbad3b0`；仅进入技术设计，非实施/验收/发布授权 |
| 技术设计联评 | 已获授权，2026-09-28 | 主调度传达用户授权开始技术设计联评 | 当前会话；[设计材料](./specs/技术设计.md) | 穹顶已提交技术设计、去留判定账本、任务卡、四层证据计划；当前仅联评，不构成开发准入 |
| 设计联评与开发准入 | 已完成设计，2026-09-28 | 镇岳最终复核通过 S-01；其余联评条件已由穹顶吸收 | `specs/技术设计.md` `design-2026-09-28-0.4`、[设计联评报告](./reviews/) | 安全最终通过；进入 T2/T3 实施；I-02/03 属实施核查；Q-02 保持关闭 |
| Q-03 用户决议 | 已确认，2026-09-28 | 用户：“确认不保留旧语义，直接删除 v1” | `OPEN-QUESTIONS.md` Q-03 | 旧 request_help/Dial/help_pending_retest/checkpoint/event、submit_turn/phase/Judge 不迁移到 v2；直接删除对应 v1 专属实现；进入 T2 |
| T2 后端退役 | 已完成，2026-09-28 | 玄武 T2 文档收据 | `backend/app/application/classroom_service.py` 删除；`domain/classroom/script_excerpt.py` 迁移及消费者更新 | 4 个测试旧导入待 T5 迁移/负向清理；`wiring.py` 字符串说明待 T3；未恢复删除；Python 3.9 `datetime.UTC` 与 uv cache 权限阻碍部分测试，非需求结论 |
| T3 AI 清理 | 已完成，2026-09-28 | 灵枢 T3 文档收据 | `backend/app/adapters/langgraph` 三旧模块删除，wiring/factory 说明更新；Gateway/Worker/TeachGraph 定向 20 passed | 生产源码无旧引用；compileall 因环境 PermissionError 未执行；进入 T5，未宣称四层清零 |
| T5a 前置验收 | 已完成，2026-09-28 | 明镜 T5a 文档收据 | fixture/import/旧语义测试清理；v1 REST/SSE 严格 404；旧模块不可导入与旧 worker 负向测试 | uv cache 权限、系统 pytest 缺失、compileall cache 权限阻断；未宣称测试通过；T5b 依赖 T6 |
| T4 前端核查 | 已完成，2026-09-28 | 织梦 T4 收据 | 前端无 v1 旧引用（N/A）；lint/typecheck/116 Vitest 通过 | Turbopack build Operation not permitted；无代码变更；不宣称构建完成 |
| T6 dev 验收口径 | 已调整，2026-09-28 | 用户授权 dev 宿主验证 | Docker 镜像/Compose 启动 N/A；保留本地 DB/Redis、uv/frontend、API/Worker、schema/namespace | 本地服务已启动但沙箱连接 127.0.0.1 Operation not permitted；不清数据，待 socket 访问后重跑 |
| T6 产物与隔离环境 | 未通过，2026-09-28 | 云舟 T6 失败收据 | 输入 manifest/hash 已冻结；Compose 主配置与 profiles config 通过 | uv build/yarn install/build、Docker build/start、隔离 DB/Redis/checkpointer 被 DNS、uv cache、Docker socket、端口权限阻断；未触碰用户数据，未宣称清零 |
| T6-dev 本地复验 | 部分通过，2026-09-28 | 本地访问批准后的 dev 收据 | pg_isready、Redis PONG；原 `.env` 指向不存在的 `learning_agent`，本地创建开发 DB 后 Alembic 到 `0014`，`langgraph_runtime_dev` schema 初始化；dev API live/ready 200、旧 v1 404；前端 dev 页面/rewrite 200、旧 v1 404；进程已停止 | Docker N/A；Worker 启动、uv/frontend 构建与 T5b 证据仍缺，不宣称全绿或四层清零；保护现有数据 |
| T6-dev 构建与 Worker | 部分通过，2026-09-28 | 云舟追加收据 | backend wheel/sdist 临时 uv cache 构建并扫描通过，app 旧可执行模块无；Agent Worker 教学图以 `SERVICE_NAME=agent_worker` + fake Gateway 装配成功 | 前端生产 `yarn build`：Turbopack 权限失败，Webpack 暴露既有 HeroUI client-only Server Component 错误；按 dev 口径保留生产构建未通过；进入 T5b，未宣称全绿 |
| T5b 真实依赖子集 | 部分通过，2026-09-28 | 主会话升级权限收据 | Redis 隔离库 15 + dev DB `learning_agent`：100 collected，98 passed/2 skipped；覆盖 v1/v2 契约、课堂、删除屏障、Worker、数据权利、依赖 job | 未做全量零副作用快照或安装后独立复跑；前端生产构建与全量质量门禁既有失败保留；不宣称全层通过 |
| 验收并生效 | 已完成，2026-09-29 | 用户：“剩余 2 项手动执行，状态改为已完成” | `evidence/镇岳-t7-security-acceptance.md`「第二十六轮用户手动完成确认」 | T7 两项残余条目按用户手动确认关闭；自动化证据边界保持原样 |
| T8 UAT 收口 | 已完成，2026-09-29 | 主调度启动 T8；UAT/质量门禁结果见收据 | `evidence/北辰-T8-UAT.md`、`DELIVERY.md` | 本地 dev UAT 通过；等待用户最终验收并生效，不宣称生产发布 |
| 归档 | 已完成，2026-09-29 | 用户：“MVP-5.8 已确认，归档” | `DELIVERY.md`、`README.md` | initiative 已迁入 `docs/releases/MVP-5.8/`；本次不发布 |

## 上下文入口

| 文件 | 用途 |
| --- | --- |
| [IMPACT.md](./IMPACT.md) | 影响面、权威指针与参与角色 |
| [OPEN-QUESTIONS.md](./OPEN-QUESTIONS.md) | Q-01～Q-02 已决；Q-03 语义差异待用户逐项决定 |
| [HANDOFF.md](./HANDOFF.md) | 技术设计交接短卡 |
| [产品草案](./product/v2全面替代v1需求草案.md) | 评审修订范围、规则与 UAT |
| [评审汇总](./reviews/需求评审汇总.md) | 历史差分与 0.5 正式复评收口；五份独立报告见该文链接 |
| [需求评审 packet](./packets/requirements-review.json) | 已校验评审片段 |
| [技术设计 packet](./packets/technical-design.json) | 获批需求及影响面交接片段 |
| [设计联评 packet](./packets/design-review.json) | 获批需求和穹顶设计工作片段 |
| [T1 实施 packet](./packets/implementation-t1.json) | 获批需求、设计必要片段与 T1 穷尽盘点指令 |
| [T2 实施 packet](./packets/implementation-t2.json) | T2 旧语义/后端退役输入 |
| [T3 实施 packet](./packets/implementation-t3.json) | T3 AI 清理输入与边界 |
| [T5 实施 packet](./packets/implementation-t5.json) | T1/T2/T3 差分、四层证据与 T5a 指令 |
| [T6 实施 packet](./packets/implementation-t6.json) | dev 路径 T6：本地 DB/Redis 与应用构建/启动验证 |
| [T5b 实施 packet](./packets/implementation-t5b.json) | 冻结产物安装后复测、v2 回归与隔离零副作用 |
| [T7 实施 packet](./packets/implementation-t7.json) | T5b 收据与安全矩阵/零副作用验收指令 |
| [T4 实施 packet](./packets/implementation-t4.json) | 前端旧请求/rewrite/fixture/v2 路由核查指令 |

用户已明确批准 `review-2026-09-28-0.5` 需求，技术设计完成；Q-03 是 T1 发现的新产品语义差异，待用户逐项决定。数据库、Redis 重建为用户报告，不代表本轮验证通过；Q-02 保持关闭，本轮不清理旧数据。
