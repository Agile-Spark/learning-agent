# DELIVERY 草稿 · RELEASE-1.0

> **草稿**（北辰 · 2026-09-23）。用户选 **D** 暂停编码时整理；**≠** 版本收口／发布签字。  
> 正式收口须另产 `docs/releases/RELEASE-1.0/DELIVERY.md` + commit 指针。

## 1. 本轮目标（回顾）

Classroom 正式 Agent 架构（LangGraph + Runtime Harness + 模块化隔离）在课堂链路内打透；落实 §21.2；**不做对外公开灰度**。

## 2. 已实现（有条件）

| 域 | 交付 | 证据（initiative reviews／specs） | 条件句 |
| --- | --- | --- | --- |
| 模块树／三进程 | IMP-1～2 骨架 | 切片1–2 抽检 | ≠ 旧路径全退役 |
| Classroom v2 | 受理／journal／租约／快照 | 切片2～4 | Memory／PG 双路径 |
| 教学图 | StateGraph＋Guard／L3-R／FZ Fake | IMP-12；FZ 子集 | ≠ FZ-05 |
| IX／M8／Composer | SSE／Store／停止求助 | 切片4；D-05 IX-C2 | 竞态／关页续跑缺口 |
| OPS-C1 | dependency_job CAS＋profile／diagnosis 扩面 | 切片5；IMP-9；IMP-18 抽检 | 共享 `curriculum_resource` 债 |
| IX／messages | `GET .../messages?before_seq=` | IMP-18c 抽检 | 真 `message.*` 流水薄；≠ FE |
| admit／M7 | 双开关强制拒收 | IMP-18a 抽检 | 真 PG／Compose 未验 |
| 删除屏障 | v2 冻检＋F6 Fake | IMP-8／D-03 | 异库 ckpt／DRILL-F6 取证缺口 |
| F2 | 进程内 Redis 故障拦截 | IMP-10／D-02 | 真机 Compose／AC-M6 未签 |
| PG UoW | classroom＋job；真 PG SKIP LOCKED | D-01 复核 | 零 Memory E2E 未验 |
| Checkpointer | sync→Async；真 PG 冒烟 | IMP-13／14；R-IMP13-02 | **同库**冒烟≠异库拓扑；worker sync poll |

## 3. 未实现／明确不做（本暂停点）

| 项 | 说明 |
| --- | --- |
| D-04 | MAP 其余演练未跑 |
| D-06 | **有条件关闭**（明镜 IMP-18 抽检绿；共享课纲表债／真 PG／FE 未验；≠ FZ-05／发布） |
| D-07 | 真模型 FZ-05／UAT 未做 |
| R-IMP14-01 | worker 全量 async 化未做 |
| 异库冻检／零 Memory／SEC·YZ·DRILL 全绿 | 条件挂或未签 |
| 对外公开灰度 | **仍否**（产品决议） |

## 4. 建议重启刀序（供用户择一）

1. **异库冻检** 或 **零 Memory**（闭合 D-01／R-IMP13-02 条件）  
2. **R-IMP14-01** sync-poll（工程债）  
3. **MAP-06**／**D-07**／织梦 FE（IMP-18d）／暂停（D-06 已有条件关）  
4. **D-04** Compose 真机（演练，偏发布前）

## 5. 签核栏（草稿 · 未签）

| 角色 | 状态 |
| --- | --- |
| 北辰（产品） | 暂停点确认 **待用户** |
| 明镜（质量） | 切片有条件通过已落盘；**未**发版签字 |
| 镇岳（安全） | P4-D1 有条件确认；**未**全量 SEC |
| 云舟（运维） | 钩子／骨架有；**未**双轨演练全绿 |
