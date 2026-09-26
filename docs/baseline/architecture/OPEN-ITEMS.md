# 开放项清单（baseline）

| 项目 | 内容 |
| --- | --- |
| 现行收口版本 | **MVP-5.5**（本地验证收口；**不**对外公开灰度；**不**宣称工程 `ready_to_ship` 或生产身份） |
| RELEASE-1.0 归档 | `accepted`；本地 dev 已验收，本次不发布；[DELIVERY](../../releases/RELEASE-1.0/DELIVERY.md) · [STATUS](../../releases/RELEASE-1.0/STATUS.md) |
| 交付结论（5.5） | [DELIVERY](../../releases/MVP-5.5/DELIVERY.md) |
| 交付结论（5.4） | [DELIVERY](../../releases/MVP-5.4/DELIVERY.md) |
| 交付结论（5.3） | [DELIVERY](../../releases/MVP-5.3/DELIVERY.md) |
| 交付结论（5.2） | [DELIVERY](../../releases/MVP-5.2/DELIVERY.md) |
| 交付结论（5.1） | [DELIVERY](../../releases/MVP-5.1/DELIVERY.md) |
| 交付结论（5.0） | [DELIVERY](../../releases/MVP-5.0/DELIVERY.md) |
| 权威过程表（5.0） | [05 全量（冻结）](../../releases/MVP-5.0/specs/05-ADR任务拆分风险与验收.md) |
| 5.5 过程规格 | [releases/MVP-5.5/specs](../../releases/MVP-5.5/specs/) |
| 5.4 过程规格 | [releases/MVP-5.4/specs](../../releases/MVP-5.4/specs/) |
| 5.3 过程规格 | [releases/MVP-5.3/specs](../../releases/MVP-5.3/specs/) |
| 5.2 过程规格 | [releases/MVP-5.2/specs](../../releases/MVP-5.2/specs/) |
| 5.1 过程规格 | [releases/MVP-5.1/specs](../../releases/MVP-5.1/specs/) |

> 规则：新开放项写入本表；已关闭项从本表删除并在对应 `releases/<ver>/` 留痕。不在此堆过程勾选历史。

---

## 本版明确不做（产品范围 · 沿用 5.0 / 5.1 / 5.2 / 5.3）

| 项 | 说明 |
| --- | --- |
| T9.3 UAT | 暂停 |
| 对外公开灰度 / 「可发布」宣传 | 不做 |
| 语音课堂回合 | P0 不做 |
| 已会节点自动跳过 | OFF |
| 积分支付/兑换/改路径 | 纯展示 |
| 生产 IdP / OAuth / OTP | 邮箱密码本地狗粮 ≠ 生产就绪。MVP-5.5 本地登录决议见 [北辰-MVP-5.5-产品决议](../product/北辰-MVP-5.5-产品决议.md)，**不等于**生产身份，本行不关 |
| 多设备课堂同步 | 5.2 H3-c 明确不做 |
| 掌握度条 / Me 进度模块 / 跨目标仪表盘 | 5.2 N-04 明确不做 |

---

## 工程债（跟踪）

| 项 | 说明 | 状态 |
| --- | --- | --- |
| 浏览器主路径 E2E | 本地套件已入库 | **已关闭（5.3 N-06）**：`yarn test:e2e:product`；**不进 CI**（CI 远程实跑行仍开） |
| 进程内 Store → 多实例权威 | Session/Goal/Job/Project 等 | **部分关闭**：用户 → PG、会话 → Redis、最小集合（画像/目标/课堂等）已按 5.1+5.2 推进。掌握/练习/项目/徽章/证据/导出删除及文件/后台任务 **已关闭（5.4）**，见 [DELIVERY](../../releases/MVP-5.4/DELIVERY.md)。复习队列不在该版 |
| 契约 IDOR 套件 | 仍有 skip | **仍开** |
| CI 远程实跑 / 镜像扫描 | 待启用 | **仍开**；CI Fake LLM 为正式策略 |
| 前端缺口 | 权威掌握文案全面消费等 | **部分推进**：英文 i18n + Query 规范已交付（有条件）；掌握文案全面消费可能残留 |
| 本地仅有 `dev/login` | 5.0 诚实边界 | **已关闭（5.1）** |
| DB 未接线 / Fake LLM 默认 | 5.0 诚实边界 | **部分关闭（5.1/5.2/5.3）**：本地真实 PG/Redis；画像+课堂可走真 LLM；缺钥可诊断；CI/UAT 可 Fake。**真钥产品狗粮已签字（5.3 N-05）**，不等于工程 `ready_to_ship`；拔钥 503 未抽检 |
| AC-06 会话固定自动化等 | 明镜 D-04 | **仍开** |
| next-intl deprecated warnings | 明镜 D-05 | **仍开**（信息） |

---

## 已关闭 · 留痕（MVP-5.4 · 2026-09-19）

本版落库项已从「进行中」删除。关闭结论见 [releases/MVP-5.4/DELIVERY.md](../../releases/MVP-5.4/DELIVERY.md)。

| 项 | 一句话 | 关闭说明 |
| --- | --- | --- |
| 掌握 / 练习 / 项目 / 徽章 / 证据 / 导出删除及文件 / 后台任务 | 重启后属主仍能读到 | 明镜用临时 sqlite 清空内存后读回，并按属主删除。不是 Postgres 进程重启。不承诺备份已清空 |
| D-54-1 | 缺内存上限或非 root 不得记通过 | 已知上限钉在 `base` 模板 512 MiB，用户为 `user`。缺了则为未知 |

---

## 已关闭 · 留痕（MVP-5.3 · 2026-09-18）

原「验证缺口 N-05～N-08」表已从本文件删除。关闭结论见 [releases/MVP-5.3/DELIVERY.md](../../releases/MVP-5.3/DELIVERY.md)。

| ID | 一句话 | 关闭说明 |
| --- | --- | --- |
| **N-05** | 真钥 LLM 正式狗粮签字 | 产品狗粮简表已签；明镜无钥复核 Pass。**不是**工程 `ready_to_ship` |
| **N-06** | 产品级浏览器 E2E 本地门禁 | `yarn test:e2e:product` 已入库并跑通；**不进 CI** |
| **N-07** | B4 正式构建无调试面板 | 正式包 DOM 无 B4；DEV 仍可见 |
| **N-08** | 恢复三态验收 | restoring / restore_failed / 真·空可区分；成功重进不回退 |

---

## 已关闭 · 留痕（MVP-5.2 · 2026-09-18）

原「下轮 backlog N-01～N-04」表已从本文件删除。关闭结论见 [releases/MVP-5.2/DELIVERY.md](../../releases/MVP-5.2/DELIVERY.md)。

| ID | 一句话 | 关闭说明 |
| --- | --- | --- |
| **N-01** | 课堂 reply 上下文 + B1–B4 | 本地有条件交付；产品 UAT Pass；字段以 OpenAPI `context_used` / `reference_preview` 为准 |
| **N-02** | 画像「确认保存整份画像」 | **A1**：确认前可继续启发式/静默写；确认 = 整份定稿升 `profile_version`。**已取代**旧「替换启发式静默写」目标措辞 |
| **N-03** | 课堂历史与教学状态恢复 | H1-a/H2-a/H3-a（真 PG）通过；多设备不做 |
| **N-04** | 目标/课堂进度查看 | `path_index_v1`；无掌握度；Me 无新进度模块 |

---

## 若未来对外灰度（前置阻断 · 仍有效）

| 项 | 说明 |
| --- | --- |
| 生产 IdP | OIDC+PKCE+MFA（邮箱密码 **≠** 生产就绪） |
| staging 真沙箱 AT | E2B 对抗实跑**仍开**。MVP-5.4 产品狗粮已改为隔离真执行，本地默认不再接受 mock 沙箱记通过；本前置不因该交付关闭。见 [MVP-5.4 技术设计](../../releases/MVP-5.4/specs/穹顶-MVP-5.4-技术设计.md) |
| DPA / RLS / 03 §11 | 镇岳否决仍有效直至关闭 |
| 生产级导出/删除闭环 | 备份残留与 72h 编排 |
| 「已校准」掌握公开口径 | 标注集 / 正式教研 |

---

## ADR 摘要指针

长期架构决策正文见 `baseline/architecture/00–07`；MVP-5.0 过程表决见 release 内 `05`；MVP-5.1 增量 ADR 见 [releases/MVP-5.1/specs/ADR-011至014](../../releases/MVP-5.1/specs/ADR-011至014-MVP-5.1增量.md)；MVP-5.2 过程规格见 [releases/MVP-5.2/specs](../../releases/MVP-5.2/specs/)；MVP-5.3 过程规格见 [releases/MVP-5.3/specs](../../releases/MVP-5.3/specs/)；MVP-5.4 过程规格见 [releases/MVP-5.4/specs](../../releases/MVP-5.4/specs/)（合入 baseline 00–07 由穹顶按需推进，非本表职责）。
