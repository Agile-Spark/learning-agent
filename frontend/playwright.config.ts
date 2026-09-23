import { defineConfig } from '@playwright/test';

/**
 * N-06 产品主路径门禁。不命名为 test:e2e，避免 frontend-quality hook 自动执行。
 * 不在此配置里启动 API；须先有 Fake 模式的后端。已有 yarn dev 时复用 3000。
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  reporter: [['list']],
  use: {
    baseURL: 'http://localhost:3000',
    channel: 'chrome',
    locale: 'zh-CN',
    trace: 'off',
  },
  webServer: {
    command: 'yarn dev --port 3000',
    // Prefer a fast 200 path — `/zh` 307→`/` can hang readiness if home is slow.
    url: 'http://127.0.0.1:3000/login',
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
