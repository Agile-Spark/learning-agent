# LearningAgent 文档

| 项目 | 内容 |
| --- | --- |
| 现行收口版本 | **MVP-5.5**（本地验证收口；**不**对外公开灰度；**不**宣称工程 `ready_to_ship` 或生产身份） |
| 交付结论 | [releases/MVP-5.5/DELIVERY.md](releases/MVP-5.5/DELIVERY.md) |
| 开放项 | [baseline/architecture/OPEN-ITEMS.md](baseline/architecture/OPEN-ITEMS.md) |

## 目录怎么用

| 目录 | 放什么 | 生命周期 |
| --- | --- | --- |
| [`baseline/`](baseline/) | 现行仍有效的产品 / 交互 / 架构 / 质量 / 运维 | 持续演进（只保留一份） |
| [`initiatives/`](initiatives/) | 待评审 / 进行中的需求版本 | 收口后迁入 releases 并清理 |
| [`releases/`](releases/) | 已完成版本冻结快照 + commit 指针 | **只增不改** |

版本命名：**MVP-x.y**。模板见 [`initiatives/_template/`](initiatives/_template/)。

## 快速入口

### baseline（现行）

- 产品：[产品设计 2.0](baseline/product/AI%20Learning%20Agent%20产品设计%202.0.md) · [MVP 拆解](baseline/product/AI%20Learning%20Agent%20MVP%20需求拆解与优先级.md) · [北辰决议 2026-09-16](baseline/product/北辰-产品待确认项决议-2026-09-16.md) · [MVP-5.1 决议纪要](baseline/product/北辰-MVP-5.1-产品决议纪要-2026-09-17.md) · [MVP-5.5 产品决议](baseline/product/北辰-MVP-5.5-产品决议.md)
- 交互：[架构 5.0](baseline/interaction/AI%20Learning%20Agent%20最终交互架构%205.0.md) · [视觉规范 DESIGN.md](baseline/interaction/DESIGN.md) · [原型说明](baseline/interaction/AI%20Learning%20Agent%20个人中心与二级课堂原型%205.0%20说明.md) · [RP HTML](baseline/interaction/rp/)
- 架构：[00](baseline/architecture/00-总体架构设计.md) → [01](baseline/architecture/01-Agent与学习状态架构.md) → [02](baseline/architecture/02-API事件与数据架构.md) → [06](baseline/architecture/06-前端架构.md)/[07](baseline/architecture/07-后端架构.md) → [03](baseline/architecture/03-安全隐私与沙箱架构.md)/[04](baseline/architecture/04-部署可靠性与测试设计.md) · [开放项](baseline/architecture/OPEN-ITEMS.md)
- 质量 / 运维：[契约测试](baseline/quality/T0.2-契约测试说明.md) · [可观测性](baseline/ops/T0.3-可观测性骨架.md)

### releases

- [MVP-5.5](releases/MVP-5.5/README.md)（现行收口 · 账号 / 流式 / 视觉）
- [MVP-5.4](releases/MVP-5.4/README.md)（诊断 / 课纲 / 真执行）
- [MVP-5.3](releases/MVP-5.3/README.md)（N-05～N-08）
- [MVP-5.2](releases/MVP-5.2/README.md)（N-01～N-04）
- [MVP-5.1](releases/MVP-5.1/README.md)
- [MVP-5.0](releases/MVP-5.0/README.md)

### initiatives

- 已收口指针：[MVP-5.5](initiatives/MVP-5.5/README.md) → [release](releases/MVP-5.5/README.md)
- 已收口指针：[MVP-5.4](initiatives/MVP-5.4/README.md) → [release](releases/MVP-5.4/README.md)
- 已收口指针：[MVP-5.3](initiatives/MVP-5.3/README.md) → [release](releases/MVP-5.3/README.md)
- 新开请复制 `_template/` → `initiatives/MVP-x.y/`（同时进行中建议 ≤ 2）

## 规则（防再乱）

团队强制约束见 **`.cursor/rules/docs-requirements-lifecycle.mdc`**（`alwaysApply`）与 `.cursor/TEAM.md`。

1. 过程件（单次规格 / 联评全文 / 勾选历史）**不进** `baseline/`。
2. `releases/` 冻结；勘误只加 `ERRATA.md`。
3. 同时进行中的 initiative 建议 ≤2。
4. 收口必写 `DELIVERY.md` + commit 指针 + 回写 `OPEN-ITEMS.md`。
