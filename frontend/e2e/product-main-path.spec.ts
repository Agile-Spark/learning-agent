import { expect, type Page, test } from '@playwright/test';

const TURN_A = 'N06-A 超时应该设在客户端。';
const TURN_B = 'N06-B 重试次数要有上限。';

async function sendTurn(page: Page, text: string) {
  const input = page.locator('#classroom-input');
  await input.fill(text);
  const posted = page.waitForResponse(
    (response) =>
      response.url().includes('/classroom/threads/') &&
      response.url().endsWith('/runs') &&
      response.request().method() === 'POST' &&
      response.ok()
  );
  await page.getByRole('button', { name: '发送', exact: true }).click();
  await posted;
  await expect(
    page
      .getByRole('log', { name: '课堂消息' })
      .getByText(text, { exact: true })
      .first()
  ).toBeVisible();
  await expect(input).toHaveValue('');
  await expect(input).toBeEnabled({ timeout: 120_000 });
}

async function answerDiagnostic(page: Page) {
  const confirm = page.getByRole('button', { name: '确认保存' });
  const submit = page.getByRole('button', { name: '提交答案' });
  const finish = page.getByRole('button', { name: '结束并生成' });
  for (let step = 0; step < 8; step += 1) {
    if (await confirm.isVisible()) {
      return;
    }
    const answer = page.locator('#diag-answer');
    if (await answer.isVisible()) {
      await answer.fill('想学习 HTTP API，会写一点 Python。');
      await Promise.all([
        page.waitForResponse(
          (response) =>
            response.url().includes('/diagnostic/answers') &&
            response.request().method() === 'POST'
        ),
        submit.click(),
      ]);
      continue;
    }
    if (await finish.isVisible()) {
      await Promise.all([
        page.waitForResponse((response) =>
          response.url().includes('/diagnostic/finish')
        ),
        finish.click(),
      ]);
    }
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
  await page.getByRole('button', { name: '发送' }).click();
  await answerDiagnostic(page);
  await page.getByRole('button', { name: '确认保存' }).click();
  await expect(page.getByRole('link', { name: '进入课堂' })).toBeVisible();
  await expect(page.getByText('学习进度')).toBeVisible();
  await expect(page.getByText('掌握度')).toHaveCount(0);

  await page.getByRole('link', { name: '进入课堂' }).click();
  await expect(page.getByText('开始提问或打个招呼吧。')).toBeVisible();
  await sendTurn(page, TURN_A);
  await sendTurn(page, TURN_B);
  await expect(page.getByText('学到哪')).toBeVisible();
  await expect(page.getByText('掌握度')).toHaveCount(0);

  await page.getByRole('link', { name: '返回目标详情' }).click();
  await expect(page.getByText('学习进度')).toBeVisible();
  await page.getByRole('link', { name: '进入课堂' }).click();
  const messages = page.getByRole('log', { name: '课堂消息' });
  await expect(
    messages.getByText(TURN_A, { exact: true }).first()
  ).toBeVisible();
  await expect(
    messages.getByText(TURN_B, { exact: true }).first()
  ).toBeVisible();
  await expect(page.locator('#classroom-input')).toBeEnabled();
  await expect(page.getByText('无法恢复对话，请重试')).toHaveCount(0);

  await page.getByRole('button', { name: '账号' }).click();
  await page.getByRole('menuitem', { name: '个人中心', exact: true }).click();
  await expect(page.getByRole('button', { name: '设置画像' })).toBeVisible();
  await expect(page.getByText('掌握度')).toHaveCount(0);
});
