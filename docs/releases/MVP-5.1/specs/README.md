# MVP-5.1 · 技术规格索引（穹顶）

| 项目 | 内容 |
| --- | --- |
| 状态 | `in_review`（技术设计已产出；并行角色规格已交叉引用） |
| 作者 | 穹顶（索引） |
| 日期 | 2026-09-17 |
| 产品权威 | [北辰-MVP-5.1 需求](../product/北辰-MVP-5.1-系统可运行与去Mock需求.md) |

## 穹顶主写

| 文档 | 主题 |
| --- | --- |
| [00-总体方案与边界](./00-总体方案与边界.md) | 目标、In/Out、拓扑、推荐默认、待合入 baseline |
| [01-Auth注册登录与会话](./01-Auth注册登录与会话.md) | 邮箱密码、Cookie/CSRF、用户表；**废弃** `dev/login` |
| [02-持久化最小集合与DB-Redis](./02-持久化最小集合与DB-Redis.md) | **Q8 最小集合**、接线、health、瞬时失败策略 |
| [03-LLM真实适配与Fake开关](./03-LLM真实适配与Fake开关.md) | 架构边界；细节对齐灵枢（`live`/`fake`） |
| [04-前端TanStack-Query与next-intl](./04-前端TanStack-Query与next-intl.md) | Query 迁移、i18n；交互对齐流光 |
| [05-API契约增量](./05-API契约增量.md) | 注册/登录/错误码/OpenAPI 增量 |
| [06-任务拆分与验收](./06-任务拆分与验收.md) | 任务、依赖、负责人、验收挂钩 |
| [ADR-011～014](./ADR-011至014-MVP-5.1增量.md) | 本轮 ADR 增量（过程件；待合入 baseline） |
| [待确认问题清单](./待确认问题清单.md) | 残余待确认（部分已被并行角色关闭） |

## 并行角色规格 / 评审（须一并阅读）

| 文档 | 角色 |
| --- | --- |
| [镇岳-Auth控制要求](./镇岳-Auth控制要求.md) | 镇岳 · MUST/SHOULD |
| [reviews/镇岳-注册登录会话威胁模型](../reviews/镇岳-注册登录会话威胁模型.md) | 镇岳 · 威胁模型（有条件接受） |
| [reviews/明镜-MVP-5.1-W2-Auth-i18n-ready验证](../reviews/明镜-MVP-5.1-W2-Auth-i18n-ready验证.md) | 明镜 · W2 **通过（有条件）**；完整 backend-quality hook✓；非整版发布 |
| [reviews/明镜-MVP-5.1-W3-收口验证](../reviews/明镜-MVP-5.1-W3-收口验证.md) | 明镜 · W3 **通过（有条件）** v0.4；可交北辰 T-PM-2；非整版 shipped |
| [灵枢-真实LLM接入与Mock退役](./灵枢-MVP-5.1-真实LLM接入与Mock退役规格.md) | 灵枢 · env/退役清单权威 |
| [灵枢-T-AI-1 Gateway骨架与DI接线](./灵枢-T-AI-1-Gateway骨架与DI接线.md) | 灵枢 · 适配器落地 + 玄武接线 |
| [玄武-MVP-5.1-W3-真LLM狗粮步骤](./玄武-MVP-5.1-W3-真LLM狗粮步骤.md) | 玄武 · 缺钥自动化 + 有 key 人工 DF-01..05 |
| [云舟-本地Compose与CI差异](./云舟-本地Compose-PG-Redis与CI差异.md) | 云舟 · Compose/ready/CI |
| [云舟-MVP-5.1-W3-Compose冒烟runbook](./云舟-MVP-5.1-W3-Compose冒烟runbook.md) | 云舟 · W3 Compose 冒烟（Path B 通过 + Path A 替代） |
| [design/流光-登录注册与语言切换](../design/流光-MVP-5.1-登录注册与语言切换交互.md) | 流光 · 交互 |

## 阅读顺序

产品需求 → **00** → **02** / **01**（+镇岳） / **03**（+灵枢） → **04**（+流光） → **05** → **06** → ADR / 待确认 → 云舟。
