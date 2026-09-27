'use client';

import type { CSSProperties, ReactNode } from 'react';
import React, { useId, useMemo } from 'react';
import type { TextShimmerRenderProps } from '@/components/text-shimmer/text-shimmer.styles';
import { textShimmerVariants } from '@/components/text-shimmer/text-shimmer.styles';
import { composeSlotClassName } from '@/components/utils/compose';
import { dom } from '@heroui/react';

interface TextShimmerProps<
  E extends keyof React.JSX.IntrinsicElements = 'span',
> extends TextShimmerRenderProps<E> {
  children: ReactNode;
  className?: string;
}

const TextShimmer = <E extends keyof React.JSX.IntrinsicElements = 'span'>({
  children,
  className,
  ...props
}: TextShimmerProps<E> &
  Omit<React.JSX.IntrinsicElements[E], keyof TextShimmerProps<E>>) => {
  const slots = useMemo(() => textShimmerVariants(), []);
  const textId = `text-shimmer-${useId().replaceAll(':', '')}`;
  const highlightStyle = {
    '--_firefox-mask': `-moz-element(#${textId})`,
  } as CSSProperties;

  return (
    <dom.span
      className={composeSlotClassName(slots?.base, className)}
      data-slot="text-shimmer"
      {...(props as object)}
    >
      <span className={slots.text()} data-slot="text-shimmer-text" id={textId}>
        {children}
      </span>
      <span
        inert
        aria-hidden="true"
        className={slots.highlight()}
        data-slot="text-shimmer-highlight"
        style={highlightStyle}
      >
        {children}
      </span>
    </dom.span>
  );
};

export { TextShimmer };
export type { TextShimmerProps };
