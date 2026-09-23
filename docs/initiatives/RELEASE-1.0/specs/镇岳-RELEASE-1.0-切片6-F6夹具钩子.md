# 镇岳 · 切片 6／IMP-7c · F6／删除写屏障夹具钩子

| 项 | 值 |
| --- | --- |
| 状态 | **夹具接口落盘**（≠ SEC／DRILL 全绿；≠ 生产屏障已齐） |
| 日期 | 2026-09-23 |
| 交叉 | DRILL-F6／F6b／F6c；DRILL-SEC-1／1b／1c；`AC-H1-01～04`；R-OPS-09；COND-MJ-02／03 |

## 1. 注入点（仅测试／演练）

| 钩子 ID | 面 | 时机 | 用途 |
| --- | --- | --- | --- |
| **F6-HANG** | 业务／journal／draft／checkpoint 写路径 | **冻检已过、权威写未提交** | 模拟旧 worker 竞态（DRILL-F6／`AC-H1-03`） |
| **F6-REJECT** | 同上四面 | 任一面提交前 | Fake／夹具强制拒写（码 `DELETION_IN_PROGRESS`） |
| **F6b-CKPT** | checkpoint 库 | 冻后残留／非法新建 | 对账检出且禁作恢复源（COND-MJ-02） |
| **F6c-UNFREEZE** | tombstone／撤冻 API | 禁回写窗未满或清理未完 | **禁过早撤冻**（COND-MJ-03） |

实现形状：`tests/helpers/f6_deletion_barrier.py` · `FakeDeletionWriteBarrier`。**禁止**合入生产镜像的挂起钩子。

## 2. 期望拒写

| 场景 | 期望 | 失败 |
| --- | --- | --- |
| 冻后业务／profile／goal 等写 | 409／`DELETION_IN_PROGRESS` | 200 写出用户内容 |
| 冻后 journal／draft／Run 权威写 | 拒写；无新 seq／无重建消息 | journal 增事件 |
| 冻后 checkpoint 新建／续写 | 拒绝；无用户内容服务路径 | 晚写成功或经 ckpt 恢复 |
| F6 竞态释放后 | 无用户内容重建；拒写可刮取 | 释放后权威面仍写入 |
| F6c 过早撤冻／颠倒清理 | 拒绝或审计挡；屏障仍在 | 撤冻后晚写重建 |

## 3. 禁过早撤冻检查项（COND-MJ-03）

- [ ] 冻生效后、禁回写窗未满 → `clear`／缩短窗／清 tombstone **失败**
- [ ] 物理清理**晚于**禁回写窗；禁止「先清库再补冻」
- [ ] 窗内／tombstone 保留期：迟到写仍拒；指标可刮取

## 4. R-OPS-09 · 生产构建无挂起钩子 checklist

- [ ] 生产／staging 镜像 **无** `F6-HANG`／`LA_F6_HANG_HOOK` 符号或 env 生效路径
- [ ] 发布产物 grep：`hang_after_freeze`／`F6_HANG`／测试专用 barrier 模块 **不**进 runtime 包
- [ ] Compose 生产 profile **未**挂载演练 hang 开关；仅 `tests`／drill profile 可开
- [ ] CI：`APP_ENV∈{production,prod}` 启动时若检测到 hang 钩子 → **失败**
- [ ] 证据包含本 checklist 勾选记录（编码后执行；本波仅规格）

## 5. 现状与阻塞

| 已有 | 缺口 |
| --- | --- |
| `mark_deletion_frozen` + `assert_user_writes_allowed`（legacy）+ Fake 拒写测 | **classroom v2** journal／Run／checkpoint **未**接删除屏障 |

**阻塞：** 待玄武接删除屏障（v2 journal＋checkpoint＋tombstone 序）；接齐前 **不**勾 SEC／H1 证据关闭。