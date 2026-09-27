'use client';

import type { ComponentPropsWithRef, ReactNode } from 'react';
import { use, useEffect, useMemo, useRef } from 'react';
import { OverlayTriggerStateContext } from 'react-aria-components/Dialog';
import {
  OverlayArrow as OverlayArrowPrimitive,
  Popover as PopoverPrimitive,
} from 'react-aria-components/Popover';
import { PreviewTrigger } from 'react-aria-components/PreviewTrigger';
import { hoverCardVariants } from '@/components/hover-card/hover-card.styles';
import {
  composeSlotClassName,
  composeTwRenderProps,
} from '@/components/utils/compose';
import { useFocusable } from '@react-aria/interactions';
import { mergeProps, mergeRefs } from '@react-aria/utils';

const slots = hoverCardVariants();

// ---- Types ----

export interface HoverCardRootProps {
  children: ReactNode;
  /** Time in ms before the hover card closes after pointer/focus leave. @default 300 */
  closeDelay?: number;
  /** Default open state (uncontrolled). */
  defaultOpen?: boolean;
  /** Whether the hover card is disabled and never opens. */
  isDisabled?: boolean;
  /** Callback when open state changes. */
  onOpenChange?: (open: boolean) => void;
  /** Controlled open state. */
  open?: boolean;
  /** Time in ms before the hover card opens after hover. @default 700 */
  openDelay?: number;
}

export interface HoverCardTriggerProps extends ComponentPropsWithRef<'span'> {}

/**
 * Open state lives on the root. Passing `isOpen` or `defaultOpen` here would detach the popover
 * from the trigger's state, and `onOpenChange` would never fire, so they are surfaced on the root.
 */
export interface HoverCardContentProps extends Omit<
  ComponentPropsWithRef<typeof PopoverPrimitive>,
  'defaultOpen' | 'isOpen' | 'onOpenChange' | 'triggerRef'
> {}

export interface HoverCardArrowProps extends ComponentPropsWithRef<
  typeof OverlayArrowPrimitive
> {}

// ---- Components ----

const EscapeClose = () => {
  const state = use(OverlayTriggerStateContext);
  const isOpen = state?.isOpen ?? false;

  useEffect(() => {
    if (!isOpen || !state) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') state.close();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [isOpen, state]);

  return null;
};

export const HoverCardRoot = ({
  children,
  closeDelay = 300,
  defaultOpen = false,
  isDisabled,
  onOpenChange,
  open,
  openDelay = 700,
}: HoverCardRootProps) => (
  <PreviewTrigger
    closeDelay={closeDelay}
    defaultOpen={defaultOpen}
    delay={openDelay}
    isDisabled={isDisabled}
    isOpen={open}
    onOpenChange={onOpenChange}
  >
    <EscapeClose />
    {children}
  </PreviewTrigger>
);

export const HoverCardTrigger = ({
  children,
  className,
  ref,
  ...props
}: HoverCardTriggerProps) => {
  const localRef = useRef<HTMLSpanElement>(null);
  const { focusableProps } = useFocusable(
    { excludeFromTabOrder: true },
    localRef
  );
  const mergedRef = useMemo(() => mergeRefs(ref, localRef), [ref]);

  return (
    <span
      {...mergeProps(focusableProps, props)}
      ref={mergedRef}
      className={composeSlotClassName(slots.trigger, className)}
      data-slot="hover-card-trigger"
    >
      {children}
    </span>
  );
};

export const HoverCardContent = ({
  children,
  className,
  offset = 8,
  placement = 'top',
  ...props
}: HoverCardContentProps) => (
  <PopoverPrimitive
    className={composeTwRenderProps(className, slots.content())}
    data-slot="hover-card-content"
    offset={offset}
    placement={placement}
    {...props}
  >
    {(renderProps) =>
      typeof children === 'function' ? children(renderProps) : children
    }
  </PopoverPrimitive>
);

export const HoverCardArrow = ({
  children,
  className,
  ...props
}: HoverCardArrowProps) => (
  <OverlayArrowPrimitive
    className={composeTwRenderProps(className, slots.arrow())}
    data-slot="hover-card-arrow"
    {...props}
  >
    {children ?? (
      <svg
        fill="none"
        height="12"
        viewBox="0 0 12 12"
        width="12"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path d="M0 0C5.48483 8 6.5 8 12 0Z" />
      </svg>
    )}
  </OverlayArrowPrimitive>
);
