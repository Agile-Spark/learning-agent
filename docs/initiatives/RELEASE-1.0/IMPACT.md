# IMPACT · RELEASE-1.0 影响面简报

> 硬上限：≤80 行。历史经本文件指针进入；禁止默认通读 `docs/releases/**`。

| 字段 | 值 |
| --- | --- |
| 版本 | RELEASE-1.0 |
| 作者 | 北辰 |
| 日期 | 2026-09-23 |
| 目标一句话 | 正式产品完善：A+B；Classroom 打透 LangGraph + Runtime Harness + 模块化隔离 + A–E 闭环与旧路径退役；落实 §21.2 |

## 1. 本轮范围（In / Out）

| 类型 | 条目 |
| --- | --- |
| In | A+B；§21.2 六项；Classroom 及其依赖链路完整交付；旧课堂执行路径退役 |
| Out | 对外公开灰度；全站多 Agent；语音课堂；生产 IdP；本刀无强制视觉大改（丹青不调度） |

## 2. 触及的现行权威（baseline）

| 路径 | 为何触及 |
| --- | --- |
| `docs/baseline/architecture/01-Agent与学习状态架构.md` | Agent / 课堂状态 |
| `docs/baseline/architecture/02-API事件与数据架构.md` | 事件与契约 |
| `docs/baseline/architecture/03-安全隐私与沙箱架构.md` | 工具/沙箱边界 |
| `docs/baseline/architecture/06-前端架构.md` / `07-后端架构.md` | 模块化隔离 |
| `docs/baseline/architecture/OPEN-ITEMS.md` | 工程债与不做项 |
| `docs/baseline/interaction/DESIGN.md` | 交互/视觉不漂移（非本刀大改） |

## 3. 继承项（仅指针）

| ID / 来源 | 一句话 | 本轮动作 |
| --- | --- | --- |
| OPEN-ITEMS「本版明确不做」 | 灰度/语音/生产 IdP 等 | 避让，不重开 |
| 方案 A/B（initiative specs） | LangGraph+Harness；模块化隔离 | 纳入实施规格 |
| 评审结果（已终签） | 产品范围与验收包 | 已决，禁止重开 |

## 4. 建议参与角色

| 角色 | 是否调度 | 理由 |
| --- | --- | --- |
| 北辰 | 是 | 范围 / 冻结确认 / 验收 |
| 流光 | 是 | §21.2 / IX |
| 丹青 | 否 | 无视觉大改 |
| 穹顶 | 是 | 主技术设计 + 契约补丁 |
| 灵枢 | 是 | AI / 评测 / 预算 |
| 镇岳 | 是 | 安全门禁 |
| 云舟 | 是 | 运行 / 迁移 / 双开关 |
| 玄武 / 织梦 / 明镜 | 阶段②关闭后 | 编码与测试 |

## 5. 当前 Stage Packet（技术设计 · 待用户确认阶段①冻结）

| 允许读 | 禁止默认读 |
| --- | --- |
| 本文件、`STATUS.md`、评审结果、临时闭合清单、阶段① specs（穹顶主设计+契约补丁+点名角色规格）、上表 baseline | `releases/**` 全文；已清理的过程专文；需求收集聊天 |

**下一步唯一动作：** 北辰汇总 [穹顶技术方案评审](./reviews/穹顶-RELEASE-1.0-技术方案评审.md) → **用户**确认 Q-01（阶段①冻结；≠ 编码准入）。
