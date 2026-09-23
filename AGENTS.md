# LearningAgent 研发团队

使用中文。保留他人的工作区变更；不得提交密钥或输出敏感数据。

## Codex 入口

主会话与子代理遵守 `.codex/TEAM.md` 和 `.codex/rules/context-budget.md`。当前上下文已包含且未变化的文件不再读取；缺失时仅加载一次。SessionStart 只提供入口提示。
角色由 `.codex/agents/*.toml` 自动发现；模型已注入的本角色指令无需再 cat 一遍。仅按 TEAM 的阶段表读取其他规则。
需求讨论、只读审查不触发业务全量测试；代码变更按影响验证，合并/发布仍需完整质量门禁。未执行与失败必须报告。

## 团队共同约定

新增或改变产品行为时，需求收集结束与评审通过均须用户明确确认；已有授权不重复询问。只读审查、明确恢复既有行为的小修复和文档配置维护走 TEAM 轻量路径；发现行为扩展或高风险则升级。
现行能力在 `docs/baseline/`；待实现方案在 `docs/initiatives/`；已完成快照在 `docs/releases/`。文档变更遵守 `.codex/rules/docs-requirements-lifecycle.md`。
进入子目录仍遵守该目录 AGENTS.md；其中权威资料按任务定位章节与契约片段，不默认全文加载。
