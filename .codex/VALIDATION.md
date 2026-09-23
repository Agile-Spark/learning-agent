# Codex 团队配置验证记录

## 分级流程与验证去重优化（2026-09-23）

- 三档入口：轻量审查/既有行为修复/文档配置维护不强制 initiative、PRD 或 packet；普通新功能保留需求双确认并允许产物 N/A；高风险任务走完整相关评审。
- 获批 initiative 增量在批准范围内为实施优先依据，未涉及部分沿用 baseline；草案无此优先权，实际生效后才回写 baseline。
- 每阶段明确唯一 writer，可委派北辰，交接后再转移；完整问题账本不限 open 数量，对话聚焦最多5项，阻断按任务依赖判断。
- 正常源码更新不重建代理或撤销批准。正式 packet 区分 approved 整文件指纹与 working 片段指纹；已验证同文件其它行变化不会使工作片段失效，选中片段变化仍拒绝过期包。
- 开发验证入口 `python3 .codex/scripts/run_quality.py <backend|frontend|team>`，Stop 复用相同输入的30分钟内成功收据；失败、输入变化、过期、不稳定或无法证明环境一致时不复用。`--force` 强制执行。
- 验证：团队门禁49项测试通过；真实执行 `run_quality.py team --force` 返回0，随后调用已观察到成功收据复用。覆盖片段无关编辑、CRLF、过期/损坏收据、代码/工具/环境变化、检查中变化、强制运行、旧失败恢复以及 CLI 无递归。
- 常驻包4114/6000字符，模板预算通过；TOML/JSON、相对链接、Shell语法及本次影响文件 diff 空白检查通过。
- 本轮仅配置/治理脚本与模板变更；未运行业务全量测试、部署或 Windows 原生 Hook。收据不证明远端数据库/服务状态一致，独立复现及合并/发布需强制验证；日志清理暂不使收据失效。

以下为此前阶段的历史结果；冲突时以当前 TEAM 与规则为准。

## 上下文与迭代修复（2026-09-23）

- 常驻包由原七份入口文件 10615 字符缩减为根 AGENTS + TEAM + context-budget 共 3563 字符，减少约 66%；不含客户端系统注入、角色指令或业务包，不等于真实 token 用量。
- 独立子代理使用无历史派发；跨阶段/任务/获批修订重建，主会话由用户决定切换新会话，不能宣称自动清空历史。
- Stage Packet 校验文件指纹、路径边界、具体行段、重叠、单片段及总量；短卡同时限制行数、总字符和单行长度。全部片段验证成功后才允许输出。
- STATUS 保留审批证据与获批修订；主调度唯一写共享账本；已决问题不删除；只有验收并实际生效才更新现行 baseline。
- SessionStart 保存会话内容基线，Stop 只检查会话期间变化涉及的范围；既有脏文件未变化不触发，已有脏文件再次修改、重命名、删除和回退均检测。
- 新失败最多自动续跑一次；未变化失败保留而不重复检查。完整工具诊断写 `.local/codex`，模型只收摘要；缺失/损坏状态和 Git 失败不得宣称通过。
- 独立明镜复核发现的 blocker 丢弃规则冲突、阶段名映射、非法 stage 类型、错误输出边界均已修复并纳入回归。
- 本轮验证：`bash .codex/hooks/quality-gate.sh team` 退出 0，32 项回归测试通过；TOML/JSON 解析、相对链接、Shell 语法及定向 diff 检查通过。
- 本轮未修改业务实现，未重跑业务全量测试、构建或 E2E；此前业务失败见后文历史记录。Windows 原生 Hook 尚未实机验证；重启客户端后仍需 `/hooks` 信任。
- 限制：预算脚本不拦截任意 shell 读取，也不测量模型真实 context；同目录其他进程的修改也会被会话快照观察到，不能精确归属编辑者。未变化失败的环境修复后可手工重跑对应门禁。

## 初次迁移记录（历史）

日期：2026-09-23；验证客户端：codex-cli 0.155.0-alpha.16.3。

## 已通过

- 十个原生角色 TOML 与项目 config.toml 解析；角色 name 与文件名一致。
- hooks.json 解析、Shell 语法与 Markdown 相对链接检查。
- `python3 .codex/tests/test_hooks.py`：9 项通过，覆盖成功、失败续跑、防循环、缺执行器/超时、子目录定位、错误锁文件、旧 Yarn 与失败传播。
- 两个技能通过 skill-creator 的 quick_validate.py（使用已有 backend/.venv 的 Python 环境）。
- 穹顶独立复核：角色职责、双用户门禁、Stage Packet、问题预算、HANDOFF 和文档三轨均保留；发现的相对链接错误已修正并验证。
- 真实后端 Ruff、两项 import-linter 契约通过；pytest：432 passed、35 skipped。
- 真实前端 lint：0 error、36 warnings；typecheck 通过；16 个测试文件、93 项测试通过。
- `git diff --check -- .codex AGENTS.md` 通过。

## 未通过或尚未验证

- 全量 `bash .codex/hooks/quality-gate.sh` 返回失败：既有 `backend/tests/test_classroom_fz05_uat_p.py:54` 的 mypy 参数类型不匹配；该文件未由本次迁移修改。
- 前端 build 的 Turbopack 端口绑定被环境禁止；已请求提权重跑，仍返回 Operation not permitted，不能声称构建通过。
- 初次后端检查被 uv 缓存权限阻止；提权重跑后取得上述真实结果。
- 35 项后端测试由项目测试条件跳过；未单独启动 E2E 服务执行浏览器验收。
- Windows PowerShell / Git Bash Hook 入口已配置，但当前实际执行宿主为 macOS，未进行 Windows 实机验证。
- 尚未在重启后的客户端实测新 Hook 的信任与生命周期触发；用户需通过 `/hooks` 审查信任。直接脚本回归不等价于客户端事件已启用。
- `.agents/skills` 写入在申请提权后仍失败，未注册自动技能发现；通过 TEAM 中的自然语言入口和 `.codex/skills` 路径加载。

## 使用验收

新会话输入“北辰，开始需求收集：……”应仅进入收集，未明确结束收集不得进评审；评审后还需用户明确通过。
继续已有 initiative 时提供路径，应从 STATUS / IMPACT / HANDOFF 恢复，按影响裁剪角色，保留既有确认。
以上交互场景已写入角色和团队约定，本次未启动新的业务 initiative 来伪造用户确认或产品验收。
