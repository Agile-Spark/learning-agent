# 团队编排规则

## 默认研发链路

`北辰 → 流光/丹青 → 穹顶 → 玄武/织梦/灵枢 → 明镜/镇岳 → 云舟 → 北辰`

## 阶段调度

- 需求阶段：调用 `beichen-product-manager`，必要时并行调用 `liuguang-interaction-designer` 和 `danqing-ui-designer`。
- 技术设计阶段：调用 `qiongding-software-architect`，涉及 Agent、部署或安全时同时调用 `lingshu-ai-engineer`、`yunzhou-devops-sre`、`zhenyue-security-engineer`。
- 后端实现阶段：调用 `xuanwu-backend-engineer`，完成后调用 `mingjing-test-engineer`。
- 前端实现阶段：调用 `zhimeng-frontend-engineer`，完成后调用 `mingjing-test-engineer`。
- 发布阶段：调用 `mingjing-test-engineer`、`zhenyue-security-engineer` 和 `yunzhou-devops-sre`，最后由 `beichen-product-manager` 验收。

## 交接要求

每次交接必须说明：完成内容、变更文件、验证结果、遗留风险、下一角色和下一步动作。任何角色发现需求、架构或安全决策变化，都必须暂停实现并更新对应文档。

## 共同约束

- 使用中文输出项目文档和交接结论。
- 不猜测缺失需求；将不确定项记录为待确认问题。
- 不绕过质量 Hook，不提交真实密钥，不在日志中输出敏感数据。
- 代码变更必须执行与影响范围匹配的验证，并在结果中报告未执行的检查。

## 需求与文档管理

双轨规范（**团队必须遵守**）：

- 规则全文：`.cursor/rules/docs-requirements-lifecycle.mdc`
- 目录入口：`docs/README.md`
- 结构：`baseline/`（现行）· `initiatives/MVP-x.y/`（待评审/进行中）· `releases/MVP-x.y/`（已完成冻结）
- 版本命名：`MVP-x.y`；过程件不进 baseline；release 写 commit 指针；开放项只维护 `docs/baseline/architecture/OPEN-ITEMS.md`
- 新开需求：复制 `docs/initiatives/_template/`；收口必写 `DELIVERY.md` 并迁入 `releases/`
