# 明镜 · RELEASE-1.0 · 切片 4 · IX／M8 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-5a–d · IX-C1～C4／AC-M8-01～03（织梦＋玄武） |
| 结论 | **有条件通过**；≠ 发布签字、≠ COND-MJ／YZ 全量 |

**硬句：** 本波仅 IX／M8 抽检；不签发布；不跑全量 COND-MJ／YZ。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd backend && uv run pytest tests/test_classroom_v2_imp5d.py -q` | **5 passed**（1.70s） |
| `cd frontend && yarn test` | **14 files／88 passed**（含 session-store／v2-map） |

未跑 Playwright E2E；未跑全仓 COND-MJ／YZ。

---

## 2. 审读清单（必须项）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| `can_send` 权威 | Store：`serverCanSend && !active`；stale `canSend:true` 仍锁；snapshot／event 重算 | **P** |
| 禁乐观解锁 | `lockFromAcceptedRun` 只加锁；`approval.resolved` 不写 `can_send`／不清 slot | **P** |
| `approval.resolved` 不解锁 | 单测 AC-M8-02／S-07／S-08／S-09；事件分支显式注释 | **P** |
| 断开 ≠ 取消 | SSE cleanup 仅 abort 流；`performCancel` 注释「关页不走」；后端 SSE 文案钉死 | **P**（静态） |
| `cancel_requested` ≠ 已停 | 后端 inflight→`cancel_requested`＋`can_send=false`；FE stopLabel=`stopping`、求助仍禁 | **P** |
| T05 notice 非仅 toast | `noticesToMessages`→对话内 `role:notice`；SSE／snapshot 投影；toast 仅 API 错辅 | **P** |

---

## 3. IX-C1～C4／AC-M8

| ID | 判定 | 说明 |
| --- | --- | --- |
| **AC-M8-01** | **通过** | active 占用／stale server 旗均 `can_send=false` |
| **AC-M8-02** | **通过** | resolve 后仍 active → 发送／求助禁用 |
| **AC-M8-03** | **通过** | Store 分轨 S-07／S-08／S-09；禁合成「审批即可发」 |
| **IX-C1** | **有条件** | 核心矩阵行有单测；S-00～S-18 全表未逐行自动化 |
| **IX-C2** | **有条件** | 单路径＋竞态二次＋cancelled 自动求助已接线；**无**组件／E2E 夹具 |
| **IX-C3** | **未深抽** | Panel 只读否决句本波未专项用例化（切片 4 主焦点外） |
| **IX-C4** | **有条件** | `waiting_approval` 禁用发送／求助＋Stop 出口；完整审批面板仍 Out |

---

## 4. 遗留风险（不扩 scope）

| ID | 说明 | 严重度 |
| --- | --- | --- |
| R-IX4-01 | IX-C2／关页续跑／竞态无 E2E | 中 |
| R-IX4-02 | 断开≠取消无负向 API 断言（仅静态＋注释） | 低 |
| R-IX4-03 | Memory facade；PG／MSG 仍 ALIGN；v1 local_pending Stop 可 abort 流 | 中（织梦已声明） |
| R-IX4-04 | IX-C3 Panel 未本波深抽 | 信息 |

---

## 5. 明确未宣称

发布签字 · COND-MJ／YZ 全量 · Playwright · PG 生产路径 · 审批产品化

---

## 6. 下一步唯一动作

**北辰：排切片 5（依赖 Job CAS）**。本波 IX／M8 抽检有条件通过，无需回织梦／玄武修 IMP-5 主路径。
