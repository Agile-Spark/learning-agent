import { describe, expect, it } from 'vitest';
import {
  badgeCatalogItemSchema,
  badgeEarnedItemSchema,
  badgesResponseSchema,
  pendingCatalogItems,
} from '@/lib/schemas/badges';
import {
  firstAvailableStage,
  projectResponseSchema,
  projectStageSubmitResponseSchema,
} from '@/lib/schemas/project';

describe('badges schemas', () => {
  it('解析已获徽章与目录', () => {
    const parsed = badgesResponseSchema.parse({
      earned: [
        {
          id: 'baw_1',
          badge_code: 'badge_stage_draft_delivery',
          title: '阶段完成：草稿交付',
          description: '完成草稿交付阶段',
          kind: 'stage_completed',
          earned_at: '2026-09-17T00:00:00Z',
          goal_id: 'goal_1',
          theme: 'C1',
        },
      ],
      catalog: [
        {
          badge_code: 'badge_stage_draft_delivery',
          title: '阶段完成：草稿交付',
          description: '完成草稿交付阶段',
          kind: 'stage_completed',
          unlock_hint: '通过草稿交付',
          unlocked: true,
        },
        {
          badge_code: 'badge_course_c2_completed',
          title: '课程完成：C2 RAG',
          description: '完成 C2 完成项目全部阶段（课程完成，非技能掌握跳过）。',
          kind: 'course_completed',
          unlock_hint: '锁定 C2 课纲的目标项目全部阶段通过。',
          unlocked: false,
        },
      ],
    });
    expect(parsed.earned).toHaveLength(1);
    expect(parsed.earned[0]?.kind).toBe('stage_completed');
    expect(pendingCatalogItems(parsed.catalog)).toHaveLength(1);
    expect(pendingCatalogItems(parsed.catalog)[0]?.badge_code).toBe(
      'badge_course_c2_completed'
    );
  });

  it('earned description 缺省为空串', () => {
    const item = badgeEarnedItemSchema.parse({
      id: 'baw_2',
      badge_code: 'badge_course_c1_completed',
      title: '课程完成：C1',
      kind: 'course_completed',
      earned_at: '2026-09-17T01:00:00Z',
    });
    expect(item.description).toBe('');
  });

  it('catalog unlocked 缺省为 false', () => {
    const item = badgeCatalogItemSchema.parse({
      badge_code: 'badge_stage_acceptance',
      title: '阶段完成：验收通过',
      description: '完成验收',
      kind: 'stage_completed',
      unlock_hint: '通过验收',
    });
    expect(item.unlocked).toBe(false);
  });
});

describe('project schemas', () => {
  it('解析项目快照', () => {
    const parsed = projectResponseSchema.parse({
      project_id: 'proj_1',
      goal_id: 'goal_1',
      course_version_id: 'course_c1_v0',
      theme: 'C1',
      title: 'C1 完成项目',
      completion_project: '技术问答助手',
      status: 'in_progress',
      progress: { stages_total: 2, stages_completed: 0, percent: 0 },
      stages: [
        {
          id: 'pstg_1',
          stage_code: 'draft_delivery',
          order: 1,
          title: '草稿交付',
          rubric_ref: 'rub_draft',
          status: 'available',
          required_checklist: ['has_artifact_link', 'self_checked'],
        },
        {
          id: 'pstg_2',
          stage_code: 'acceptance',
          order: 2,
          title: '验收通过',
          rubric_ref: 'rub_accept',
          status: 'locked',
        },
      ],
      created_at: '2026-09-17T00:00:00Z',
      updated_at: '2026-09-17T00:00:00Z',
    });
    expect(firstAvailableStage(parsed.stages)?.stage_code).toBe(
      'draft_delivery'
    );
    expect(parsed.stages[0]?.min_artifact_refs).toBe(1);
  });

  it('解析阶段提交响应含徽章', () => {
    const parsed = projectStageSubmitResponseSchema.parse({
      project_id: 'proj_1',
      goal_id: 'goal_1',
      course_version_id: 'course_c1_v0',
      theme: 'C1',
      title: 'C1 完成项目',
      completion_project: '技术问答助手',
      status: 'in_progress',
      progress: { stages_total: 2, stages_completed: 1, percent: 50 },
      stages: [],
      created_at: '2026-09-17T00:00:00Z',
      updated_at: '2026-09-17T00:10:00Z',
      acceptance: { passed: true, reason_codes: [] },
      badges_awarded: [
        {
          id: 'baw_1',
          badge_code: 'badge_stage_draft_delivery',
          title: '阶段完成：草稿交付',
          kind: 'stage_completed',
          earned_at: '2026-09-17T00:10:00Z',
        },
      ],
      events: {
        project_stage_completed_id: 'evt_1',
        badge_awarded_ids: ['evt_2'],
      },
    });
    expect(parsed.acceptance.passed).toBe(true);
    expect(parsed.badges_awarded).toHaveLength(1);
  });
});
