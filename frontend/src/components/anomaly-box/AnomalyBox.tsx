'use client';

import type { ReactNode } from 'react';
import { useTranslations } from 'next-intl';
import { LinkButton } from '@/components/link-button';
import { Button } from '@heroui/react';
import { type AnomalyKind } from './anomaly';
import { AnomalyBoxFrame } from './AnomalyBoxFrame';

export type AnomalyBoxProps = {
  kind: AnomalyKind;
  title?: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  hideAction?: boolean;
  onRetry?: () => void;
  priority?: boolean;
  className?: string;
};

type AnomalyVariantProps = Omit<AnomalyBoxProps, 'kind'>;

export function AnomalyBox({
  kind,
  title,
  description,
  action,
  hideAction = false,
  onRetry,
  priority = false,
  className,
}: AnomalyBoxProps) {
  const t = useTranslations('anomalyBox');
  const copy = anomalyCopy(kind, t);

  return (
    <AnomalyBoxFrame
      action={
        hideAction
          ? undefined
          : (action ?? (
              <DefaultAction
                kind={kind}
                label={copy.action}
                onRetry={onRetry}
              />
            ))
      }
      className={className}
      description={description ?? copy.description}
      kind={kind}
      priority={priority}
      title={title ?? copy.title}
    />
  );
}

function anomalyCopy(
  kind: AnomalyKind,
  t: ReturnType<typeof useTranslations<'anomalyBox'>>
) {
  switch (kind) {
    case '401':
      return {
        title: t('401.title'),
        description: t('401.description'),
        action: t('401.action'),
      };
    case '403':
      return {
        title: t('403.title'),
        description: t('403.description'),
        action: t('403.action'),
      };
    case '404':
      return {
        title: t('404.title'),
        description: t('404.description'),
        action: t('404.action'),
      };
    case '500':
      return {
        title: t('500.title'),
        description: t('500.description'),
        action: t('500.action'),
      };
    case '502':
      return {
        title: t('502.title'),
        description: t('502.description'),
        action: t('502.action'),
      };
    case 'network':
      return {
        title: t('network.title'),
        description: t('network.description'),
        action: t('network.action'),
      };
  }
}

function DefaultAction({
  kind,
  label,
  onRetry,
}: {
  kind: AnomalyKind;
  label: string;
  onRetry?: () => void;
}) {
  if (kind === '401') {
    return <LinkButton href="/login">{label}</LinkButton>;
  }

  if (kind === '403' || kind === '404') {
    return <LinkButton href="/">{label}</LinkButton>;
  }

  return (
    <Button
      onPress={() => {
        if (onRetry) {
          onRetry();
          return;
        }
        window.location.reload();
      }}
    >
      {label}
    </Button>
  );
}

export function Box401(props: AnomalyVariantProps) {
  return <AnomalyBox kind="401" {...props} />;
}

export function Box403(props: AnomalyVariantProps) {
  return <AnomalyBox kind="403" {...props} />;
}

export function Box404(props: AnomalyVariantProps) {
  return <AnomalyBox kind="404" {...props} />;
}

export function Box500(props: AnomalyVariantProps) {
  return <AnomalyBox kind="500" {...props} />;
}

export function Box502(props: AnomalyVariantProps) {
  return <AnomalyBox kind="502" {...props} />;
}

export function BoxNetworkError(props: AnomalyVariantProps) {
  return <AnomalyBox kind="network" {...props} />;
}
