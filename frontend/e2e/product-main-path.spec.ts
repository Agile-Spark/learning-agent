import { expect, type Page, test } from '@playwright/test';

const TURN_A = 'N06-A 超时应该设在客户端。';
const TURN_B = 'N06-B 重试次数要有上限。';

async function sendTurn(page: Page, text: string) {
  const input = page.locator('#classroom-input');
  await input.fill(text);
  const posted = page.waitForResponse(
    (response) =>
      response.url().includes('/turns') &&
      response.request().method() === 'POST' &&
      response.ok()
  );
  await page.getByRole('button', { name: '发送', exact: true }).click();
  await posted;
  await expect(
    page.getByRole('list', { name: '课堂消息' }).getByText(text, { exact: true }).first()
  ).toBeVisible();
  await expect(input).toHaveValue('');
}

async function answerClarify(page: Page) {
  for (let step = 0; step < 6; step += 1) {
    if (await page.getByRole('heading', { name: '能力诊断' }).isVisible()) {
      return;
    }
    const start = page.getByRole('button', { name: '开始诊断' });
    if (await start.isVisible()) {
      await start.click({ force: true }).catch(() => undefined);
      await expect(page.getByRole('heading', { name: '能力诊断' })).toBeVisible();
      return;
    }
    await page.locator('#clarify-answer').fill('LLM prompt');
    await Promise.all([
      page.waitForResponse(
        (response) =>
          response.url().includes('/clarify') &&
          response.request().method() === 'POST'
      ),
      page.getByRole('button', { name: '提交回答' }).click(),
    ]);
  }
  throw new Error('clarify did not reach diagnostic');
}

async function answerDiagnostic(page: Page) {
  const confirm = page.getByRole('button', { name: '确认计划' });
  const submit = page.getByRole('button', { name: '提交答案' });
  for (let step = 0; step < 8; step += 1) {
    await expect(confirm.or(submit)).toBeVisible();
    if (await confirm.isVisible()) {
      return;
    }
    const radio = page.getByRole('radio').first();
    if (await radio.isVisible()) {
      await radio.check();
    } else {
      await page.locator('#diag-short').fill('先检查 schema 校验与截断。');
    }
    await Promise.all([
      page.waitForResponse(
        (response) =>
          response.url().includes('/diagnostic/answers') ||
          response.url().includes('/plan')
      ),
      submit.click(),
    ]);
  }
  throw new Error('diagnostic did not reach plan confirm');
}

test('product main path', async ({ page }) => {
  const email = `n06_${Date.now()}@example.com`;
  const password = 'password123';

  await page.goto('/zh/register');
  await page.locator('#register-email').fill(email);
  await page.locator('#register-display-name').fill('N06');
  await page.locator('#register-password').fill(password);
  await page.locator('#register-confirm-password').fill(password);
  await page.getByRole('button', { name: '注册', exact: true }).click();
  await expect(page.getByRole('button', { name: '设置画像' })).toBeVisible();

  await page.getByRole('button', { name: '退出登录' }).first().click();
  await page.goto('/zh/login');
  await page.locator('#login-email').fill(email);
  await page.locator('#login-password').fill(password);
  await page.getByRole('button', { name: '登录', exact: true }).click();
  await expect(page.getByRole('button', { name: '设置画像' })).toBeVisible();

  await page.getByRole('button', { name: '设置画像' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('radio', { name: '后端开发者' }).check();
  await dialog.getByRole('button', { name: '保存角色' }).click();
  await expect(dialog.getByText('角色已保存')).toBeVisible();
  await dialog
    .getByPlaceholder('说说你的技术基础、偏好或每周可投入时间…')
    .fill('I use Python and prefer Socratic hints');
  await dialog.getByRole('button', { name: '发送', exact: true }).click();
  const confirm = dialog.getByRole('button', { name: '确认保存整份画像' });
  await expect(confirm).toBeEnabled();
  await confirm.click();
  await expect(dialog.getByText('画像已确认保存')).toBeVisible();
  await dialog.getByRole('button', { name: '关闭' }).click();

  await page.getByRole('link', { name: '学习目标', exact: true }).click();
  await page.locator('#goal-raw-text').fill('Learn LLM API calls');
  await page.getByRole('button', { name: '创建学习目标' }).click();
  await answerClarify(page);
  await answerDiagnostic(page);
  await page.getByRole('button', { name: '确认计划' }).click();
  await expect(page.getByRole('link', { name: '进入课堂' })).toBeVisible();
  await expect(page.getByText('学习进度')).toBeVisible();
  await expect(page.getByText('掌握度')).toHaveCount(0);

  await page.getByRole('link', { name: '进入课堂' }).click();
  await expect(page.getByRole('list', { name: '课堂消息' })).toBeVisible();
  await sendTurn(page, TURN_A);
  await sendTurn(page, TURN_B);
  await expect(page.getByText('学到哪')).toBeVisible();
  await expect(page.getByText('掌握度')).toHaveCount(0);

  await page.getByRole('link', { name: '返回目标详情' }).click();
  await expect(page.getByText('学习进度')).toBeVisible();
  await page.getByRole('link', { name: '进入课堂' }).click();
  const messages = page.getByRole('list', { name: '课堂消息' });
  await expect(messages.getByText(TURN_A, { exact: true }).first()).toBeVisible();
  await expect(messages.getByText(TURN_B, { exact: true }).first()).toBeVisible();
  await expect(page.locator('#classroom-input')).toBeEnabled();
  await expect(page.getByText('无法恢复对话，请重试')).toHaveCount(0);

  await page.getByRole('link', { name: '个人中心', exact: true }).click();
  await expect(page.getByRole('button', { name: '设置画像' })).toBeVisible();
  await expect(page.getByText('掌握度')).toHaveCount(0);
});
