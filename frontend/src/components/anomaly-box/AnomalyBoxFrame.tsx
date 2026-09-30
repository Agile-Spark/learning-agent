import type { ReactNode } from 'react';
import Image from 'next/image';
import { cn } from '@heroui/react';
import { anomalyImages, type AnomalyKind } from './anomaly';

export type AnomalyBoxFrameProps = {
  kind: AnomalyKind;
  title: ReactNode;
  description: ReactNode;
  action?: ReactNode;
  priority?: boolean;
  className?: string;
};

export function AnomalyBoxFrame({
  kind,
  title,
  description,
  action,
  priority = false,
  className,
}: AnomalyBoxFrameProps) {
  const image = anomalyImages[kind];

  return (
    <section
      className={cn(
        'flex h-full min-h-80 flex-col items-center justify-center px-6 py-10 text-center',
        className
      )}
      data-kind={kind}
      data-slot="anomaly-box"
      role="alert"
    >
      <Image
        alt=""
        className="h-56 w-auto max-w-full object-contain"
        height={image.height}
        priority={priority}
        sizes="280px"
        src={image.src}
        width={image.width}
        loading="eager"
      />
      <h2 className="mt-2 text-xl font-semibold tracking-tight text-foreground">
        {title}
      </h2>
      <p className="mt-2 max-w-sm text-sm leading-6 text-pretty text-muted">
        {description}
      </p>
      {action ? <div className="mt-6">{action}</div> : null}
    </section>
  );
}
