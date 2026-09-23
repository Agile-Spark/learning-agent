# 明镜 · RELEASE-1.0 · 切片 C · IX-C2／IMP-11 抽检

| 项目 | 内容 |
| --- | --- |
| 角色 | 明镜（测试工程师） |
| 日期 | 2026-09-23 |
| 范围 | IMP-11 · IX-C2 E2E 子集；裁定 **D-05** |
| 结论 | **有条件通过**；**D-05 有条件关闭**；≠ 发布／UAT／主路径全绿 |

**硬句：** 本波＝route mock E2E 抽检；不签发布；不跑全量 `test:e2e:product`／COND-MJ。

对照：[切片4 IX／M8 抽检](./明镜-RELEASE-1.0-切片4-IX-M8抽检.md)（IX-C2「有条件／无 E2E」→ 本波补子集）。

---

## 1. 复跑证据

| 命令 | 结果 |
| --- | --- |
| `cd frontend && yarn playwright test --config=playwright.config.ts e2e/classroom-ix-c2.spec.ts` | **2 passed**（2.4s；reuse `:3000`） |
| `cd frontend && yarn test` | **15 files／91 passed** |

未跑：全量产品 E2E、真后端 Fake、关页续跑联测、竞态二次 E2E。

---

## 2. 审读清单（必须项）

| 项 | 证据 | 判定 |
| --- | --- | --- |
| 合并主按钮「停止并求助」 | 冻结 §2.1；`StopHelpDialog` 主钮；E2E 可见＋点击 | **P** |
| 取消不发求助／不发 cancel | E2E：`cancelCalls=0`／`helpCalls=0`；回 running 原态 | **P** |
| 确认后 cancel → 自动 help | E2E：cancel 1 次 → help 1 次；可观察求助成功句 | **P** |
| 占用互斥／释放后恢复 | 开页发送禁＋进行中句；成功后 input 可发、禁句消失 | **P** |
| 禁三重对话框 | E2E：`getByRole('dialog')` count＝1；单组件说明层 | **P** |
| `cancel_requested` ≠ 放开求助 | 切片4 已 P；本 E2E **仅** mock 直达 `cancelled` | **旁证／未本波深测** |
| 竞态二次选择 | 代码有 `race` 模式；**无** E2E | **缺口** |

---

## 3. D-05 裁定

| 债 | 本波判定 | 说明 |
| --- | --- | --- |
| **D-05**（IX-C2 E2E 子集／承 R-IX4-01） | **有条件关闭** | 合并主钮＋取消无副作用＋cancelled 自动 help＋单对话框＋占用释放恢复已 E2E 绿。**仍缺口：** 竞态二次无 E2E；关页续跑未本波；`cancel_requested` 中间态未夹具。→ **禁止**扩读为 IX-C2 全路径／发布绿 |

相对切片4：R-IX4-01「无 E2E」升级为「子集有条件绿」；关页／竞态仍中风险旁账。

---

## 4. 明确未宣称

发布签字 · UAT 全绿 · 主路径 Fake E2E · 竞态二次自动化 · 关页≠取消联测 · IX-C1／C3／C4 全表

---

## 5. 下一步唯一动作

**北辰：问用户是否开 LangGraph／D。**
