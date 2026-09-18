# 明镜 · MVP-5.3 N-06 本地 E2E 门禁

| 项目 | 内容 |
| --- | --- |
| 状态 | **唯一入口**（口径 F） |
| 日期 | 2026-09-18 |
| 范围 | 产品主路径浏览器回归；**不进 CI**；不绑真钥 |

本页是 N-06 门禁的唯一命令说明。验收勾选仍以 [N-06/N-07/N-08 验收清单](./明镜-MVP-5.3-N06N07N08验收清单.md) §4 为准。

---

## 1. 命令（写死）

工作目录：仓库根下 `frontend/`。

```bash
cd frontend
yarn test:e2e:product
```

期望：退出码 **0**，输出含 `1 passed`。失败日志在该次终端输出；trace 默认关闭。

**不要**把脚本改名为 `test:e2e`。`.cursor/hooks/frontend-quality.sh` 会调用 `test:e2e`；当前 `package.json` **没有**这个名字，hook 会跳过。本轮不改 hook、不新增 CI job。

---

## 2. 前置

| 项 | 要求 |
| --- | --- |
| 数据库 / Redis | 本地 Postgres、Redis 已起，且 API 能连上 |
| API | `127.0.0.1:3001`，`MODEL_GATEWAY_MODE=fake`（缺钥或误开 live 都会让课堂回合变慢或失败） |
| 前端 | 已有 `yarn dev --port 3000` 时 Playwright **复用**；没有则由配置拉起 `yarn dev --port 3000` |
| 浏览器 | 本机 Google Chrome（`channel: 'chrome'`），不要求 `playwright install` |
| 地址 | 必须走 `http://localhost:3000`，不要用 `127.0.0.1`（Cookie） |
| 密钥 | **禁止**为跑本门禁提交或粘贴 API Key |

---

## 3. 套件覆盖

文件：`frontend/e2e/product-main-path.spec.ts`

| ID | 覆盖 |
| --- | --- |
| N06-1 | 注册后退出，再登录 |
| N06-2 | 选角色 → 画像对话 → 确认保存 |
| N06-3 | 建目标、澄清、诊断、确认计划、进课堂，连续 2 轮 |
| N06-4 | 回目标页再进同一课堂，两轮原文仍在 |
| N06-5 | 目标页「学习进度」、课堂「学到哪」可见；页面无「掌握度」 |

账号邮箱带时间戳，可重复跑。不含 N-08 故障注入。

---

## 4. 与 quality hook / CI

| 项 | 口径 |
| --- | --- |
| hook | 只认识 `test:e2e`。本门禁脚本名是 `test:e2e:product`，**不会**被 `frontend-quality.sh` 自动执行 |
| CI | 本轮 **不** 新增 workflow |
| 差异 | 文档命令与 hook 脚本名故意不同，避免 stop hook 在无 Chrome / 无 API 时失败 |

---

## 5. 常见失败

| 现象 | 处理 |
| --- | --- |
| 连接拒绝 / 注册失败 | 先起 API（3001）与 Postgres / Redis |
| 课堂回合很慢或 503 | 确认进程是 `MODEL_GATEWAY_MODE=fake`，不是 live |
| Cookie / 未登录 | 用 `localhost`，不要用 `127.0.0.1` |
| 3000 被正式构建占用 | 停掉 `yarn start`，改回 `yarn dev`，或让 Playwright 自己起 dev |
| 找不到 Chrome | 安装本机 Google Chrome |

---

## 6. 2026-09-18 实跑

| 次序 | 结果 | 耗时 |
| --- | --- | --- |
| 第 1 次 | 退出码 0 · 1 passed | 约 5.4s |
| 第 2 次 | 退出码 0 · 1 passed | 约 6.0s |
| 明镜独立复跑 | 退出码 0 · 1 passed | 用例 5.4s · 套件 6.3s |

顺带修复：课堂历史查询 `staleTime` 为无限，客户端返回再进不会重新拉取，成功重进只剩开场白。`frontend/lib/query/options.ts` 增加 `refetchOnMount: 'always'`，停在课堂页时仍不反复请求。
