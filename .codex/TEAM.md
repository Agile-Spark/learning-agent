# Codex 团队入口

与根 AGENTS.md、rules/context-budget.md 构成唯一常驻包；同一上下文同修订只加载一次。以下路径相对 .codex/。

## 调度与状态

- 主会话先按影响选档：轻量（只读、明确修复既有行为、文档配置维护）只记简短范围、所有权和验证，不强制 initiative/完整 PRD/packet；普通新功能保留结束收集与评审通过双确认，产物按影响写 N/A；高风险跨模块、安全或迁移走完整流程。发现新增行为或风险升级时重判。
- 主会话统一调度 agents/*.toml，按影响裁剪：北辰 → 流光/丹青 → 穹顶 → 开发 → 测试/安全 → 运维 → 北辰。
- 独立任务以 `fork_turns="none"` 派发，传任务、阶段、所有权、验证、授权及 packet 路径（若适用）。工具不支持时使用最小历史能力并说明限制，不宣称已隔离。
- 同任务同阶段复用子代理；主调度按派发文本、工具回传和新增片段估算每个子任务累计输入，接近 32000 字符先收口，达到上限不再续传。正常代码、片段和指纹更新不触发重建或重新审批；实际批准范围、阶段或任务边界变化，或输入达限时落盘后重建。
- 正式迭代阶段切换保存 STATUS / IMPACT / 最近 HANDOFF，提供恢复入口；新阶段子代理只接收当前短卡与必要片段。主会话历史不会自动清空，长迭代在阶段边界提示用户可用新会话从这些入口恢复；继续原会话时只读当前阶段增量。未经请求不自动创建桌面任务。
- 普通/完整流程双确认记入 STATUS：原话/证据、获批修订及范围；既有有效授权不重问。
- 每阶段指定唯一账本写入者（默认主调度，可委派北辰），STATUS 记录 writer；先完成交接再换 owner。其他角色只交差分，独立产物写分配文件。
- open 总数不限，完整落盘；当前对话聚焦 ≤5，阻塞按任务依赖判断，已决保留并禁止无依据重开。
- 并行只用于独立任务且文件所有权不重叠；不得覆盖其他角色的修改。
- 子代理处理中只回传新决策、阻塞项和精确路径；正式交接或阶段结束才形成一次 HANDOFF，后续修正只回传差分，不在主会话重复粘贴短卡正文。

## 按阶段加载（只读相关章节）

| 使用者 / 阶段 | 规则或技能 |
| --- | --- |
| 主调度首次进入对应阶段 | rules/team-orchestration.md |
| 北辰、主调度建轮/状态转换/收口 | rules/docs-requirements-lifecycle.md |
| 设计完成、开发准入、测试/发布 | rules/delivery-gates.md |
| 修改后端 | rules/backend-quality.md + rules/package-managers.md 后端节 |
| 修改前端 | rules/frontend-quality.md + rules/package-managers.md 前端节 |
| 流光、丹青、视觉实现 | rules/design-system.md + DESIGN.md 指定章节 |
| 聊天 UI | skills/frontend-ui/SKILL.md |
| “北辰，开始需求收集” | skills/beichen/SKILL.md |

规则不按 glob 全载。正式交接/长文使用经 scripts/check_context.py 校验的 packet；高频代码用路径和必要片段，可无 manifest。获批 initiative 增量在明确批准范围内优先，未涉及部分用 baseline；验收并生效后才回写 baseline。
