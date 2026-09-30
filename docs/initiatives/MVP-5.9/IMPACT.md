# IMPACT · MVP-5.9 Goal 交互优化

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-5.9 |
| 范围负责人 / 唯一写入者 | 北辰 / 主调度 |
| 流程档位 | 完整：跨前后端、状态机、Agent 配额与学习大纲契约 |
| 日期 | 2026-09-29 |
| 目标一句话 | 让 goal 从创建对话到确认、学习、完成和归档可追踪 |

## 1. 本轮范围（In / Out）

| 类型 | 条目 |
| --- | --- |
| In | goal 创建页 suggestion 与服务端会话恢复；goal 列表状态筛选、三种排序与游标分页；状态迁移；详情与课堂入口；软删除/归档规则；Agent 交互次数限制及 Q-28 单次无主题补填；扩展 SyllabusDraftV1；ChatMessagePlugin 与 TimeLine；逐条学习反馈、自检清单、项目与完成门禁 |
| Out（本轮明确不做） | 大纲编辑器、导入导出、TimeLine 编辑/回放、跨 goal 聚合、统计报表、通知与后台调度优化；复杂多租户策略沿用现有基线 |

## 2. 实施权威

| 路径 | 章节/行段 | revision | 为何触及 |
| --- | --- | --- | --- |
| `docs/baseline/interaction/AI Learning Agent 最终交互架构 5.0.md` | 页面层级、最终主流程 | baseline | 目标创建、确认后进入课堂的现行交互 |
| `docs/baseline/architecture/06-前端架构.md` | 路由与目标详情/课堂入口 | baseline | 页面和路由影响 |
| `docs/initiatives/MVP-5.6/product/学习目标删除需求草案.md` | 范围、历史数据切换策略 | review-5 | 删除范围及永久清理与本轮软删除冲突 |
| `docs/initiatives/MVP-5.9/product/goal交互优化需求草案.md` | 全文 | review-3，sha256:3bc9197110e6cc6898d1c06d48cc4ced70a3b65f59fd1f761c471d600e863dc2，用户已批准 | 本轮获批增量 |
| `docs/initiatives/MVP-5.9/product/技术设计阶段补充决议.md` | Q-28 | addendum-1，sha256:48b00f70844f3e26f0f0175e9562d601d419b124e4b7be22168756664a55dc8d，用户已明确选择 | 无主题且 13 次用尽的单次补填边界 |
| `backend/.env.example`、`backend/.env.compose-path-b.example` | Goal interaction policy 示例值 | Q-36，用户明确技术配置指令 | 本轮 10/13/5/1/1 次数来源；实现阶段接入 Settings、Compose 和 worker |

## 3. 建议参与角色

| 角色 | 是否调度 | 理由 |
| --- | --- | --- |
| 北辰 | 是 | 范围、状态机和产品验收 |
| 流光 | 评审阶段 | 创建恢复、列表操作和状态反馈 |
| 丹青 | 评审阶段 | ChatMessagePlugin、TimeLine 和状态视觉 |
| 穹顶 | 是 | 状态、会话配额、大纲和时间线契约 |
| 灵枢 | 评审阶段 | Agent 计数、生成指令和结构化输出 |
| 镇岳 | 评审阶段 | 目标归属、删除/归档授权和数据边界 |
| 云舟 | 技术设计复核 | 旧永久删除接口切换、运行任务停写与迁移/回滚 |
| 玄武 / 织梦 / 明镜 | 后续阶段 | 后端、前端实现和回归验收 |

## 4. 当前读取入口

| 当前子阶段 / task | manifest 路径 / 批准 revision | 阅读目的 |
| --- | --- | --- |
| 技术设计 / 穹顶主规格 | `packets/goal-technical-design.json` / review-3 | 状态、数据、接口、迁移与任务拆分 |
| 技术设计 / 灵枢专项 | `packets/goal-agent-design.json` / review-3 | Agent、配额、结构化输出与评测 |
| 技术设计 / 流光交互 | `packets/goal-interaction-design.json` / review-3 | 页面状态、恢复、TimeLine 与验收 |
| 技术设计 / 安全、运维、测试差分 | `reviews/技术设计安全复核.md`、`reviews/技术设计运维复核.md`、`reviews/技术设计测试复核.md` / review-3 + addendum-1 | 开发准入与发布门禁；Q-29～Q-35 技术契约收口 |
