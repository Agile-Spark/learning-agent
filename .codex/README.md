# LearningAgent Codex 研发团队

本目录维护 Codex 十角色团队、上下文预算、需求生命周期与质量门禁。Codex 只加载本目录规则；Cursor 使用自己的配置，共享文档模板按 docs/README.md 管理。

## 启用与使用

1. 在项目中启动当前版本 Codex，并信任项目配置。角色采用原生 `.codex/agents/*.toml` 自动发现，不需要旧式角色注册表。
2. 新建会话加载配置；CLI 用 `/hooks` 审查并信任 SessionStart / Stop。Hook 定义更改后需要重新信任。项目中的文件不会自动替你授予信任。
3. 输入“北辰，开始需求收集：……”；继续已有需求时提供 initiative 路径。主调度依据 STATUS 的子阶段/授权证据/获批修订，以及 IMPACT / HANDOFF 恢复阶段。
4. 收集结束和评审通过都由用户明确确认；团队不会把沉默当作许可。
5. 测试、发布、产品验收后，按三轨规则更新 baseline、DELIVERY 和 OPEN-ITEMS，再归档 release。

`config.toml` 启用 agents 和 hooks，将子代理并发上限设为 3（不含主会话）；十角色按需排队。模型和推理强度继承主会话，不绑定账号可能不可用的模型。

## 角色与编排

| 花名 | agent_type | 职责 |
| --- | --- | --- |
| 北辰 | beichen-product-manager | 需求收集、评审、范围和产品验收 |
| 流光 | liuguang-interaction-designer | 用户任务流、交互与状态 |
| 丹青 | danqing-ui-designer | 视觉规范、响应式和可访问性 |
| 穹顶 | qiongding-software-architect | 架构、契约、任务拆分 |
| 玄武 | xuanwu-backend-engineer | Python/FastAPI 后端 |
| 织梦 | zhimeng-frontend-engineer | React/Next.js 前端 |
| 灵枢 | lingshu-ai-engineer | Agent/LLM、评测与 AI 安全 |
| 明镜 | mingjing-test-engineer | 独立测试与质量结论 |
| 镇岳 | zhenyue-security-engineer | 安全评审与风险 |
| 云舟 | yunzhou-devops-sre | 部署、发布、回滚和运行观察 |

默认链路：北辰 → IMPACT 点名的流光/丹青 → 穹顶 → 玄武/织梦/灵枢 → 明镜/镇岳 → 云舟 → 北辰。
主会话按影响选档，再调用必要角色。阶段账本只有一个 writer，可明确委派北辰；交接完成后再换人，并行角色不覆盖彼此文件。

| 任务档位 | 最小流程 |
| --- | --- |
| 轻量：只读审查、明确恢复既有行为的小修复、文档配置维护 | 范围/所有权/验证清单 → 实施或审查 → 验证与简短交付；不强开 initiative、PRD 或 packet |
| 标准：新增或改变产品行为 | 北辰收集与双确认 → 按影响设计/架构 → 开发 → 独立验证与产品验收；无关产物 N/A＋理由 |
| 完整：高风险跨模块、安全、迁移等 | 对应风险评审、正式交接、专项验证与发布门禁；新需求保留双确认 |

修复遇到新增行为或高风险就升级；档位不能用于绕过风险评审。问题完整入账，对话只聚焦最多5项，按依赖阻塞任务而非按问题数量停工。

## 配置映射与加载

| Cursor | Codex |
| --- | --- |
| agents/*.md | agents/*.toml，name / description / developer_instructions |
| rules/*.mdc 的 alwaysApply / globs | 常驻仅根 AGENTS + TEAM + context-budget；其余按角色/阶段读取章节 |
| commands/beichen.md | skills/beichen/SKILL.md，通过“北辰，开始需求收集”触发 |
| skills/frontend-ui | skills/frontend-ui/SKILL.md，由 TEAM 和前端任务按需读取 |
| sessionStart | SessionStart，记录会话检查基线并提示入口，不重复注入 TEAM |
| stop 的 followup_message | Stop 只检查会话内变化范围；新失败用 decision=block / reason |

技能正文在 `.codex/skills/`。TEAM 提供自然语言入口；官方自动发现目录为 `.agents/skills/` 或已安装的用户技能。安装副本需另行同步，修改本项目源文件不会自动更新用户目录。Cursor 的 `/beichen` 不是 Codex 原生命令。

## 上下文与迭代

- 独立派发显式使用 `fork_turns="none"`；同版本、阶段、任务和实际批准范围内复用；正常代码、行号或指纹更新不重建，也不重新审批。此项是调度协议，不是 TOML 自动强制开关。
- 主会话阶段切换前保存短卡；用户选择新会话后按持久化证据恢复。继续原会话不会自动清空聊天历史。
- 常驻包 ≤6000 字符；Stage Packet ≤16000 字符、≤8 片段、每片段 ≤6000 字符；HANDOFF ≤40 行/2400 字符，IMPACT ≤80 行/6000 字符。
- 轻量与高频源码探索只需有界路径/片段清单；正式交接与长资料用 `packets/<task>.json`。批准资料默认 `source="approved"`＋整文件 `sha256`；工作代码 `source="working"`＋选定行的 `fragment_sha256`，保留原始换行计算 UTF-8 指纹。不得混用；工作文件其他行改变不使片段失效。
- 批准资料变化需要核对实际批准范围，不等于自动重问授权。获批 initiative 增量在批准范围内优先，未涉及部分遵守 baseline。
- STATUS 指定阶段唯一 writer，可委派北辰；未获委派角色回传差分。已决 ID、审批原话/证据、批准范围与修订保留，不能因换会话而丢失。
- 未实施方案保留 initiative，验收并实际生效后才更新现行 baseline；延期或取消保留决策历史。
- 预算检查不统计模型真实 token，也不拦截任意 shell 读取。累计输入估算、按阶段重建和重复读取约束仍由主调度执行。

## 质量门禁

- 运行环境：Git、Bash（Windows 使用 Git Bash）、Python 3（Windows 的 `py -3`）；业务检查另需 uv / Node / Yarn v4+ 和项目依赖。
- SessionStart 初始化按 session_id 隔离的工作区快照，既有脏文件不当成本轮修改；恢复与压缩不覆盖已有检查状态。
- Stop 比较内容变化，仅执行受影响的 backend/frontend/team 范围；纯需求讨论不跑业务全量检查。既有脏文件再次修改仍能触发。
- 缺失/损坏基线或 Git 错误须明确报告，不能把无法检测当作通过；自动检查不替代合并/发布完整门禁。
- 完整日志写入已忽略的 `.local/codex/`，回传有界摘要。未变化的失败不会重复触发检查，失败状态仍保留；新失败最多自动续跑一次。
- 开发自测使用 `python3 .codex/scripts/run_quality.py backend`（或 frontend/team）。成功且输入前后稳定的收据保存在 `.local/codex/`，Stop 可复用，避免重复执行同样的检查。
- 复用要求代码、相关门禁、工具/本地环境指纹相同且收据未过期（30分钟）；失败、过期、输入变化或无法确定一致性则重跑。状态只保存哈希，不保存环境变量明文。
- 明镜独立核查覆盖和证据，需要补测时补测；外部数据库/服务状态无法由本地指纹证明一致，相关环境变化后使用 `--force`。合并/发布必须用 `--force` 或直接运行无缓存全量门禁。
- 收据是开发去重记录，不是发布证据归档；清理日志目前不会使未过期收据失效。需要查看完整诊断而日志已清理时用 `--force` 重跑。
- `bash .codex/hooks/quality-gate.sh` 始终实际执行全量；参数 backend/frontend/team 指定范围。直接底层脚本不登记收据；Hook 未获信任时手动执行验证入口。
- 修改 Hook 后，需在新会话通过 `/hooks` 重新审查信任。Windows 入口仍需 Windows 实机验证。

## 验证与维护

```bash
python3 .codex/scripts/check_context.py --static
python3 .codex/scripts/check_context.py --packet docs/initiatives/<版本>/packets/<任务>.json
python3 .codex/scripts/check_context.py --handoff <短卡路径> --impact <影响简报路径>
python3 -m unittest discover -s .codex/tests -p 'test_*.py'
bash .codex/hooks/quality-gate.sh team
```

只有 `--packet ... --emit` 会输出片段正文；验证失败不会输出部分包。工作片段改变仅更新相应行段与指纹；批准资料变化才核对受影响批准范围。
本次验证及历史未通过项见 [VALIDATION.md](VALIDATION.md)。项目中的其他既有失败不会通过此次配置修复自动消除。

官方依据（2026-09-23 核对）：
- [Subagents](https://developers.openai.com/codex/subagents/)
- [Hooks](https://developers.openai.com/codex/hooks/)
- [Skills](https://developers.openai.com/codex/skills/)
