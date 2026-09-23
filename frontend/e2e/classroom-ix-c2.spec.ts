/**
 * IMP-11 · IX-C2「先停再求助」E2E（route mock，不依赖真模型／Fake 后端业务态）
 *
 * 前置：`yarn dev` 可复用 3000；本文件自行 mock `/api/backend*` 与 `/api/backend-v2*`。
 * 运行：`yarn test:e2e:product e2e/classroom-ix-c2.spec.ts`
 */
import { expect, type Page, type Route, test } from '@playwright/test';

const GOAL_ID = 'goal_ix_c2';
const THREAD_ID = 'thr_ix_c2';
const RUN_ID = 'run_ix_c2_active';

type MockState = {
  /** Snapshot active run; null = slot released. */
  activeRun: {
    run_id: string;
    status:
      | 'queued'
      | 'running'
      | 'waiting'
      | 'cancel_requested'
      | 'succeeded'
      | 'failed'
      | 'cancelled'
      | 'recovering';
    cancel_requested?: boolean;
  } | null;
  canSend: boolean;
  cancelCalls: number;
  helpCalls: number;
  lastCancelStatus: string | null;
};

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });
}

function threadBody() {
  return {
    id: THREAD_ID,
    goal_id: GOAL_ID,
    phase: 'TEACHING',
    current_node_id: 'n1',
    intensity: 'hint',
    dial: 0.4,
    script_level: 'L1',
    help_pending_retest: false,
    opening_message: '欢迎来到课堂（IX-C2 夹具）。',
    lesson_script: '本节课稿：先停再求助。',
    learning_progress: {
      current_node_id: 'n1',
      current_node_title: '节点一',
      phase: 'TEACHING',
      completed_count: 0,
      total_count: 1,
      projection: 'path_index_v1',
    },
  };
}

function snapshotBody(state: MockState) {
  return {
    thread_id: THREAD_ID,
    goal_id: GOAL_ID,
    curriculum_version: 'cv1',
    business_version: 1,
    last_seq: 3,
    can_send: state.canSend,
    can_send_block_reason: state.canSend ? null : 'RUN_IN_FLIGHT',
    active_run: state.activeRun
      ? {
          run_id: state.activeRun.run_id,
          status: state.activeRun.status,
          outcome: null,
          original_task_completed: null,
          task_semantics: 'general_tutor',
          attempt_no: 0,
          cancel_requested: Boolean(state.activeRun.cancel_requested),
        }
      : null,
    messages: [],
    notices: [],
    draft: null,
    waiting: null,
    recent_events: [],
  };
}

async function installClassroomMocks(
  page: Page,
  state: MockState,
  options: { cancelStatus?: 'cancelled' | 'cancel_requested' } = {}
) {
  const cancelStatus = options.cancelStatus ?? 'cancelled';

  await page.route('**/api/backend/**', async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    const method = req.method();

    if (path.endsWith('/me') && method === 'GET') {
      return json(route, {
        user_id: 'user_ix_c2',
        display_name: 'IX-C2',
        email: 'ix_c2@example.com',
        workspace_id: 'ws_ix_c2',
        setup_complete: true,
        tech_directions: ['backend'],
      });
    }

    if (path.includes(`/goals/${GOAL_ID}`) && !path.includes('/classroom')) {
      if (path.endsWith(`/goals/${GOAL_ID}`) && method === 'GET') {
        return json(route, {
          id: GOAL_ID,
          owner_user_id: 'user_ix_c2',
          raw_text: 'IX-C2 先停再求助夹具目标',
          status: 'active',
          course_version_id: 'cv1',
          parsed_fields: {},
          plan_json: null,
          learning_progress: {
            current_node_id: 'n1',
            current_node_title: '节点一',
            phase: 'TEACHING',
            completed_count: 0,
            total_count: 1,
            projection: 'path_index_v1',
          },
        });
      }
      if (path.endsWith('/plan') && method === 'GET') {
        return json(route, {
          goal_id: GOAL_ID,
          goal_status: 'active',
          phase: 'active',
          plan: {
            title: 'IX-C2 课纲',
            nodes: [
              {
                node_id: 'n1',
                order: 1,
                title: '节点一',
                lesson_script: '本节课稿：先停再求助。',
              },
            ],
            completion_project: '完成一次求助路径演练',
          },
          confirmable: false,
          request_id: 'req_plan_ix_c2',
          course_version_id: 'cv1',
        });
      }
    }

    if (
      path.endsWith(`/goals/${GOAL_ID}/classroom/thread`) &&
      method === 'POST'
    ) {
      return json(route, threadBody());
    }

    if (
      path.includes(`/classroom/threads/${THREAD_ID}`) &&
      !path.includes('/actions/')
    ) {
      if (path.endsWith(`/threads/${THREAD_ID}`) && method === 'GET') {
        return json(route, threadBody());
      }
      if (path.includes('/history') && method === 'GET') {
        return json(route, {
          thread_id: THREAD_ID,
          phase: 'TEACHING',
          current_node_id: 'n1',
          events: [
            {
              event_id: 'evt_open',
              seq: 1,
              type: 'assistant_message',
              occurred_at: '2026-09-23T00:00:00Z',
              data: { text: '老师正在生成回答…' },
            },
          ],
          has_more: false,
          request_id: 'req_hist_ix_c2',
        });
      }
      if (path.includes('/events') && method === 'GET') {
        return route.fulfill({
          status: 200,
          headers: {
            'Content-Type': 'text/event-stream',
            'Cache-Control': 'no-cache',
          },
          body: ': keepalive\n\n',
        });
      }
    }

    if (path.includes('/actions/help') && method === 'POST') {
      state.helpCalls += 1;
      state.activeRun = null;
      state.canSend = true;
      return json(route, {
        thread_id: THREAD_ID,
        intensity: 'explain',
        dial: 0.2,
        script_level: 'L1',
        help_pending_retest: true,
        reason_codes: ['explicit_help'],
        checkpoint_ref: null,
        phase: 'TEACHING',
        request_id: `req_help_${state.helpCalls}`,
        force_action: 'explain',
      });
    }

    // Unrelated backend calls: soft-ok empty-ish
    if (method === 'GET') {
      return json(route, {});
    }
    return json(route, { ok: true });
  });

  await page.route('**/api/backend-v2/**', async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    const method = req.method();

    if (path.includes(`/threads/${THREAD_ID}/snapshot`) && method === 'GET') {
      return json(route, snapshotBody(state));
    }

    if (path.includes(`/threads/${THREAD_ID}/journal`) && method === 'GET') {
      return json(route, {
        thread_id: THREAD_ID,
        last_seq: 3,
        after_seq: 0,
        events: [],
      });
    }

    if (path.includes(`/threads/${THREAD_ID}/events`) && method === 'GET') {
      return route.fulfill({
        status: 200,
        headers: {
          'Content-Type': 'text/event-stream',
          'Cache-Control': 'no-cache',
        },
        body: ': keepalive\n\n',
      });
    }

    if (
      path.includes(`/runs/${RUN_ID}/cancel`) &&
      method === 'POST'
    ) {
      state.cancelCalls += 1;
      state.lastCancelStatus = cancelStatus;
      if (cancelStatus === 'cancelled') {
        state.activeRun = null;
        state.canSend = true;
      } else {
        state.activeRun = {
          run_id: RUN_ID,
          status: 'cancel_requested',
          cancel_requested: true,
        };
        state.canSend = false;
      }
      return json(route, {
        run_id: RUN_ID,
        thread_id: THREAD_ID,
        status: cancelStatus,
        cancel_requested: cancelStatus === 'cancel_requested',
        replayed: false,
      });
    }

    if (path.includes(`/runs/${RUN_ID}`) && method === 'GET') {
      return json(route, {
        run_id: RUN_ID,
        thread_id: THREAD_ID,
        status: state.activeRun?.status ?? 'cancelled',
        outcome: null,
        cancel_requested: Boolean(state.activeRun?.cancel_requested),
      });
    }

    if (path.includes(`/threads/${THREAD_ID}`) && method === 'GET') {
      return json(route, {
        thread_id: THREAD_ID,
        goal_id: GOAL_ID,
        curriculum_version: 'cv1',
        business_version: 1,
        active_run_id: state.activeRun?.run_id ?? null,
        event_head: 3,
      });
    }

    return json(route, { ok: true });
  });
}

async function openClassroomWithActiveRun(page: Page, state: MockState) {
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);
  await expect(page.getByRole('list', { name: '课堂消息' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: '仍在生成' })).toBeVisible();
  await expect(page.locator('#classroom-input')).toBeDisabled();
  await expect(page.getByText('回答进行中，暂时不能发送')).toBeVisible();
  // 求助可用但走引导（非直接发）；Stop 可见
  await expect(page.getByRole('button', { name: '求助', exact: true })).toBeEnabled();
  await expect(page.getByRole('button', { name: '停止', exact: true })).toBeVisible();
  expect(state.helpCalls).toBe(0);
}

test.describe('IX-C2 先停再求助（IMP-11）', () => {
  test('Ghost「取消」回到原态、不发求助／不发 cancel', async ({ page }) => {
    const state: MockState = {
      activeRun: { run_id: RUN_ID, status: 'running' },
      canSend: false,
      cancelCalls: 0,
      helpCalls: 0,
      lastCancelStatus: null,
    };
    await installClassroomMocks(page, state);
    await openClassroomWithActiveRun(page, state);

    await page.getByRole('button', { name: '求助', exact: true }).click();

    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await expect(page.getByRole('dialog')).toHaveCount(1);
    await expect(
      dialog.getByRole('heading', { name: '要先停止当前回答，才能求助' })
    ).toBeVisible();
    await expect(
      dialog.getByRole('button', { name: '停止并求助', exact: true })
    ).toBeVisible();
    await expect(
      dialog.getByRole('button', { name: '取消', exact: true })
    ).toBeVisible();

    await dialog.getByRole('button', { name: '取消', exact: true }).click();
    await expect(dialog).toHaveCount(0);

    expect(state.cancelCalls).toBe(0);
    expect(state.helpCalls).toBe(0);
    await expect(page.locator('#classroom-input')).toBeDisabled();
    await expect(
      page.getByRole('status').filter({ hasText: '仍在生成' })
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: '停止', exact: true })
    ).toBeVisible();
  });

  test('确认「停止并求助」→ cancel → 自动 request_help（可观察 UI）', async ({
    page,
  }) => {
    const state: MockState = {
      activeRun: { run_id: RUN_ID, status: 'running' },
      canSend: false,
      cancelCalls: 0,
      helpCalls: 0,
      lastCancelStatus: null,
    };
    await installClassroomMocks(page, state, { cancelStatus: 'cancelled' });
    await openClassroomWithActiveRun(page, state);

    await page.getByRole('button', { name: '求助', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await expect(page.getByRole('dialog')).toHaveCount(1);

    const cancelDone = page.waitForResponse(
      (res) =>
        res.request().method() === 'POST' &&
        res.url().includes(`/runs/${RUN_ID}/cancel`) &&
        res.ok()
    );
    const helpDone = page.waitForResponse(
      (res) =>
        res.request().method() === 'POST' &&
        res.url().includes('/actions/help') &&
        res.ok()
    );

    await dialog.getByRole('button', { name: '停止并求助', exact: true }).click();

    await cancelDone;
    await helpDone;

    expect(state.cancelCalls).toBe(1);
    expect(state.lastCancelStatus).toBe('cancelled');
    expect(state.helpCalls).toBe(1);

    await expect(
      page.getByText('已触发求助：强度切换为讲解，等待老师下一轮回复。')
    ).toBeVisible();
    await expect(page.getByRole('dialog')).toHaveCount(0);

    // 占用释放后发送恢复（对齐 IX-A6／M8 可观察句）
    await expect(page.locator('#classroom-input')).toBeEnabled({
      timeout: 10_000,
    });
    await expect(page.getByText('回答进行中，暂时不能发送')).toHaveCount(0);
    await expect(page.getByRole('button', { name: '求助', exact: true })).toBeEnabled();
  });
});
