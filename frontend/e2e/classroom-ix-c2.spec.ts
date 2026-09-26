import { expect, type Page, type Route, test } from '@playwright/test';

const GOAL_ID = 'goal_ix_c2';
const THREAD_ID = 'cth_ix_c2';
const SMOOTH_REPLY =
  '这一节先认识 HTTP 请求，再用 requests.get 发送 GET 请求。'.repeat(3);

type MockState = {
  activeRunId: string | null;
  runStatus: 'queued' | 'running' | 'cancel_requested';
  lastSeq: number;
  cancelCalls: number;
  helpCalls: number;
  turnCalls: number;
  threadCalls: number;
  sseCalls: number;
  disconnectFirstSse: boolean;
  completeBeforeResponse: boolean;
  oldCalls: number;
  smoothReply: boolean;
  messages: Array<Record<string, unknown>>;
  approval: { approvalId: string; version: number; status: string } | null;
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
        waiting: state.approval
          ? { kind: 'approval', approval_id: state.approval.approvalId }
          : null,
        messages: state.messages,
        notices: [],
        recent_events: [],
      });
    }
    if (
      path.includes('/classroom/runs/') &&
      path.includes('/approvals/') &&
      method === 'GET'
    ) {
      if (!state.approval) return json(route, { error: { code: 'NOT_FOUND' } }, 404);
      return json(route, {
        approval_id: state.approval.approvalId,
        action_id: 'action_ix_c2',
        snapshot_hash: 'sha256:fixed-snapshot',
        parameter_hash: 'sha256:fixed-params',
        expires_at: new Date(Date.now() + 60_000).toISOString(),
        status: state.approval.status,
        version: state.approval.version,
      });
    }
    if (
      path.includes('/classroom/runs/') &&
      path.endsWith('/decision') &&
      method === 'POST'
    ) {
      if (!state.approval) return json(route, { error: { code: 'NOT_FOUND' } }, 404);
      const body = request.postDataJSON() as { decision: string; expected_version: number };
      if (body.expected_version !== state.approval.version) {
        return json(route, { error: { code: 'CONFLICT_REJECT' } }, 409);
      }
      state.approval.status = body.decision === 'approve' ? 'approved' : 'rejected';
      state.approval.version += 1;
      return json(route, {
        approval_id: state.approval.approvalId,
        action_id: 'action_ix_c2',
        snapshot_hash: 'sha256:fixed-snapshot',
        parameter_hash: 'sha256:fixed-params',
        expires_at: new Date(Date.now() + 60_000).toISOString(),
        status: state.approval.status,
        version: state.approval.version,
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
      state.sseCalls += 1;
      if (state.smoothReply && state.sseCalls === 1) {
        const runId = state.activeRunId;
        const first = SMOOTH_REPLY.slice(0, 36);
        const second = SMOOTH_REPLY.slice(36);
        const payloads = [
          {
            type: 'message.started',
            seq: 3,
            data: { message_id: 'msg_smooth', attempt_no: 0 },
          },
          {
            type: 'message.part.delta',
            seq: 4,
            data: {
              message_id: 'msg_smooth',
              attempt_no: 0,
              offset: 0,
              delta: first,
            },
          },
          {
            type: 'message.part.delta',
            seq: 5,
            data: {
              message_id: 'msg_smooth',
              attempt_no: 0,
              offset: new TextEncoder().encode(first).length,
              delta: second,
            },
          },
          { type: 'run.completed', seq: 6, data: { message: SMOOTH_REPLY } },
        ];
        return route.fulfill({
          status: 200,
          headers: { 'Content-Type': 'text/event-stream' },
          body: payloads
            .map(
              ({ type, seq, data }) =>
                `id: ${seq}\nevent: ${type}\ndata: ${JSON.stringify({
                  event_id: `evt_smooth_${seq}`,
                  thread_id: THREAD_ID,
                  run_id: runId,
                  type,
                  seq,
                  data,
                })}\n\n`
            )
            .join(''),
        });
      }
      if (state.disconnectFirstSse && state.sseCalls === 1) {
        return route.abort('failed');
      }
      return route.fulfill({
        status: 200,
        headers: { 'Content-Type': 'text/event-stream' },
        body: `data: ${JSON.stringify({
          event_id: `evt_sse_${state.sseCalls}`,
          thread_id: THREAD_ID,
          type: 'snapshot_hint',
          seq: state.lastSeq,
        })}\n\n`,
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
      const acceptedRunId = state.activeRunId;
      state.runStatus = 'queued';
      if (state.completeBeforeResponse) {
        state.activeRunId = null;
        state.lastSeq += 2;
      }
      if (state.turnCalls === 1) {
        await new Promise((resolve) => setTimeout(resolve, 250));
      }
      return json(
        route,
        {
          run_id: acceptedRunId,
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
    sseCalls: 0,
    disconnectFirstSse: false,
    completeBeforeResponse: false,
    oldCalls: 0,
    smoothReply: false,
    messages: [],
    approval: null,
  };
}

test('validated reply renders character by character before committed message replaces it', async ({
  page,
}) => {
  const state = createState('run_smooth');
  state.smoothReply = true;
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);

  await page.waitForFunction(
    (fullText) => {
      const text =
        document.querySelector('li.la-bubble-assistant p.text-base')
          ?.textContent ?? '';
      return text.length > 0 && text.length < fullText.length;
    },
    SMOOTH_REPLY,
    { timeout: 15_000 }
  );
  await expect(page.locator('li.la-bubble-assistant')).toHaveCount(1);
  state.activeRunId = null;
  state.lastSeq = 6;
  state.messages.push({
    seq: 6,
    event_id: 'evt_smooth_6',
    type: 'message.committed',
    role: 'assistant',
    run_id: 'run_smooth',
    content: SMOOTH_REPLY,
  });
  await expect(page.locator('li.la-bubble-assistant')).toContainText(
    SMOOTH_REPLY
  );
  await expect(page.locator('li.la-bubble-assistant')).toHaveCount(1);
});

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

test('SSE disconnect reconnects without cancelling the active Run', async ({
  page,
}) => {
  const state = createState('run_active');
  state.disconnectFirstSse = true;
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);

  await expect(page.getByText('实时重连中…')).toBeVisible();
  await expect.poll(() => state.sseCalls, { timeout: 5_000 }).toBeGreaterThan(1);
  await expect(page.getByText('实时已连接')).toBeVisible();
  await expect(page.locator('#classroom-input')).toBeDisabled();
  expect(state.cancelCalls).toBe(0);
  expect(state.oldCalls).toBe(0);
});

test('approval UI is keyboard reachable and submits one CAS decision', async ({
  page,
}) => {
  const state = createState('run_waiting');
  state.runStatus = 'waiting';
  state.approval = { approvalId: 'approval_ix_c2', version: 1, status: 'pending' };
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);

  const region = page.getByRole('region', { name: '课堂审批' });
  await expect(region).toBeVisible();
  await expect(region.getByText('等待你的决定')).toBeVisible();
  const approve = region.getByRole('button', { name: '批准执行' });
  await approve.focus();
  await expect(approve).toBeFocused();
  await approve.click();
  await expect(region.getByText('已批准')).toBeVisible();
  await expect(page.locator('#classroom-input')).toBeDisabled();
});

test('double click on send produces one accepted Run', async ({ page }) => {
  const state = createState(null);
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);
  const input = page.locator('#classroom-input');
  await input.fill('只提交一次');
  await page.getByRole('button', { name: '发送', exact: true }).click({ clickCount: 2, delay: 40 });
  await expect.poll(() => state.turnCalls).toBe(1);
  await expect(input).toBeDisabled();
});

test('completed Run does not remain queued when accept response arrives late', async ({ page }) => {
  const state = createState(null);
  state.completeBeforeResponse = true;
  await installMocks(page, state);
  await page.goto(`/zh/goals/${GOAL_ID}/classroom`);

  const input = page.locator('#classroom-input');
  await input.fill('快速完成的回合');
  await page.getByRole('button', { name: '发送', exact: true }).click();
  await expect.poll(() => state.turnCalls).toBe(1);
  await expect(input).toBeEnabled();
  await expect(page.getByText('排队中')).toHaveCount(0);
});
