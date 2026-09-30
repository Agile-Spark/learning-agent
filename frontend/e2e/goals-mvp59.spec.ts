import { expect, type Page, type Route, test } from '@playwright/test';

const phases = [
  'pending_confirmation',
  'confirmed',
  'studying',
  'completed',
  'archived',
  'deleted',
] as const;
function goal(phase: string) {
  return {
    id: `goal_${phase}`,
    owner_user_id: 'user_mvp59',
    raw_text: `Goal ${phase}`,
    status:
      phase === 'pending_confirmation'
        ? 'draft'
        : phase === 'confirmed' || phase === 'studying'
          ? 'active'
          : phase,
    goal_phase: phase,
    course_version_id: 'personal:1',
    parsed_fields: {},
  };
}
function detail(phase: string) {
  return {
    goal: goal(phase),
    syllabus: null,
    confirmation_summary: 'Confirmed syllabus',
    generation_status: 'locked',
    progress: { done: 1, total: 2, percent: 50 },
    project: { passed: false, status: 'not_started' },
    self_check: {
      version: 1,
      status: 'ready',
      items: [
        {
          id: 'check_1',
          text: 'I can demonstrate the skill',
          checked: false,
          submitted: false,
        },
      ],
      all_submitted: false,
    },
    learning_records: { items: [], next_cursor: null },
    next_step: 'Continue learning',
    readonly_reason: null,
  };
}
function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });
}
async function install(
  page: Page,
  handle: (route: Route, url: URL) => Promise<void> | void
) {
  await page.route('**/api/backend/**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/me'))
      return json(route, {
        user_id: 'user_mvp59',
        display_name: 'Test',
        workspace_id: 'ws',
        setup_complete: true,
        tech_directions: ['backend'],
      });
    await handle(route, url);
  });
}

test('six public phases expose only their allowed goal actions', async ({
  page,
}) => {
  await install(page, (route, url) =>
    url.pathname.endsWith('/goals')
      ? json(route, { items: phases.map(goal), next_cursor: null })
      : json(route, {})
  );
  await page.goto('/en/goals');
  for (const phase of phases) {
    const row = page.getByRole('listitem').filter({
      has: page.getByRole('link', { name: new RegExp(`Goal ${phase}`) }),
    });
    await expect(row).toBeVisible();
    await expect(row.getByRole('button', { name: /Delete/ })).toHaveCount(
      ['pending_confirmation', 'confirmed', 'completed'].includes(phase) ? 1 : 0
    );
    await expect(
      row.getByRole('button', { name: 'Archive', exact: true })
    ).toHaveCount(phase === 'completed' ? 1 : 0);
  }
  await expect(
    page.getByRole('link', { name: /Goal pending_confirmation/ })
  ).toHaveAttribute(
    'href',
    '/en/goals/create?goalId=goal_pending_confirmation'
  );
  const completed = page
    .getByRole('listitem')
    .filter({ has: page.getByRole('link', { name: /Goal completed/ }) });
  await completed.getByRole('button', { name: 'Archive', exact: true }).click();
  await expect(page.getByRole('alertdialog')).toContainText('cannot be undone');
  await page.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(page.getByRole('alertdialog')).toHaveCount(0);
});

test('expired next-page cursor reloads the first page instead of keeping stale pages', async ({
  page,
}) => {
  let firstPages = 0;
  const cursors: Array<string | null> = [];
  await install(page, (route, url) => {
    if (url.pathname.endsWith('/goals')) {
      const cursor = url.searchParams.get('cursor');
      cursors.push(cursor);
      if (cursor)
        return json(
          route,
          {
            error: {
              code: 'CURSOR_EXPIRED',
              message: 'Expired',
              request_id: 'req',
            },
          },
          410
        );
      firstPages += 1;
      return json(route, {
        items: [
          {
            ...goal('confirmed'),
            raw_text: firstPages === 1 ? 'Old goal' : 'Fresh goal',
          },
        ],
        next_cursor: firstPages === 1 ? 'expired-cursor' : null,
      });
    }
    return json(route, {});
  });
  await page.goto('/en/goals');
  await expect(page.getByRole('link', { name: /Old goal/ })).toBeVisible();
  await page.getByRole('button', { name: 'Load more', exact: true }).click();
  await expect(page.getByRole('link', { name: /Fresh goal/ })).toBeVisible();
  await expect(page.getByRole('link', { name: /Old goal/ })).toHaveCount(0);
  await expect(
    page.getByRole('button', { name: 'Load more', exact: true })
  ).toHaveCount(0);
  expect(cursors).toEqual([null, 'expired-cursor', null]);
});

test('classroom entry failure stays on details and can retry; terminal goals are read-only', async ({
  page,
}) => {
  let entries = 0;
  await install(page, (route, url) => {
    const phase = url.pathname.includes('goal_archived')
      ? 'archived'
      : 'confirmed';
    if (url.pathname.endsWith('/classroom/enter')) {
      entries += 1;
      return json(
        route,
        {
          error: {
            code: 'INTERNAL_ERROR',
            message: 'Entry failed',
            request_id: 'req',
          },
        },
        500
      );
    }
    if (url.pathname.endsWith('/detail')) return json(route, detail(phase));
    if (url.pathname.endsWith('/project'))
      return json(
        route,
        {
          error: {
            code: 'NOT_FOUND',
            message: 'Unavailable',
            request_id: 'req',
          },
        },
        404
      );
    if (url.pathname.includes('/goals/')) return json(route, goal(phase));
    return json(route, {});
  });
  await page.goto('/en/goals/goal_confirmed');
  const enter = page.getByRole('button', {
    name: 'Enter classroom',
    exact: true,
  });
  await enter.click();
  await expect(page.getByRole('alert').last()).toBeVisible();
  await expect(page).toHaveURL(/\/goals\/goal_confirmed$/);
  await expect(enter).toBeEnabled();
  await enter.click();
  await expect.poll(() => entries).toBe(2);
  await page.goto('/en/goals/goal_archived');
  await expect(
    page.getByText('This archived goal is read-only.')
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Enter classroom', exact: true })
  ).toHaveCount(0);
  await expect(
    page.getByRole('checkbox', { name: 'I can demonstrate the skill' })
  ).toBeDisabled();
  await expect(
    page.getByRole('button', { name: 'Submit self-checks', exact: true })
  ).toHaveCount(0);
});

test('self-check submission requires selection, preserves it on failure, and uses the current version', async ({
  page,
}) => {
  let submits = 0;
  const payloads: unknown[] = [];
  let submitted = false;
  await install(page, (route, url) => {
    if (
      url.pathname.endsWith('/self-check') &&
      route.request().method() === 'PUT'
    ) {
      submits += 1;
      payloads.push(route.request().postDataJSON());
      if (submits === 1)
        return json(
          route,
          {
            error: {
              code: 'INTERNAL_ERROR',
              message: 'Retry submit',
              request_id: 'req',
            },
          },
          500
        );
      submitted = true;
      return json(route, {
        ...detail('studying').self_check,
        items: [
          {
            id: 'check_1',
            text: 'I can demonstrate the skill',
            checked: true,
            submitted: true,
          },
        ],
        all_submitted: true,
      });
    }
    if (url.pathname.endsWith('/detail')) {
      const value = detail('studying');
      if (submitted) {
        value.self_check.items[0]!.checked = true;
        value.self_check.items[0]!.submitted = true;
        value.self_check.all_submitted = true;
      }
      return json(route, value);
    }
    if (url.pathname.endsWith('/project'))
      return json(
        route,
        {
          error: {
            code: 'NOT_FOUND',
            message: 'Unavailable',
            request_id: 'req',
          },
        },
        404
      );
    return json(route, goal('studying'));
  });
  await page.goto('/en/goals/goal_studying');
  const submit = page.getByRole('button', {
    name: 'Submit self-checks',
    exact: true,
  });
  await expect(submit).toBeDisabled();
  const check = page.getByRole('checkbox', {
    name: 'I can demonstrate the skill',
  });
  await check.focus();
  await check.press('Space');
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(page.getByRole('alert').last()).toBeVisible();
  await expect(check).toBeChecked();
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(
    page.getByText('Self-checks submitted', { exact: true })
  ).toBeVisible();
  expect(payloads).toEqual([
    { expected_version: 1, checked_item_ids: ['check_1'], submit: true },
    { expected_version: 1, checked_item_ids: ['check_1'], submit: true },
  ]);
});
