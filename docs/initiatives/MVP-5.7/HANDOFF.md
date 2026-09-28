# HANDOFF · MVP-5.7 账号页插画轮播

- 阶段：实现完成，进入测试；需求批准见 `STATUS.md`，review-1；范围见 `IMPACT.md`。
- 产物：`frontend/public/auth-carousel/{goals,mentor,practice}.jpg` 三张素材；`frontend/src/components/account-frame/AccountArtworkCarousel.tsx` 实现轮播；`AccountFrame.tsx` 共用接入；中英文本地化；专项 E2E。
- 验证：浏览器中 `/en/login` 画面检查通过；`corepack yarn playwright test e2e/account-artwork-carousel.spec.ts` 3/3 通过（切换、减少动态效果、移动布局）；修改文件 ESLint 无错误；`git diff --check` 通过。
- 全量质量：`python3 .codex/scripts/run_quality.py frontend` 失败；21 个单测文件、113 个用例通过。既有 `eslint.config.mjs` 与 `me/profile/page.tsx` lint 错误，`[locale]/layout.tsx` 与 `register/page.tsx` 类型错误阻断 typecheck/build；后续 Stop 日志还出现其他任务的 `learning-chat` lint 错误。完整日志 `.local/codex/frontend-ubyt1hu3.log`、`.local/codex/frontend-khzphp80.log`。轮播文件定向 ESLint、Prettier 通过。
- 其他工作区变更：`frontend/src/components/utils/keyboard-shortcut.ts` 和对应测试、`frontend/next-env.d.ts` 已存在或由本轮运行生成；本任务未修改其内容。
- 下一动作：明镜核对专项结果和质量阻断，提交产品验收；未解决全量门禁前不标记已发布。

## 主题修复增量

- 用户反馈账号页在明暗主题下显示错误；`AccountFrame.tsx` 去除固定 `data-theme="light"`，页面背景使用明暗样式，卡片和文字使用 HeroUI 语义色。
- `e2e/account-artwork-carousel.spec.ts` 增加明暗往返和文字、卡片颜色检查；改动文件 ESLint、Prettier 与 `git diff --check` 通过。
- 本地服务恢复后，增量 E2E 4/4 通过，包含浅色→深色→浅色往返；改动文件定向 ESLint、Prettier 通过。
- 最新全量质量日志 `.local/codex/frontend-w_hwyvby.log`：22 个单测文件、116 个用例通过；既有 `eslint.config.mjs`、`me/profile/page.tsx` lint 错误及 `[locale]/layout.tsx`、`register/page.tsx` 类型错误仍阻断全量门禁，与本轮账号页修复无关。

## 深色表单修复增量

- 用户反馈登录、注册页深色表单不清晰；`AccountFrame.tsx` 的左栏调整为蓝灰底色，`themes/custom/account-frame.css` 仅作用于深色账号页，为邮箱、密码、验证码字段设置清晰底色、1px 边框、悬停与焦点态，并调整占位与辅助文字颜色。
- 浏览器目视核对登录和注册页通过；`corepack yarn playwright test e2e/account-artwork-carousel.spec.ts --config=playwright.account.config.ts` 5/5 通过（临时配置已删除）；浅色样式仍沿用原主题。
- 三页无全站 Header/Footer 的扩展范围已按 review-2 获批，审批原话与修订见 `STATUS.md`。
- `python3 .codex/scripts/run_quality.py frontend` 已执行，日志 `.local/codex/frontend-7hmoo53s.log`：22 个单测文件、116 个用例通过；仅其他文件中的导入排序与既有布局、注册页类型错误阻断 lint/typecheck/build。改动文件定向格式与 ESLint 通过。

## 三页无全站栏增量

- `SiteShell.tsx` 按本地化路径隐藏登录、注册、重置密码页的全站 Header/Footer，账号页内主题、语言开关保留，普通页面仍显示全站栏。
- 账号页根节点用 `data-account-frame` 限定深色表单样式；`account-frame.css` 与专项测试同步定位。
- 浏览器专项测试 8/8 通过，覆盖中英三页、登录跳注册、普通首页、轮播、明暗主题和表单对比度；定向 ESLint、Prettier 与 `git diff --check` 通过。
- 全量质量日志 `.local/codex/frontend-t4j08jki.log`：22 个单测文件、116 个用例通过；lint 无错误，typecheck/build 均被 `src/i18n/navigation.ts:11` 的 TS2883 阻断。未修改该文件。
