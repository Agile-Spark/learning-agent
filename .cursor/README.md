# LearningAgent Cursor 研发团队

本目录是当前项目的 Cursor 研发团队配置，由 `.codex` 迁移而来，功能保持一致。

## 目录结构

- `agents/`：可由 Cursor Task 调度的研发角色，每个角色一个 Markdown 文件。
- `commands/`：斜杠命令（Agent 输入 `/` 选用）；见下方「斜杠命令」。
- `hooks/`：后端与前端质量检查脚本。
- `hooks.json`：Cursor 生命周期 Hook 配置。
- `rules/`：角色协作、质量门禁与**需求文档生命周期**规则。
- `TEAM.md`：团队编排、阶段入口、交接约定与文档三轨摘要。

## 规则清单

| 文件 | 作用 | 生效 |
| --- | --- | --- |
| `rules/team-orchestration.mdc` | 研发链路与角色调度 | always |
| `rules/delivery-gates.mdc` | 开发/合并/发布门禁与交接格式 | always |
| `rules/docs-requirements-lifecycle.mdc` | 需求文档 baseline / initiatives / releases | always |
| `rules/package-managers.mdc` | Yarn4 / uv 包管理约束 | always |
| `rules/frontend-quality.mdc` | 前端质量约定 | 按 glob |
| `rules/design-system.mdc` | 视觉规范，指向 `docs/baseline/interaction/DESIGN.md` | 按 glob |
| `rules/backend-quality.mdc` | 后端质量约定 | 按 glob |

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

## 斜杠命令

| 命令 | 文件 | 作用 |
| --- | --- | --- |
| `/beichen` | `commands/beichen.md` | 唤起北辰进入**需求采集**（反复沟通至用户明确结束；不自动进评审/开发） |

在 Agent 对话框输入 `/` 即可选用。命令后可跟一句话作为需求起点，例如：`/beichen 下轮做课堂 reply 上下文`。

## Hook 映射

| Codex 事件 | Cursor 事件 | 行为 |
| --- | --- | --- |
| `SessionStart` | `sessionStart` | 注入 `TEAM.md` 团队规则 |
| `Stop` | `stop` | 执行前后端质量门禁，失败时自动 follow-up |

## 使用原则

1. 北辰做需求收集时须与用户反复沟通，**仅当用户明确结束收集**后进入评审；评审汇总后须再问用户意见，有意见则重评，**仅当用户明确通过**后进入设计/技术方案（见 `agents/beichen-product-manager.md`）。
2. 新需求按 `docs/initiatives/MVP-x.y/` 开目录（见 `rules/docs-requirements-lifecycle.mdc`）。
3. 设计、架构和安全结论必须写入文档（baseline 或当前 initiative），不能只留在对话上下文中。
4. 开发角色先读取 `docs/baseline/` 与当前 initiative，再实现代码并完成自测。
5. 明镜给出独立测试结论，北辰负责产品验收与 `DELIVERY.md` 收口，云舟负责发布与运行观察。
6. Hook 负责确定性检查；主观评审由对应 Agent 完成。
7. 版本收口后过程件迁入 `docs/releases/MVP-x.y/`，开放项回写 `docs/baseline/architecture/OPEN-ITEMS.md`。
