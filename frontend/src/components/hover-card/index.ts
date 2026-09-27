import type { ComponentProps } from 'react';
import {
  HoverCardArrow,
  HoverCardContent,
  HoverCardRoot,
  HoverCardTrigger,
} from '@/components/hover-card/HoverCard';

export { hoverCardVariants } from '@/components/hover-card/hover-card.styles';

export const HoverCard = Object.assign(HoverCardRoot, {
  Arrow: HoverCardArrow,
  Content: HoverCardContent,
  Root: HoverCardRoot,
  Trigger: HoverCardTrigger,
});

export { HoverCardArrow, HoverCardContent, HoverCardRoot, HoverCardTrigger };

export type { HoverCardVariants } from '@/components/hover-card/hover-card.styles';
export { hoverCardVariants as default } from '@/components/hover-card/hover-card.styles';
export type {
  HoverCardArrowProps,
  HoverCardContentProps,
  HoverCardRootProps as HoverCardProps,
  HoverCardRootProps,
  HoverCardTriggerProps,
} from '@/components/hover-card/HoverCard';

export type HoverCard = {
  ArrowProps: ComponentProps<typeof HoverCardArrow>;
  ContentProps: ComponentProps<typeof HoverCardContent>;
  Props: ComponentProps<typeof HoverCardRoot>;
  RootProps: ComponentProps<typeof HoverCardRoot>;
  TriggerProps: ComponentProps<typeof HoverCardTrigger>;
};
