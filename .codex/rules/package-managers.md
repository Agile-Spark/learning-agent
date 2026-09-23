# 包管理器约束

## 前端（`frontend/`）

- 唯一包管理器：Yarn，版本必须为 **v4 及以上**（Yarn Berry）。
- 禁止使用 npm、pnpm、bun 安装依赖或生成锁文件。
- 依赖变更使用 `yarn add` / `yarn remove` / `yarn up`；安装与脚本使用 `yarn` / `yarn <script>`。
- 锁文件只维护 `yarn.lock`；禁止提交或新增 `package-lock.json`、`pnpm-lock.yaml`、`bun.lockb`。
- 建议在 `frontend/package.json` 声明 `"packageManager": "yarn@4.x.x"`，并用 Corepack 启用对应版本。
- 质量检查与交接命令统一写 `yarn ...`，不要写 `npm run ...`。

## 后端（`backend/` 及 Python 工程）

- 唯一包管理器 / 运行入口：uv。
- 禁止以 pip、poetry、pdm、conda 作为项目主流程安装依赖（临时排查除外，且不得写入仓库锁文件约定）。
- 依赖变更使用 `uv add` / `uv remove` / `uv sync`；运行工具与测试使用 `uv run ...`。
- 锁文件只维护 `uv.lock`；禁止把 `Pipfile.lock`、`poetry.lock` 等作为主锁文件引入。
- 质量检查与交接命令统一写 `uv run ...` / `uv sync`，不要写裸 `pip install` 或全局 `pytest`/`ruff` 作为规范路径。
