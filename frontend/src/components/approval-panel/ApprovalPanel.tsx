'use client';

import { useTranslations } from 'next-intl';
import type { ClassroomV2Approval } from '@/lib/schemas/classroom-v2';
import { Button, Card, Chip } from '@heroui/react';

type Props = {
  approval: ClassroomV2Approval;
  busy?: boolean;
  onDecide: (decision: 'approve' | 'reject') => void;
};

export function ApprovalPanel({ approval, busy = false, onDecide }: Props) {
  const t = useTranslations('classroom');
  const terminal = approval.status !== 'pending';
  return (
    <Card aria-label={t('approvalRegion')}>
      <Card.Header>
        <Card.Title>{t('approvalTitle')}</Card.Title>
        <Card.Description>{t('approvalBody')}</Card.Description>
      </Card.Header>
      <Card.Content className="grid gap-2">
        <p className="font-mono text-xs break-all text-muted">
          {t('approvalHash', { hash: approval.snapshot_hash })}
        </p>
        <Chip size="sm" variant="soft" role="status">
          {t(`approvalStatus.${approval.status}` as 'approvalStatus.pending')}
        </Chip>
      </Card.Content>
      {terminal ? null : (
        <Card.Footer className="gap-2">
          <Button isDisabled={busy} onPress={() => onDecide('approve')}>
            {t('approvalApprove')}
          </Button>
          <Button
            variant="secondary"
            isDisabled={busy}
            onPress={() => onDecide('reject')}
          >
            {t('approvalReject')}
          </Button>
        </Card.Footer>
      )}
    </Card>
  );
}
