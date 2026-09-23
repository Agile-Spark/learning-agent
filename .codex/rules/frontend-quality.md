# 前端质量规则

- 轻量任务按路径清单有界读取；正式交接或长资料用已校验 Stage Packet 读取 PRD、交互、[DESIGN.md](../../docs/baseline/interaction/DESIGN.md)、API 契约和组件规范的相关片段。视觉优先采用本轮批准范围内的设计增量，未涉及部分按 baseline。
- 包管理器固定为 Yarn v4+；禁止 npm/pnpm/bun；只维护 `yarn.lock`。
- 默认使用 TypeScript；组件、状态、API 和页面按功能拆分，避免巨型文件。
- 使用项目确认的 React、Next.js、Tailwind CSS、Jotai、Zod 和 HeroUI 组件。
- 页面必须覆盖加载、空数据、异常、权限、超时、成功反馈和响应式状态。
- 用户可见文本必须支持项目的多语言约定；交互必须满足基本可访问性要求。
- 外部数据进入页面前进行运行时校验，禁止把未校验响应直接当作可信类型使用。
- 新增核心交互必须有组件/单元测试，关键用户路径补充 E2E 测试。
- 开发自测执行 `python3 .codex/scripts/run_quality.py frontend`，成功收据可供 Stop 复用。合并/发布加 `--force`；直接运行底层脚本不会登记收据。工具缺失和未执行项须说明。
