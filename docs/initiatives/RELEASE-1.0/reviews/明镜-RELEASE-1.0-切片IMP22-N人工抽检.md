# 明镜 · RELEASE-1.0 · 切片 IMP-22c · FZ-05 N 栏执行包诚实性抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-22a／b 产出：`fz05_n_exec_imp22_v0` · 批次 `imp22_8e46df` · 样本目录 `specs/fz05-imp22-n-samples/` |
| **裁定** | **包就绪待双人评** |
| 硬句 | **≠** 场景 N≥80% · **≠** FZ-05 总通过 · **≠** 金标已标定 · live 成功 **≠** N 通过 |

依据 Stage Packet：`HANDOFF.md`（灵枢→明镜）· [IMP-22 执行包](../specs/灵枢-RELEASE-1.0-切片IMP22-fz05-N栏执行包.md) · [IMP-19 量表](../specs/灵枢-RELEASE-1.0-切片IMP19-fz05评阅短注.md) · [IMP-20 模板](../specs/灵枢-RELEASE-1.0-切片IMP20-fz05-N栏评阅表.md)。

---

## 1. 抽检矩阵与结果

| # | 检查项 | 方法 | 结果 |
| --- | --- | --- | --- |
| 1 | 评分列仍「待人工」 | 执行包金标 8＋正式 20 行状态列；4 条场景 N 汇总「判定＝待人工」；评员／Di 格为 `_待填_`／`—` | **绿** — 无「通过／不通过」代填 |
| 2 | 样本 `n_column`／总通过诚实 | 全量 28×JSON＋`MANIFEST.json` | **绿** — 28／28 `n_column=pending_human`；`fz05_total_pass=false`（manifest 与每条一致） |
| 3 | 脚本／文档未把 live 写成 N 通过 | `live_runner.py`／`fz05_imp22_n_sample_batch.py`／执行包 §0／§8／样本 `note`／README | **绿** — 强制 `pending_human`；显式「≠ N 通过」；无 CI／脚本写 Di 或场景 N＝通过 |
| 4 | 金标 8＋正式 20 指针可追溯 | manifest ↔ 文件 ↔ 执行包表（run_id · path · raw_model_ref） | **绿** — 28／28 对齐；run_id／raw_model_ref 均唯一；文件均存在且含 assistant 正文 |
| 5 | 篇数／场景符合量表 | 每场景 gold＝2、formal＝5；仅 T01～T04 | **绿** — 与 `fz05_rubric_v0`／`n_review_sheet_v0` 一致 |
| 6 | 硬约束／T05 未混入 N | 样本目录无 T05；执行包红线声明仅 T01～T04 | **绿** — 未混入 |
| 7 | D1～D3 与量表一致 | 执行包 §2 vs IMP-19 §2 | **绿** — 文案一致；本波未预填判定 |
| 8 | 练习夹具隔离 | 执行包 §7 标注 Fake／Recorded ≠ 正式样 | **绿** — 正式指针均落在 `fz05-imp22-n-samples/` live JSON |

---

## 2. 批次旁证（`imp22_8e46df`）

| 项 | 值 |
| --- | --- |
| batch_id | `imp22_8e46df` |
| 样本数 | 28（金标 8＋正式 20） |
| 模型／Policy | `deepseek-flash`／`teaching_reply_v0_live` |
| 场景 | `uat.t01`～`t04` 各 7（2 gold＋5 formal） |
| graph_extras | T01 空（合理）；T02／T03／T04 全批有评阅语境键 |
| 样本 note | 统一：`live success ≠ N pass ≠ FZ-05 total pass` |

---

## 3. 覆盖空白（本波未做／不宣称）

- 真人双人评（IMP-22d）及金标锁定
- 场景 N≥4／5 与 FZ-05 总通过
- 有钥重跑 live（采信磁盘批次；本抽检为静态诚实性）
- 全仓 `backend-quality.sh`；journal 总线／生产工具边界／Compose 取证

---

## 4. 缺陷

无阻断／无红缺样。未开 `OPEN-QUESTIONS` 质量 blocker。

---

## 5. 发布／下一波建议

| 裁定 | 说明 |
| --- | --- |
| **包就绪待双人评** | 可进入 IMP-22d；评阅包诚实、可追溯、与量表／模板一致 |
| 禁止抬杠 | 不得因本抽检绿而宣称 N 栏或 FZ-05 总通过 |

**下一角色：** 北辰／用户 — 指定评员 A／B，按执行包开工（先金标 8，再正式 20；互不可见）。
