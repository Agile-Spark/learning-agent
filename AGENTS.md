# LearningAgent 研发团队

本项目使用 Cursor 研发团队配置，详见 `.cursor/README.md`。

## 默认研发链路

`北辰 → 流光/丹青 → 穹顶 → 玄武/织梦/灵枢 → 明镜/镇岳 → 云舟 → 北辰`

## 角色调用

通过 Task 工具调用 `.cursor/agents/` 下的角色 subagent：

| 花名 | 角色 | Subagent |
| --- | --- | --- |
| 北辰 | 产品经理 | `beichen-product-manager` |
| 丹青 | UI 设计师 | `danqing-ui-designer` |
| 流光 | 交互设计师 | `liuguang-interaction-designer` |
| 穹顶 | 软件架构师 | `qiongding-software-architect` |
| 玄武 | 后端开发工程师 | `xuanwu-backend-engineer` |
| 织梦 | 前端开发工程师 | `zhimeng-frontend-engineer` |
| 明镜 | 测试工程师 | `mingjing-test-engineer` |
| 灵枢 | AI 应用工程师 | `lingshu-ai-engineer` |
| 云舟 | DevOps/SRE 工程师 | `yunzhou-devops-sre` |
| 镇岳 | 安全工程师 | `zhenyue-security-engineer` |

## 自动化门禁

- **sessionStart**：注入 `.cursor/TEAM.md` 团队规则
- **stop**：执行 `.cursor/hooks/quality-gate.sh` 前后端质量检查；失败时自动 follow-up 要求修复

## 共同约束

- 使用中文输出项目文档和交接结论
- 不猜测缺失需求；将不确定项记录为待确认问题
- 不绕过质量 Hook，不提交真实密钥，不在日志中输出敏感数据
- 代码变更必须执行与影响范围匹配的验证，并在结果中报告未执行的检查
- **需求文档三轨**：`docs/baseline` · `docs/initiatives/MVP-x.y` · `docs/releases/MVP-x.y`（详见 `.cursor/rules/docs-requirements-lifecycle.mdc` 与 `docs/README.md`）
