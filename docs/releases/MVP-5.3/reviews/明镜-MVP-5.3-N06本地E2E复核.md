# 明镜 · MVP-5.3 · N-06 本地 E2E 复核

| 项目 | 内容 |
| --- | --- |
| 日期 | 2026-09-18 |
| 作者 | 明镜 |
| 阶段 | `in_progress`（**不**升 `ready_to_ship` / 不收口） |
| 对象 | [N-06 本地 E2E 门禁](../specs/明镜-MVP-5.3-N06本地E2E门禁.md) · `frontend/e2e/product-main-path.spec.ts` |
| 权威 | [验收清单 §4](../specs/明镜-MVP-5.3-N06N07N08验收清单.md) · 口径 **F** |
| 结论 | **Pass** |
| 质量标注 | `N-06：主路径 E2E = Pass；明镜独立复跑退出码 0` |

> 明镜按门禁文档独立跑通 1 次。不把 MVP-5.3 标为收口。顺带修复 `refetchOnMount: 'always'` **保留**，未回退。

---

## 1. 测试范围与环境

| 项 | 内容 |
| --- | --- |
| 范围 | 注册后再登录；选角色并确认保存画像；建目标进课堂两轮；离开再进恢复原文；目标「学习进度」与课堂「学到哪」；页面无「掌握度」 |
| 命令 | `cd frontend && yarn test:e2e:product`（Yarn，非 npm） |
| 环境 | 2026-09-18；前端 `yarn dev` · `http://localhost:3000`（Playwright `reuseExistingServer`）；API `127.0.0.1:3001`，启动参数含 `MODEL_GATEWAY_MODE=fake`；`baseURL` 为 localhost；本机 Chrome |
| 不做 | 不进 CI；不跑 `test:e2e`；不含 N-08 故障注入；不绑真钥 |

---

## 2. 对照 §4 的复核

| # | 检查项 | 结果 | 证据 |
| --- | --- | --- | --- |
| 前置 | N-05/N-07/N-08 已 Pass；API 3001 与前端 3000 在听；Fake；走 localhost；套件已入库 | **通过** | 门禁文档；`playwright.config.ts` `baseURL` |
| N06-1 | 注册后退出再登录，进入已登录态 | **通过** | 套件注册 →「设置画像」→ 退出 → 登录 → 再次「设置画像」 |
| N06-2 | 选角色 → 画像对话 → 确认保存 | **通过** | 「角色已保存」「画像已确认保存」 |
| N06-3 | 建目标、澄清、诊断、确认计划、课堂 ≥2 轮 | **通过** | `N06-A…` / `N06-B…` 两轮气泡 |
| N06-4 | 回目标页再进同一课堂，两轮原文仍在 | **通过** | 原文断言；composer 可用；无「无法恢复对话，请重试」 |
| N06-5 | 「学习进度」「学到哪」可见；无掌握度 | **通过** | 目标页与课堂断言；「掌握度」计数为 0（含个人中心） |
| N06-6 / N06-7 | 可重复绿 | **通过** | 门禁文档已记连跑两次退出码 0（约 5.4s / 6.0s）；明镜再跑 1 次仍为 0 |
| N06-8 | hook 关系写清 | **通过** | 脚本名 `test:e2e:product`；`frontend-quality.sh` 只调 `test:e2e`；`package.json` 无 `test:e2e` |
| N06-9 | 无新 CI job | **通过** | `.github/workflows/ci.yml` 无 playwright / `test:e2e:product` |
| N06-10 | 明镜按文档跑通 | **通过** | 见下表 |

明镜独立复跑（2026-09-18）：

| 项 | 值 |
| --- | --- |
| 命令 | `cd /Users/wangshunquan/work/overseas/LearningAgent/frontend && yarn test:e2e:product` |
| 退出码 | **0** |
| 输出 | `1 passed (6.3s)`；用例 `product main path (5.4s)` |
| 失败日志 | 无（trace 关闭） |

顺带修复（不回退）：`frontend/lib/query/options.ts` 课堂历史在 `staleTime: Infinity` 下增加 `refetchOnMount: 'always'`。否则客户端离开再进不重新拉 history，成功重进只剩开场白。本次重进断言通过，与该修复一致。

---

## 3. 统计、缺陷、覆盖空白

| 统计 | 数量 |
| --- | --- |
| N06-1～N06-10 | 10 通过 / 0 失败 |
| 明镜独立复跑 | 1 passed / 退出码 0 |
| 缺陷（阻断） | **0** |

覆盖空白（不改判）：

- 未把英文路径纳入本套件（清单要求中文主路径；英文抽测在 N-08）。
- 不含 N-08 故障注入（清单明确不列入 N-06 必过）。
- 未单独探活 PG / Redis；注册与课堂回合成功，视为二者经 API 可达。
- 未执行 `frontend-quality.sh` / `yarn test` / `yarn build`（本门禁故意不挂 hook）。
- 个人中心只断言无「掌握度」，未做 Me 全页回归。

---

## 4. 发布建议

**N-06 可关该项验收。** G0-1～G0-4 均已勾，但 **不**勾总表 G0 收口行，**不**将 MVP-5.3 标为 `ready_to_ship` / `shipped`。收口由北辰执行。

---

## 5. 交接

| 项 | 内容 |
| --- | --- |
| 完成内容 | N-06 §4 **Pass**；G0-4、§4 前置、N06-1～10、执行表 N-06 行已勾；门禁文档补记明镜复跑 |
| 变更文件 | 本文件；`reviews/README.md`；`specs/README.md`；验收清单仅勾 N-06 相关项；门禁文档实跑表加一行 |
| 验证命令与结果 | `yarn test:e2e:product` → 退出码 **0**，`1 passed (6.3s)` |
| 未执行检查 | quality hook、单元测试、正式构建、CI、英文主路径、N-08 故障注入 |
| 遗留风险 | 门禁依赖本机 Chrome 与已起的 Fake API；无 Chrome 或误开 live 会失败。套件不进 CI，回归仍靠本地命令 |
| 下一角色 | **北辰**（四项证据已齐，由其决定是否收口；明镜不出 DELIVERY） |
| 下一步动作 | 不要把本页当作版本已收口；STATUS 保持 `in_progress` |
