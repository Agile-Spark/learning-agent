/**
 * Classroom v2 对齐账本（对照玄武 IMP-5d 短注）。
 * @see docs/initiatives/RELEASE-1.0/specs/玄武-RELEASE-1.0-切片4-IMP5d-API短注.md
 */
export const CLASSROOM_V2_ALIGNMENT = [
  {
    id: 'ALIGN-V2-SNAP',
    path: 'GET /api/v2/classroom/threads/{id}/snapshot',
    need: 'can_send／active_run／last_seq／notices／recent_events',
    status: 'delivered',
  },
  {
    id: 'ALIGN-V2-JOURNAL',
    path: 'GET /api/v2/classroom/threads/{id}/journal?after_seq=',
    need: 'journal 增量 polling',
    status: 'delivered',
  },
  {
    id: 'ALIGN-V2-SSE',
    path: 'GET /api/v2/classroom/threads/{id}/events?after_seq=',
    need: 'SSE；断开≠取消；heartbeat 不推进 seq',
    status: 'delivered',
  },
  {
    id: 'ALIGN-V2-CANCEL',
    path: 'POST /api/v2/classroom/runs/{id}/cancel',
    need: 'cancel_requested ≠ 已停；queued 可直接 cancelled',
    status: 'delivered',
  },
  {
    id: 'ALIGN-V2-RUN-GET',
    path: 'GET /api/v2/classroom/runs/{id}',
    need: 'status／outcome／cancel_requested',
    status: 'delivered',
  },
  {
    id: 'ALIGN-V2-PG',
    path: 'Memory facade → PG UoW',
    need: '生产持久化；本波 Memory 可测',
    status: 'gap',
  },
  {
    id: 'ALIGN-V2-MSG',
    path: 'snapshot.messages 完整投影',
    need: '消息 Parts 仍主要靠 v1 history／journal',
    status: 'partial',
  },
] as const;

export type ClassroomV2AlignmentId =
  (typeof CLASSROOM_V2_ALIGNMENT)[number]['id'];
