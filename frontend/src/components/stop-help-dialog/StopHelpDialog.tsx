'use client';

import { useTranslations } from 'next-intl';
import { Button, Modal } from '@heroui/react';

type Props = {
  open: boolean;
  mode: 'stop_then_help' | 'race_finished';
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

/**
 * IX-C2 single path: one explanation layer (not triple dialogs).
 * Primary =「停止并求助」or race「仍要求助」; Ghost cancel returns to prior state.
 */
export function StopHelpDialog({
  open,
  mode,
  busy = false,
  onConfirm,
  onCancel,
}: Props) {
  const t = useTranslations('classroom');
  const title =
    mode === 'race_finished' ? t('helpRaceTitle') : t('helpStopGuideTitle');
  const body =
    mode === 'race_finished' ? t('helpRaceBody') : t('helpStopGuideBody');
  const primary =
    mode === 'race_finished' ? t('helpRaceConfirm') : t('helpStopAndAsk');

  return (
    <Modal.Backdrop
      isOpen={open}
      onOpenChange={(next) => {
        if (!next) {
          onCancel();
        }
      }}
    >
      <Modal.Container>
        <Modal.Dialog>
          <Modal.Header>
            <Modal.Heading>{title}</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            <p className="text-sm text-muted">{body}</p>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" isDisabled={busy} onPress={onCancel}>
              {t('helpStopCancel')}
            </Button>
            <Button isPending={busy} onPress={onConfirm}>
              {busy ? t('helping') : primary}
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
