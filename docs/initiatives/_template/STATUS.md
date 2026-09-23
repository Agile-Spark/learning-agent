# STATUS · <MVP-x.y 或主题>

| 字段 | 值 |
| --- | --- |
| 版本 | MVP-x.y |
| 状态 | `draft` \| `in_review` \| `in_progress` \| `ready_to_ship` \| `shipped` |
| 负责人 | |
| 流程档位 | 普通 / 完整；轻量任务无需本模板 |
| 当前子阶段 | 收集 / 等待结束收集 / 需求评审 / 等待用户通过 / 技术设计 / 实现 / 测试 / 发布 / 验收 / 已生效；必须选定一项，可补任务 ID |
| 唯一账本写入者（writer） | 主调度 / 受委派北辰；填写具体 owner，其他角色仅交差分 |
| 写入权交接 | 原 owner → 新 owner；交接完成时间/证据，完成后才生效 |
| 下一角色 / 唯一下一动作 | 一个角色、一项可执行动作；等待审批时写等待事项 |
| 暂停处置 | 无 / cancelled / deferred；原因、决定依据、恢复条件或接续版本 |
| 开始日期 | |
| 目标一句话 | |

packet 的 stage 仅用 `收集 / 评审 / 技术设计 / 实现 / 测试 / 发布`；“需求评审”映射为“评审”，“验收”使用“发布”包。等待用户确认或已生效状态不派发下一阶段任务。

## 审批与生效账本（指定 writer 追加，不覆盖历史）

| 门禁 / 决议 ID | 结果与日期 | 审批人及原话 | 可检索证据指针 | 获批文档路径 + revision | 获批范围 / 排除项 |
| --- | --- | --- | --- | --- | --- |
| 结束收集 | 待确认 | | 会话/消息 ID 或证据文件章节 | | |
| 需求评审通过 | 待确认 | | | | |
| 验收并生效 | 待确认 | | 验收结果与实际生效证据 | | 环境、版本与生效范围 |

revision 必须可追溯到获批快照（commit、内容摘要或冻结版本）；改稿不能沿用旧审批覆盖新增范围。无原话或证据不得推定批准。撤销、延期、取消及重新授权追加记录。正常代码、片段或指纹更新不重新审批或重建代理；实际批准范围、阶段、任务边界变化或上下文超预算才交接重建。

## 上下文入口（必填）

| 文件 | 用途 |
| --- | --- |
| [IMPACT.md](./IMPACT.md) | 影响面与 Stage Packet；历史经此进入 |
| [OPEN-QUESTIONS.md](./OPEN-QUESTIONS.md) | 完整问题账本，open 总数不限；当前对话聚焦 ≤5，按任务依赖阻塞 |
| [HANDOFF.md](./HANDOFF.md) | 最近交接短卡（或 `HANDOFF-*.md`） |
| `packets/<task>.json`（按需） | writer 维护，正式交接/长文使用；高频代码用路径和片段，可无 manifest |

实施权威：明确批准范围内的 initiative 设计/契约增量优先，未涉及部分用 baseline；验收并生效后才回写。

## 状态含义

| 状态 | 含义 | 目录用途 |
| --- | --- | --- |
| `draft` | 草案，未正式评审 | 可随意改 |
| `in_review` | 待评审 | `reviews/` 收集意见 |
| `in_progress` | 需求评审已通过，依子阶段继续；实现仍须满足开发准入 | 已批准未生效方案留 initiative |
| `ready_to_ship` | 工程收口，待写交付说明 | 准备迁入 `releases/` |
| `shipped` | 已迁入 releases | 本 initiative 目录应清空或删除 |

取消或延期时保留 initiative、审批与问题历史，停止派发；不得标记 shipped 或回写尚未生效方案。恢复时由主调度核对审批范围和 revision。

## 收口检查

- [ ] 验收通过且已在声明范围实际生效；证据已记入审批与生效账本
- [ ] 仅将已验收并生效的长期结论回写 baseline；未生效部分留 initiative 或记入 DELIVERY 未实现
- [ ] 已实现 / 未实现写入 `releases/<ver>/DELIVERY.md`
- [ ] 过程规格迁入 `releases/<ver>/specs/`
- [ ] 联评/评审迁入 `releases/<ver>/reviews/`（如有）
- [ ] 开放项回写 `baseline/architecture/OPEN-ITEMS.md`
- [ ] `releases/<ver>/README.md` 写入 commit 指针
- [ ] 本目录清理或删除
