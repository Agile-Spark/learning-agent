# 本轮 MVP-5.1 交付说明

| 项目 | 内容 |
| --- | --- |
| 文档状态 | **本轮需求结束的唯一产品入口** |
| 日期 | 2026-09-17 |
| 代码指针 | `e5c0d862f8fc61d79485186be5fa8613fd0e64ee`（见 [README](./README.md)） |
| 产品 UAT | [北辰 T-PM-2 本地 UAT](reviews/北辰-MVP-5.1-T-PM-2-本地UAT意见.md)：**通过（有条件）** |
| 质量输入 | [明镜 W3 v0.4](reviews/明镜-MVP-5.1-W3-收口验证.md)；[明镜 W2 v0.3](reviews/明镜-MVP-5.1-W2-Auth-i18n-ready验证.md) |
| 产品对照 | [系统可运行与去 Mock 需求](product/北辰-MVP-5.1-系统可运行与去Mock需求.md)；[baseline 决议纪要](../../baseline/product/北辰-MVP-5.1-产品决议纪要-2026-09-17.md) |

---

## 本轮结论

**本地 + docker-compose 主路径工程交付有条件就绪；本地 UAT 通过（有条件）。**

- **本版不做对外发布 / 公开灰度**，不宣称生产认证就绪，**不**升 `ready_to_ship`。
- 归档状态为 **`shipped`（本地有条件收口）**：过程件已迁入本目录并清理 initiative，口径与 UAT / 明镜一致。
- 下轮明确 backlog：**N-01**（课堂 reply 上下文）、**N-02**（画像「确认保存整份画像」）——见 [OPEN-ITEMS](../../baseline/architecture/OPEN-ITEMS.md)。

过程规格与评审细节见 [本版 README](./README.md)；本文不展开实现细节。

---

## 已实现功能（本地狗粮口径 · 有条件采信）

按产品目标列出。下列均为**本地 / Compose / 内部狗粮**语境；标注诚实边界，**不等于**可对外发布。

| 路径 / 域 | 已交付 | 诚实边界 |
| --- | --- | --- |
| 完整运行 · ready | Compose Path B：Postgres / Redis / API；`/health/ready` 诚实报告 `database=ok`、`redis=ok`、`session_backend=redis`（非 skipped） | Path B **无 web 容器**；前端页未 Compose 冒烟 |
| 注册登录 | 邮箱 + 密码注册 / 登录 / `/me`；HttpOnly Cookie + CSRF；**`dev/login` → 410**；前端正式登录/注册页与门禁 | **登出→401（C-07）、API 重启再登录（C-10）未冒烟**；无 OAuth/OTP（本版不做） |
| 会话 | 默认 Redis 会话权威 | 多实例生产级会话策略未宣称 |
| 持久化最小集合 | 用户 → PG；会话 → Redis；画像 / 目标 / 课堂线程与事件等最小集合按 specs/02 推进 | **掌握 / 练习 / 项目 / 徽章等明确延后**，仍可能进程内 |
| LLM | 本地默认真实适配路径；`live` **缺钥**可诊断 `MODEL_CONFIG_MISSING`，不静默 Fake；**CI 用 Fake** | UAT / 明镜正式结论：**真钥 DF-01..04 未执行**（见下方「本地狗粮补记」） |
| 画像 / 课堂装配 | 画像 Chat + 课堂教学决策/回复可走真实 Gateway（非运行时 mock 默认） | Judge **不强制**同批真；沙箱 **保持 mock** |
| Dial / decision | schema 安全 coercion + prompt 示例纠偏（畸形 dial 等） | **不等于** N-01（reply 仍缺用户消息 / 近期 turns） |
| i18n | next-intl 中 / 英；默认中文；可切换；messages 对等抽检 | **浏览器 en 巡检未做**；无产品级 E2E |
| TanStack Query | 业务 REST 统一 Query；SSE 例外集中 | 采信实现与明镜抽检；未重做全量代码审计 |
| 质量门禁 | backend / frontend quality hooks 绿（明镜既有：pytest ~258；前端 54） | 收口前双端 hook 再跑（W3-H-03）曾标待执行 |
| 工程债关闭（本版） | 明镜 W2：**D-01 / D-02 / D-03 / D-06 关闭** | **D-04**（AC-06 会话固定自动化）、**D-05**（next-intl deprecated warnings）仍开 |

---

## 未实现 / 有条件缺口 / 明确不做

### 有条件缺口（不挡「本地有条件收口」；挡对外发布与 `ready_to_ship`）

| 项 | 说明 |
| --- | --- |
| 真钥 LLM 狗粮 DF-01..04 | UAT / 明镜正式记录为 **未执行**；无付费密钥写入仓库或文档 |
| Compose web / 浏览器页 | 无 compose web 服务；前端联调 / en 巡检未做 |
| 浏览器主路径 E2E | 无产品级套件（本版非唯一门禁） |
| 登出 / 重启再登录冒烟 | C-07 / C-10 未跑 |
| 掌握 / 练习等全量 PG | specs/02 明确延后 |
| AC-06 等安全自动化 | D-04 等仍开 |
| 契约 IDOR / CI 远程实跑 / 镜像扫描 | 未纳入本轮必关（沿用 5.0 跟踪） |

### 产品范围：本版明确不做

| 项 | 说明 |
| --- | --- |
| 对外公开灰度 / 「可发布」宣传 | **本版明确不做** |
| 生产 IdP（OIDC+PKCE+MFA） | 邮箱密码 ≠ 生产认证就绪 |
| OAuth / OTP / 找回密码 / 前端 JWT | 不做 |
| Judge 强制切真；真沙箱 | 不做；沙箱保持 mock |
| T9.3 UAT / 新教学能力（语音、积分支付、自动跳过等） | 沿用 5.0：不做或不重启 |

### 下轮 backlog（明确不进本版已实现）

| ID | 一句话 | 去向 |
| --- | --- | --- |
| **N-01** | 课堂 `teaching_reply` 须含当前用户消息与近期 turns，避免无历史复读 | [OPEN-ITEMS 下轮 backlog](../../baseline/architecture/OPEN-ITEMS.md) |
| **N-02** | 画像增加「确认保存整份画像」：用户确认后落权威 profile | 同上 |

---

## 本地狗粮补记（UAT 之后 · 诚实）

| 项 | 说明 |
| --- | --- |
| UAT 原文 | 北辰 T-PM-2：**真钥 DF-01..04 未执行**；缺钥 DF-05 通过。正式产品结论仍按 **有条件**。 |
| 收口时工作区痕迹 | 会话中后续曾处理 **DeepSeek / dial** 等工程问题；真钥路径**可能**存在开发者本地验证痕迹。 |
| 产品口径 | **不**据此回写 UAT 为「真钥全绿」，**不**升 `ready_to_ship` / 对外发布。补强真钥狗粮若需要，应在下轮或勘误中由明镜/玄武正式留痕。 |

---

## 其它文档

| 类型 | 路径 |
| --- | --- |
| 本版过程件索引 | [README](./README.md) |
| 开放项（现行唯一表） | [OPEN-ITEMS](../../baseline/architecture/OPEN-ITEMS.md) |
| 上一版交付 | [MVP-5.0 DELIVERY](../MVP-5.0/DELIVERY.md) |
| 文档总导航 | [docs/README](../../README.md) |
