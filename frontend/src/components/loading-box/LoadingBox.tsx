import { useTranslations } from 'next-intl';
import { Spinner } from '@heroui/react';

export type LoadingBoxProps = {
  label: React.ReactNode;
};

export function LoadingBox(props: LoadingBoxProps) {
  const t = useTranslations('loadingBox');

  return (
    <div className="flex h-full items-center justify-center">
      <p className="flex items-center gap-2 text-sm text-muted" role="status">
        <Spinner size="sm" />
        {props.label || t('label')}
      </p>
    </div>
  );
}
