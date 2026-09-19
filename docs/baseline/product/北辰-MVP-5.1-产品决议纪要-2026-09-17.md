# 北辰 · MVP-5.1 产品决议纪要

| 项目 | 内容 |
| --- | --- |
| 文档版本 | 1.1 |
| 文档状态 | **已拍板；本版已收口归档** |
| 作者 | 北辰（产品经理） |
| 日期 | 2026-09-17 |
| 开发准入 | **2026-09-17** |
| 收口 | **2026-09-17** → [releases/MVP-5.1/DELIVERY.md](../../releases/MVP-5.1/DELIVERY.md)（本地有条件；**不**对外发布） |
| 详细需求 | [releases/MVP-5.1/product/…](../../releases/MVP-5.1/product/北辰-MVP-5.1-系统可运行与去Mock需求.md) |
| 任务拆分 | [releases/MVP-5.1/specs/06](../../releases/MVP-5.1/specs/06-任务拆分与验收.md) |

> 本纪要为 baseline **已决议范围摘要**（最小回写）。过程规格、联评全文在 `releases/MVP-5.1/`，勿整包拷贝进 baseline。

---

## 1. 目标

在 **本地 + docker-compose** 路径上将学习主路径跑通：接通真实 Postgres / Redis；本地默认真实 LLM（env）；补齐邮箱密码注册登录；前端 next-intl 中/英（默认中文）与 TanStack Query 规范。  
**不做**公开灰度、生产 IdP、T9.3 UAT。

---

## 2. 已拍板范围（摘要）

| 域 | 决议 |
| --- | --- |
| 完整运行 | 仅本地 + Compose；CI 可用 Fake |
| 注册登录 | 仅邮箱 + 密码；无 OAuth / OTP / 强制邮箱验证 |
| 会话 | HttpOnly Cookie + CSRF；无前端 JWT |
| `dev/login` | **废弃**；全环境删除或 404/410；本地亦走正式注册/登录 |
| LLM | 画像 Chat + 课堂教学决策/回复本地默认真实；Judge 不强制同批；CI Fake |
| 持久化 | 用户 → PG、会话 → Redis 必迁；其余「最小集合」见 release specs/02 |
| 沙箱 | 本轮保持 mock。MVP-5.4 已决议本版改为真执行，见 [北辰-MVP-5.4-产品决议.md](北辰-MVP-5.4-产品决议.md) |
| i18n | zh / en；默认中文；可切换 |
| 前端请求 | 业务 REST 统一 TanStack Query |

---

## 3. 明确不做（本版）

公开灰度 / 生产 IdP、OAuth/OTP/找回密码、前端 JWT、Judge 强制切真、真沙箱、全量浏览器 E2E 作为唯一门禁、新教学能力（语音/积分支付/自动跳过等，沿用 5.0）。

---

## 4. 安全与准入

- 镇岳对邮箱密码 + Cookie 会话方案：**有条件接受**（须满足密码哈希、限流、CSRF、会话吊销、Redis 诚实接线等；详见 release reviews）。
- **不等于**生产认证就绪或公开灰度签字。

---

## 5. 实现波次（引用）

见 [06 §3](../../releases/MVP-5.1/specs/06-任务拆分与验收.md)：

| 波次 | 要点 |
| --- | --- |
| W1 | DB/Redis 骨架与 ready；next-intl 骨架；真实 LLM Gateway 骨架 |
| W2 | Auth register/login + 废弃 dev/login；最小集合迁库；登录注册页；Query 清扫 |
| W3 | 画像+课堂装配切真；文案迁移；明镜用例与收口 |

主责：**玄武 + 织梦** 并行；云舟 / 灵枢配合；明镜跟进。

---

## 6. 收口与指针

| 类型 | 路径 |
| --- | --- |
| 交付结论 | [MVP-5.1 DELIVERY](../../releases/MVP-5.1/DELIVERY.md) |
| Release 索引 | [MVP-5.1 README](../../releases/MVP-5.1/README.md) |
| 产品全文 | [产品需求](../../releases/MVP-5.1/product/北辰-MVP-5.1-系统可运行与去Mock需求.md) |
| 开放项 | [OPEN-ITEMS.md](../architecture/OPEN-ITEMS.md) |
| 上一版交付 | [MVP-5.0 DELIVERY](../../releases/MVP-5.0/DELIVERY.md) |
| 下轮 backlog | ~~N-01 / N-02~~ → **已由 [MVP-5.2](../../releases/MVP-5.2/DELIVERY.md) 关闭（2026-09-18）**；现行开放项见 [OPEN-ITEMS](../architecture/OPEN-ITEMS.md) |
