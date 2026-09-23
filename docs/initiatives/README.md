# initiatives · 待评审 / 进行中

正式迭代复制 [`_template/`](_template/) 为 `MVP-x.y/`（或用户指定版本名），维护 `STATUS.md`，并**先写** `IMPACT.md` + `OPEN-QUESTIONS.md`（交接用 `HANDOFF.md`）。轻量维护按 `.codex/TEAM.md` 执行，无需新建 initiative。上下文预算见 `.codex/rules/context-budget.md`。

收口后迁入 `releases/<ver>/`，并清理本目录下对应文件夹（可留 stub）。

## 当前

| 版本 | 状态 | 入口 |
| --- | --- | --- |
| **RELEASE-1.0** | `in_progress`（需求评审已终签；阶段 ① 技术设计；≠ 编码准入） | [RELEASE-1.0](RELEASE-1.0/) · [STATUS](RELEASE-1.0/STATUS.md) |
| MVP-5.6（归档指针） | 已迁正式目录 RELEASE-1.0 | [README stub](MVP-5.6/README.md) → [RELEASE-1.0](RELEASE-1.0/) |
| **MVP-5.5（指针）** | `shipped`（本地验证收口） | [README stub](MVP-5.5/README.md) → [release](../releases/MVP-5.5/README.md) |
| **MVP-5.4（指针）** | `shipped`（本地验证补齐） | [README stub](MVP-5.4/README.md) → [release](../releases/MVP-5.4/README.md) |
| **MVP-5.3（指针）** | `shipped`（本地验证补齐） | [README stub](MVP-5.3/README.md) → [release](../releases/MVP-5.3/README.md) |
| MVP-5.2（指针） | `shipped`（本地有条件） | [README stub](MVP-5.2/README.md) → [release](../releases/MVP-5.2/README.md) |
| MVP-5.1（指针） | `shipped`（本地有条件） | [README stub](MVP-5.1/README.md) → [release](../releases/MVP-5.1/README.md) |

同时进行中的 initiative 建议 ≤ 2。新开下一版由北辰复制 `_template/`。

> **命名说明：** 惯例为 `MVP-x.y`；`RELEASE-1.0` 为用户对本轮正式目录的显式指定（见该 initiative README）。
