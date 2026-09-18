# 穹顶 · MVP-5.2 轻量可行性评审

| 项目 | 内容 |
| --- | --- |
| 阶段 | **需求评审 · 轻量可行性**（非完整技术设计、非开发准入） |
| 日期 | 2026-09-17 |
| 输入 | [需求评审包](../product/北辰-MVP-5.2-需求评审包.md) · [评审组织 §2.3](./北辰-MVP-5.2-评审组织说明.md) · `baseline/architecture` · 后端只读核对 |
| 作者 | 穹顶 |
| **总结论** | **有条件可行**（相对产品底线） |

> 本文不展开完整 ADR / 可开发粒度任务拆分；不调度玄武/织梦；不升 `in_progress`。

---

## 1. 总览

| 项 | 结论 | 一句话 |
| --- | --- | --- |
| **N-03 H3-a** | **有条件可行** | 本地权威路径（Compose + `DATABASE_URL` → PG）下，现有 `classroom_thread` + `learning_event`（+ 已接线的 checkpoint）可支撑底线；Memory 路径**不**满足重启 |
| **N-04 P2-a/b** | **有条件可行** | 「学到哪」可投影；「完成节点/阶段」须产品拍板**路径索引代理**口径，**禁止**拉全量掌握迁库（P2-c） |
| **N-01** | **可行（架构可支撑）** | 上下文分区与装配能力已在 Gateway / profile 路径存在；课堂接线缺口属实现期，不挡产品验收表述 |
| **T1 / T2** | 见 §5 | 仅给产品可验收表述方向 |

**相对产品底线（turns 可见 + 节点/phase 可见 + 进度两字段展示）→ 有条件可行。**  
条件主要为：验收绑定 **PG 权威本地路径**；N-04 完成计数采用**非掌握**投影并接受当前「节点推进偏弱」的诚实边界（见产品须拍板项）。

---

## 2. N-03 H3-a：重启/刷新后 turns + 节点/phase

### 2.1 现状核对（只读）

| 能力 | 现状 | 对 H3-a 含义 |
| --- | --- | --- |
| `classroom_thread` | PG 表含 `phase`、`current_node_id`、`checkpoint_ref`；`DATABASE_URL` 时走 `SqlAlchemyThreadStore` | **节点 + phase** 跨进程重启可读 |
| `learning_event` | PG 追加；含 `user_message` / `assistant_message` 等载荷 | **turns 文本**跨重启可回放 |
| `classroom_checkpoint` | 同批可走 `SqlAlchemyCheckpointStore`；业务层在 checkpoint 缺失时可从 thread **重建最小 GraphState** | 完整图状态**非**产品底线硬依赖 |
| REST 快照 | `GET .../threads/{id}` 返回 phase / node / `recent_event_ids`（**无**全量 turn 正文） | 正文依赖 SSE 回放或后续 hydrate |
| 前端课堂 | 消息主要靠 SSE；刷新后 `Last-Event-ID` 为空 → 应从 store **全量回放** durable events | 与「事件权威」一致；实现期须保证回放覆盖 user/assistant |
| Memory 后端 | 无 `DATABASE_URL` 时进程内 Store | **不满足** H3-a |

对齐依据：MVP-5.1 [ADR-012 / 02 最小持久化](../../../releases/MVP-5.1/specs/02-持久化最小集合与DB-Redis.md) 已将 thread/event（建议 checkpoint）列入 In-PG；OPEN-ITEMS 明确掌握等仍延后。

### 2.2 相对产品底线

| 验收 | 架构判断 |
| --- | --- |
| H1-a 重进同目标见上次 turns | **可行**：同 `goal_id` 取既有 thread + event 回放（非多设备） |
| H2-a 恢复当前节点 + phase | **可行**：权威在 `classroom_thread` 列，不依赖 checkpoint 完好 |
| H3-a API/刷新/进程重启仍可 | **有条件可行**：仅当本地走 PG 权威；刷新依赖事件回放链路完整 |
| H3-c 多设备 | 不做（与进程内 SSE fan-out 边界一致） |

### 2.3 仍满足底线的可验收降级（建议产品拍板）

若实现期发现「完整 checkpoint / 图内临时态」不稳，**允许**如下降级且**仍宣称满足** N-03 底线：

1. **Turns 权威** = `learning_event` 回放（SSE 无 cursor 全量，或 REST 事件列表 hydrate）；不以浏览器内存、不以 checkpoint blob 为唯一副本。  
2. **节点 / phase 权威** = `classroom_thread.current_node_id` + `phase`；checkpoint 损坏 → 从 thread 重建最小状态（现状已有安全重建路径）。  
3. **不保证**：Dial 细计数、pending_decision、未落库的 token 流式中间态跨重启一致。  
4. **验收环境硬约束**：Compose + 迁移达标 + `DATABASE_URL`；**禁止**用纯 Memory API 冒充 H3-a 通过。

> 该降级**不伤**「turns + 节点/phase 可见」产品底线；完整 LangGraph 热恢复可后置。

---

## 3. N-04：P2-a/b 投影（禁 P2-c）

### 3.1 P2-a「上次学到哪」

| 建议投影 | 来源 | 说明 |
| --- | --- | --- |
| 当前节点 | `classroom_thread.current_node_id`（+ 课纲标题解析） | 与评审包「优先复用」一致 |
| 当前阶段 | `classroom_thread.phase`（白名单枚举展示文案） | TEACHING / CHECKING / … |

**可行。** 目标详情与课堂内面板应读**同一权威**（thread 或经 goal→thread 聚合），避免两套口径。

**诚实风险（须产品知晓）**：当前课堂回合路径对 `current_node_id` **推进较弱**（创建后多停留首节点，phase 会变）。狗粮上「学到哪」可能长时间显示同一节点 + 变化中的 phase——**仍可验收「可见且一致」**，但「学到哪」信息量有限。是否要求本轮最小「节点推进」以支撑观感，见 §6。

### 3.2 P2-b「完成节点/阶段」

| 方案 | 是否推荐 | 说明 |
| --- | --- | --- |
| **路径索引代理（推荐）** | ✅ | 用 `goal.plan_json.path.nodes` 有序列表：`completed_count = index(current_node_id)`（当前节点之前计完成）；`phase=COMPLETED` → 计全部。分母 = `path.node_count` |
| 掌握投影 / `node_mastery` | ❌ **禁（P2-c）** | OPEN-ITEMS：掌握仍进程内/延后迁库；拉全量掌握迁库超出本轮工程债边界 |
| 项目 `stages_*` | ❌ 本轮勿混用 | Project 进度未入 5.1 最小持久化；与 N-04「课堂/目标学习进度」易混淆 |
| 事件启发式数节点 | ⚠️ 不优先 | 事件未稳定携带「节点完成」语义；易与掌握口径纠缠 |

**「阶段」产品口径建议（须拍板）**：本轮 UI「阶段」= **课堂 phase 文案**（或「当前 phase + 路径节点完成比」），**不是**项目验收 stage、**不是**掌握维度。

### 3.3 误拉掌握迁库的防火墙

- N-04 读模型**只**依赖：`classroom_thread` + `learning_goal.plan_json`（+ 课纲 fixture 解析标题）。  
- **不**新增 `MasteryStore`→PG、不新建掌握投影表、不做「已校准掌握」展示。  
- 实现触及持久化时，范围止于「进度**读模型/聚合字段**」；不等于 E-06 全量迁库。

---

## 4. N-01 上下文注入（仅确认可支撑）

| 点 | 判断 |
| --- | --- |
| 分区契约 | Gateway 已允许 `untrusted_user` + `recent_turns_truncated`（见 baseline 01 / 适配层 sanitize） |
| 先例 | 画像 Chat 已截断近期 turns 注入；课堂 `teaching_reply` **尚未**同等接线 |
| 产品验收 | 「同节点两轮不同说法 → 回复可见差异」在架构上**可支撑**（装配 + prompt 消费）；条数/token 属 T1，细节交后续设计 + 灵枢 |
| 失败降级方向 | 上下文装配失败时：仍应用本轮 `untrusted_user.message` 回复，并让 UI B1 失败态可区分（产品可验） |

**结论：产品验收口径架构可支撑；不在本文件展开接线设计。**

---

## 5. T1 / T2 产品可验收表述方向（轻量）

### 5.1 T1 · N-01 截断（给北辰可写进验收的表述草案）

建议评审拍板为**产品数字**，实现细节后置：

| 项 | 建议默认（可改） | 可验收说法 |
| --- | --- | --- |
| 条数窗 | 最近 **6** 轮 user+assistant（与画像 Chat 同量级） | 超过窗口的更早 turns **不得**影响本轮 reply（契约或狗粮可构造） |
| Token/体积 | 截断后上下文体积有上限；超限优先丢**更早** turns，**保留本轮用户消息** | 本轮 `message` 必在模型可见输入中 |
| 失败降级 | 历史装配失败 ≠ 整轮失败（除非本轮消息缺失） | UI：B1 可提示「未带上近期对话」；B2 仅在成功注入时展示 |

精确 token 算法、prompt 版式 → 后续灵枢 + 技术设计；本轮评审只需锁定**可测窗口与降级语义**。

### 5.2 T2 · N-02 确认 API 字段口径（产品向）

对齐既有 T1.2「建议更新 / 非模型直写权威」方向，产品可先拍字段表：

| 概念 | 建议口径 |
| --- | --- |
| 权威画像 | 现有 `GET /me/profile`：`role` / `tech_basics` / `preferences` / `socratic_dial_base` / `profile_json` / `profile_version` |
| 模型结构化草稿 | 每轮（或最近一轮）保留 `suggested_profile_updates` 类结构：`tech_basics`、`preferences`、`socratic_dial_base`、`notes`（摘要）；**确认前不升「定稿」语义** |
| 确认动作 | 独立写接口（新或扩展）：将**最近一轮已结构化草稿**合并进权威字段，`profile_version += 1`；无结构 → 禁用或明确错误（D1） |
| 与 A1 并存 | 确认前允许启发式/静默写继续；确认 = **整份定稿升版**（产品 A1）。须回写 OPEN-ITEMS 中「替换启发式」旧表述，避免双源冲突 |
| 非闭环 | `regenerate` 占位摘要 **不算** 本需求闭环（评审包已定） |

实现形态（路径名、幂等、草稿落库位置）→ 开发准入后技术设计；本轮只需字段与「确认前后权威语义」拍板。

---

## 6. 产品侧须拍板项

| # | 议题 | 建议选项 | 若不拍的影响 |
| --- | --- | --- | --- |
| Q1 | H3-a 验收环境 | **仅** Compose/PG 权威路径算通过 | Memory 狗粮会假失败或假通过 |
| Q2 | N-03 降级是否接受 §2.3 | 接受：event+thread 列即底线；checkpoint 尽力 | 可能把范围扩大到「完整图热恢复」 |
| Q3 | P2-b 完成计数模型 | **路径索引代理**（禁掌握） | 否则易误触发 P2-c / 无数据可展示 |
| Q4 | 「阶段」语义 | = **课堂 phase**（非项目 stage） | 文案与个人中心/项目面板混淆 |
| Q5 | 节点长期不推进时的 N-04 观感 | A) 接受「节点不变 + phase/完成比诚实」；B) 本轮加最小节点推进（扩大教学范围） | A 可能「完成数」长期为 0 |
| Q6 | T1 窗口 | 默认 6 轮 + 保留本轮消息（或北辰改数） | 评审包 F2 悬空 |
| Q7 | N-02 vs OPEN-ITEMS | 以评审包 **A1** 为准，收口时改 OPEN-ITEMS「替换启发式」表述 | 设计/测试双口径 |

---

## 7. 风险与非目标（轻量）

| 风险 | 说明 |
| --- | --- |
| 前端仅 SSE hydrate | 刷新依赖回放；若回放过滤不当会丢 turns——属实现/联调风险，架构数据面已具备 |
| 掌握 UI 残留 | 前端若仍展示掌握文案，不得当作 N-04 数据源 |
| 工程债边界 | 为实现 N-03/N-04 触及持久化，**止于验收**；不等于 E-06 |

**非本轮**：多设备、完整 ADR、可开发任务拆分、调度实现角色。

---

## 8. 交接（回主会话 / 北辰）

| 项 | 内容 |
| --- | --- |
| 完成内容 | MVP-5.2 轻量可行性评审（N-03/N-04 重点 + N-01 可支撑确认 + T1/T2 产品表述方向） |
| 变更文件 | `docs/initiatives/MVP-5.2/reviews/穹顶-MVP-5.2-轻量可行性评审.md`；更新本目录 README 索引 |
| 验证 | 文档与架构/代码只读核对；未跑测试 |
| 遗留风险 | 见 §6 Q5（节点推进）、§7 SSE hydrate |
| 下一角色 | **北辰**汇总流光/丹青/本意见后**询问用户是否评审通过**；通过前不得技术设计开工 |
| 下一步 | 用户拍板 §6；通过后进入技术设计（届时再写 ADR/任务拆分） |
