import { expect, test } from '@playwright/test';

test('account artwork can be selected and advances automatically', async ({
  page,
}) => {
  await page.clock.install();
  await page.goto('/en/login');

  const artwork = page.getByRole('complementary', {
    name: 'Learning journey highlights',
  });
  await expect(
    artwork.getByRole('heading', { name: 'Start with a goal' })
  ).toBeVisible();

  await artwork.getByRole('button', { name: 'Show slide 3' }).click();
  await expect(
    artwork.getByRole('heading', { name: 'Put learning into practice' })
  ).toBeVisible();
  await expect(
    artwork.getByRole('button', { name: 'Show slide 3' })
  ).toHaveAttribute('aria-current', 'true');

  await page.mouse.move(0, 0);
  await artwork.getByRole('button', { name: 'Show slide 3' }).blur();
  await page.clock.runFor(6000);
  await expect(
    artwork.getByRole('heading', { name: 'Start with a goal' })
  ).toBeVisible();
});

test('reduced motion stops automatic rotation', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.clock.install();
  await page.goto('/en/login');

  const artwork = page.getByRole('complementary', {
    name: 'Learning journey highlights',
  });
  await page.clock.runFor(12000);
  await expect(
    artwork.getByRole('heading', { name: 'Start with a goal' })
  ).toBeVisible();
});

test('small screens keep the account form visible', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/en/login');

  await expect(
    page.getByRole('button', { name: 'Log in', exact: true }).last()
  ).toBeVisible();
  await expect(
    page.getByRole('complementary', { name: 'Learning journey highlights' })
  ).toBeHidden();
});

test('account card and brand follow light and dark themes', async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/en/login');

  const card = page
    .getByRole('complementary', { name: 'Learning journey highlights' })
    .locator('..');
  const brand = page
    .getByRole('main')
    .getByRole('link', { name: 'LearnBuddy' });
  const colors = async () => ({
    background: await card.evaluate(
      (element) => getComputedStyle(element).backgroundColor
    ),
    foreground: await brand.evaluate(
      (element) => getComputedStyle(element).color
    ),
  });

  const light = await colors();
  expect(light.foreground).not.toBe(light.background);

  await page.getByRole('button', { name: 'Switch to dark' }).first().click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  const dark = await colors();
  expect(dark.foreground).not.toBe(dark.background);
  expect(dark.background).not.toBe(light.background);
  expect(dark.foreground).not.toBe(light.foreground);

  await page.getByRole('button', { name: 'Switch to light' }).first().click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  expect(await colors()).toEqual(light);
});

test('dark account forms keep every field distinct from its panel', async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: 'dark' });

  for (const route of ['/en/login', '/en/register']) {
    await page.goto(route);
    const panelBackground = await page
      .locator('[data-account-frame] section')
      .evaluate((element) => getComputedStyle(element).backgroundColor);
    const fields = page.locator(
      '[data-account-frame] .input, [data-account-frame] .input-group'
    );
    await expect(fields.first()).toBeVisible();

    for (const field of await fields.all()) {
      const style = await field.evaluate((element) => {
        const computed = getComputedStyle(element);
        return {
          background: computed.backgroundColor,
          borderWidth: computed.borderTopWidth,
        };
      });
      expect(style.borderWidth).toBe('1px');
      expect(style.background).not.toBe(panelBackground);
    }
  }
});

test('account routes omit site header and footer', async ({ page }) => {
  for (const route of [
    '/login',
    '/register',
    '/reset-password',
    '/en/login',
    '/en/register',
    '/en/reset-password',
  ]) {
    await page.goto(route);
    await expect(page.locator('[data-slot="app-layout-header"]')).toHaveCount(
      0
    );
    await expect(page.locator('[data-slot="app-layout-footer"]')).toHaveCount(
      0
    );
    await expect(page.locator('[data-account-frame] > header')).toBeVisible();
    await expect(
      page.locator('[data-account-frame] > header button')
    ).toHaveCount(2);
  }
});

test('site header stays hidden when moving from login to register', async ({
  page,
}) => {
  await page.goto('/en/login');
  await page.getByRole('button', { name: 'Sign up' }).click();

  await expect(page).toHaveURL(/\/en\/register$/);
  await expect(page.locator('[data-slot="app-layout-header"]')).toHaveCount(0);
  await expect(page.locator('[data-slot="app-layout-footer"]')).toHaveCount(0);
});

test('account card and title stay in place when opening registration', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1237, height: 900 });
  await page.goto('/en/login');
  await page.evaluate(() => document.fonts.ready);
  const card = page.locator('[data-account-frame] > div');
  const title = page.getByRole('link', { name: 'LearnBuddy' });
  await expect(page.getByRole('button', { name: 'Sign up' })).toBeVisible();
  const initialCard = await card.boundingBox();
  const initialTitle = await title.boundingBox();

  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(page).toHaveURL(/\/en\/register$/);
  await expect(page.getByRole('button', { name: 'Send code' })).toBeVisible();

  expect((await card.boundingBox())?.y).toBe(initialCard?.y);
  expect((await card.boundingBox())?.height).toBe(initialCard?.height);
  expect((await title.boundingBox())?.y).toBe(initialTitle?.y);
});

test('site header and footer remain on the home page', async ({ page }) => {
  await page.goto('/en');
  await expect(page.locator('[data-slot="app-layout-header"]')).toBeVisible();
  await expect(page.locator('[data-slot="app-layout-footer"]')).toBeVisible();
});
