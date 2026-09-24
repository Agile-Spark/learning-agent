import { expect, type Page, type Route, test } from '@playwright/test';

const GOAL_ID = 'goal_ix_c2';
const THREAD_ID = 'cth_ix_c2';

type MockState = {
  activeRunId: string | null;
  runStatus: 'queued' | 'running' | 'cancel_requested';
  lastSeq: number;
  cancelCalls: number;
  helpCalls: number;
  turnCalls: number;
  threadCalls: number;
  oldCalls: number;
  messages: Array<Record<string, unknown>>;
};

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });
}

async function installMocks(page: Page, state: MockState) {
  await page.route('**/api/backend-v2/**', async (route) => {
    state.oldCalls += 1;
    await json(route, { error: { code: 'GONE' } }, 410);
  });

  await page.route('**/api/backend/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();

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
    if (path.endsWith(`/goals/${GOAL_ID}`) && method === 'GET') {
      return json(route, {
        id: GOAL_ID,
        owner_user_id: 'user_ix_c2',
        raw_text: '可恢复课堂',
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
    if (path.endsWith(`/goals/${GOAL_ID}/plan`) && method === 'GET') {
      return json(route, {
        goal_id: GOAL_ID,
        goal_status: 'active',
        phase: 'active',
        plan: {
          title: '课堂课纲',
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
        request_id: 'req_plan',
        course_version_id: 'cv1',
      });
    }
    if (path.endsWith('/classroom/threads') && method === 'POST') {
      state.threadCalls += 1;
      return json(
        route,
        {
          thread_id: THREAD_ID,
          goal_id: GOAL_ID,
          curriculum_version: 'cv1',
          business_version: 0,
          active_run_id: state.activeRunId,
          event_head: state.lastSeq,
        },
        201
      );
    }
    if (path.endsWith(`/threads/${THREAD_ID}/snapshot`) && method === 'GET') {
      return json(route, {
        thread_id: THREAD_ID,
        goal_id: GOAL_ID,
        curriculum_version: 'cv1',
        business_version: 0,
        last_seq: state.lastSeq,
        can_send: !state.activeRunId,
        active_run: state.activeRunId
          ? {
              run_id: state.activeRunId,
              status: state.runStatus,
              attempt_no: 0,
              cancel_requested: state.runStatus === 'cancel_requested',
            }
          : null,
        messages: [],
        notices: [],
        recent_events: [],
      });
    }
    if (path.endsWith(`/threads/${THREAD_ID}/messages`) && method === 'GET') {
      return json(route, {
        thread_id: THREAD_ID,
        last_seq: state.lastSeq,
        before_seq: state.lastSeq + 1,
        has_more: false,
        messages: state.messages,
      });
    }
    if (path.endsWith(`/threads/${THREAD_ID}/events`) && method === 'GET') {
      return route.fulfill({
        status: 200,
        headers: { 'Content-Type': 'text/event-stream' },
        body: ': heartbeat\n\n',
      });
    }
    if (path.endsWith(`/threads/${THREAD_ID}/runs`) && method === 'POST') {
      const body = request.postDataJSON() as {
        intent: string;
        input?: { text?: string };
      };
      if (body.intent === 'request_help') {
        state.helpCalls += 1;
      } else {
        state.turnCalls += 1;
        state.messages.push({
          seq: state.lastSeq + 1,
          event_id: `evt_turn_${state.turnCalls}`,
          type: 'message.accepted',
          role: 'user',
          content: body.input?.text,
        });
      }
      state.lastSeq += 1;
      state.activeRunId = `run_${state.lastSeq}`;
      state.runStatus = 'queued';
      return json(
        route,
        {
          run_id: state.activeRunId,
          thread_id: THREAD_ID,
          status: 'queued',
          task_semantics: 'general_tutor',
          attempt_no: 0,
          replayed: false,
        },
        202
      );
    }
    if (
      path.includes('/classroom/runs/') &&
      path.endsWith('/cancel') &&
      method === 'POST'
    ) {
      state.cancelCalls += 1;
      const runId = state.activeRunId;
      state.activeRunId = null;
      state.lastSeq += 1;
      return json(route, {
        run_id: runId,
        thread_id: THREAD_ID,
        status: 'cancelled',
        cancel_requested: false,
        replayed: false,
      });
    }
    return json(route, { error: { code: 'NOT_FOUND' } }, 404);
  });
}

function createState(activeRunId: string | null): MockState {
  return {
    activeRunId,
    runStatus: 'running',
    lastSeq: activeRunId ? 2 : 0,
    cancelCalls: 0,
    helpCalls: 0,
    turnCalls: 0,
    threadCalls: 0,
    oldCalls: 0,
    messages: [],
  };
}

test('reentry restores the active Run; explicit stop releases the slot', async ({
  page,
}) => {
  const state = createState('run_active');
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);

  await expect(page.getByText('本节课稿：先停再求助。')).toBeVisible();
  await expect(page.getByText('节点一')).toBeVisible();
  await expect(page.locator('#classroom-input')).toBeDisabled();
  await page.reload();
  await expect(page.locator('#classroom-input')).toBeDisabled();
  await page.getByRole('button', { name: '停止', exact: true }).click();
  await expect(page.locator('#classroom-input')).toBeEnabled();

  await page.locator('#classroom-input').fill('我想继续学习');
  await page.getByRole('button', { name: '发送', exact: true }).click();
  await expect(page.locator('#classroom-input')).toBeDisabled();
  expect(state.threadCalls).toBeGreaterThanOrEqual(2);
  expect(state.cancelCalls).toBe(1);
  expect(state.turnCalls).toBe(1);
  expect(state.oldCalls).toBe(0);
});

test('stop then help accepts one help Run after terminal cancellation', async ({
  page,
}) => {
  const state = createState('run_active');
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);
  await expect(page.locator('#classroom-input')).toBeDisabled();

  await page.getByRole('button', { name: '求助', exact: true }).click();
  await page.getByRole('button', { name: '停止并求助' }).click();
  await expect.poll(() => state.helpCalls).toBe(1);
  await expect(page.locator('#classroom-input')).toBeDisabled();
  expect(state.cancelCalls).toBe(1);
  expect(state.oldCalls).toBe(0);
});
