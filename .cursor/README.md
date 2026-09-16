# LearningAgent Cursor 研发团队

本目录是当前项目的 Cursor 研发团队配置，由 `.codex` 迁移而来，功能保持一致。

## 目录结构

- `agents/`：可由 Cursor Task 调度的研发角色，每个角色一个 Markdown 文件。
- `hooks/`：后端与前端质量检查脚本。
- `hooks.json`：Cursor 生命周期 Hook 配置。
- `rules/`：角色协作和质量门禁规则。
- `TEAM.md`：团队编排、阶段入口和交接约定。

## 角色清单

| 花名 | 角色 | 文件 |
| --- | --- | --- |
| 北辰 | 产品经理 | `agents/beichen-product-manager.md` |
| 丹青 | UI 设计师 | `agents/danqing-ui-designer.md` |
| 流光 | 交互设计师 | `agents/liuguang-interaction-designer.md` |
| 穹顶 | 软件架构师 | `agents/qiongding-software-architect.md` |
| 玄武 | 后端开发工程师 | `agents/xuanwu-backend-engineer.md` |
| 织梦 | 前端开发工程师 | `agents/zhimeng-frontend-engineer.md` |
| 明镜 | 测试工程师 | `agents/mingjing-test-engineer.md` |
| 灵枢 | AI 应用工程师 | `agents/lingshu-ai-engineer.md` |
| 云舟 | DevOps/SRE 工程师 | `agents/yunzhou-devops-sre.md` |
| 镇岳 | 安全工程师 | `agents/zhenyue-security-engineer.md` |

## Hook 映射

| Codex 事件 | Cursor 事件 | 行为 |
| --- | --- | --- |
| `SessionStart` | `sessionStart` | 注入 `TEAM.md` 团队规则 |
| `Stop` | `stop` | 执行前后端质量门禁，失败时自动 follow-up |

## 使用原则

1. 先由北辰澄清目标、范围和验收标准，再进入设计和技术方案阶段。
2. 设计、架构和安全结论必须写入文档，不能只留在对话上下文中。
3. 开发角色先读取相关设计文档，再实现代码并完成自测。
4. 明镜给出独立测试结论，北辰负责产品验收，云舟负责发布与运行观察。
5. Hook 负责确定性检查；主观评审由对应 Agent 完成。
