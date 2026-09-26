# IMPACT · RELEASE-1.0

| 字段 | 值 |
| --- | --- |
| 范围负责人 / 唯一写入者 | 北辰提供产品差分 / 主调度 `/root` 写入 |
| 流程档位 | 完整 |
| 日期 | 2026-09-23 |
| 目标 | Classroom 持久 Run 与受控教学闭环；触及代码的依赖隔离 |

## 1. 范围

| 类型 | 条目 |
| --- | --- |
| 候选 In | 课堂已受理 Run 的状态、重进与显式停止；教学/求助；授权与恢复；课堂纵切的模块边界 |
| 当前结论 | 2026-09-25 用户确认本轮本地 dev 需求已验收，本次不发布；历史实施证据保留，最新状态见 STATUS |
| Out | 历史 thread/旧 checkpoint 迁移、代码快照之外的审批动作、全站 Agent 化、未经审批的代码执行、自动改路径/掌握/项目结果、语音、多设备协作、拆仓微服务、公开灰度 |

## 2. 本轮权威与证据

| 路径 | 相关章节 / revision | 用途 |
| --- | --- | --- |
| `docs/baseline/product/北辰-MVP-5.5-产品决议.md` | “要做”第 2～3 项 / 现行 | 请求内流式及未保存不补写；仅已受理课堂 Run 的新语义待批 |
| `docs/baseline/product/AI Learning Agent MVP 需求拆解与优先级.md` | §2～4 / 现行 | 用户范围、课堂求助和掌握等产品约束 |
| `docs/baseline/architecture/OPEN-ITEMS.md` | “工程债”“若未来对外灰度” / 现行 | 开放项与公开灰度阻断；不自动关闭 |
| `docs/initiatives/RELEASE-1.0/product/北辰-RELEASE-1.0-需求收集草案.md` | `draft-2026-09-23-0.4` / 已获评审通过 | 技术设计实施权威：R10-01～R10-11；R10-09 为 Out |
| `docs/initiatives/RELEASE-1.0/specs/穹顶-RELEASE-1.0-技术设计任务卡与ADR.md` | 设计稿 / 三方已复核 | ADR-01～04、T1～T6 | T1～T6 有条件开发准入；AC 和发布未验收 |
| `docs/initiatives/RELEASE-1.0/specs/Classroom-Agent-技术架构重设计-LangGraph与运行时Harness.md` | §1～2、§5、§12、§20～21 / 0.1 讨论稿 | 候选技术路径；与获批需求冲突处须重写，不直接实施 |
| `docs/initiatives/RELEASE-1.0/specs/项目代码模块化与依赖隔离方案.md` | §1～2、§4～9 / 0.1 讨论稿 | 渐进隔离候选；未获整体批准 |
| `backend/app/api/v2/classroom.py`、`backend/app/entrypoints/agent_worker/` | 当前工作代码 | v2 命令/读面与 Worker 骨架的静态证据 |
| `frontend/components/classroom/classroom-page.tsx` | 当前工作代码，发送/快照/取消相关段 | 课堂发送、快照、SSE、取消均走 v2；无 v1 fallback |

草案不覆盖未获批准范围；验收并实际生效后才回写 baseline。旧六项“已同意”缺原始用户消息指针，见 STATUS。

## 3. 继承与角色

| 来源 | 本轮动作 |
| --- | --- |
| `docs/baseline/architecture/OPEN-ITEMS.md` “若未来对外灰度” | 顺延；本轮不宣称生产就绪 |
| `docs/releases/MVP-5.5/DELIVERY.md` “未实现 / 明确不做” | 保留既有边界，课堂新语义需单独批准 |
| 北辰 | 产品需求与验收口径；负责收口与验收 |
| 流光、丹青 | 按课堂状态/恢复体验决定交互评审；若无新视觉规范，丹青可 N/A |
| 穹顶、灵枢 | 设计课堂协议、模块与教学 Agent 能力；设计稿已提交并复核 |
| 镇岳、云舟 | 授权/数据/进程与故障恢复联评已完成；实施与发布再验证 |
| 玄武、织梦、明镜 | 玄武/织梦分别拥有 T1 后端/前端文件；明镜按任务验收与证据独立复核 |

## 4. 当前读取入口

获批产品入口为 `product/北辰-RELEASE-1.0-需求收集草案.md` `draft-2026-09-23-0.4`。技术设计入口为 `specs/穹顶-RELEASE-1.0-技术设计任务卡与ADR.md`；三方复核与历史验证见 `reviews/技术设计联评收口.md`。本轮用户验收已完成，本次无发布任务；Dashboard 与历史目标列表调整另行确认范围，不扩大本轮验收范围。
