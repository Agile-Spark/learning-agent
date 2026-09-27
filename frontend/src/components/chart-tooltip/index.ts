import type { ComponentProps } from 'react';
import {
  ChartTooltipHeader,
  ChartTooltipIndicator,
  ChartTooltipItem,
  ChartTooltipLabel,
  ChartTooltipRoot,
  ChartTooltipValue,
} from '@/components/chart-tooltip/ChartTooltip';
import { ChartTooltipContent } from '@/components/chart-tooltip/ChartTooltipContent';

export const ChartTooltip = Object.assign(ChartTooltipRoot, {
  Content: ChartTooltipContent,
  Header: ChartTooltipHeader,
  Indicator: ChartTooltipIndicator,
  Item: ChartTooltipItem,
  Label: ChartTooltipLabel,
  Root: ChartTooltipRoot,
  Value: ChartTooltipValue,
});

export type ChartTooltip = {
  ContentProps: ComponentProps<typeof ChartTooltipContent>;
  HeaderProps: ComponentProps<typeof ChartTooltipHeader>;
  IndicatorProps: ComponentProps<typeof ChartTooltipIndicator>;
  ItemProps: ComponentProps<typeof ChartTooltipItem>;
  LabelProps: ComponentProps<typeof ChartTooltipLabel>;
  Props: ComponentProps<typeof ChartTooltipRoot>;
  RootProps: ComponentProps<typeof ChartTooltipRoot>;
  ValueProps: ComponentProps<typeof ChartTooltipValue>;
};

export {
  ChartTooltipContent,
  ChartTooltipHeader,
  ChartTooltipIndicator,
  ChartTooltipItem,
  ChartTooltipLabel,
  ChartTooltipRoot,
  ChartTooltipValue,
};
export type { ChartTooltipVariants } from '@/components/chart-tooltip/chart-tooltip.styles';
export { chartTooltipVariants } from '@/components/chart-tooltip/chart-tooltip.styles';
export type {
  ChartTooltipHeaderProps,
  ChartTooltipIndicatorProps,
  ChartTooltipItemProps,
  ChartTooltipLabelProps,
  ChartTooltipRootProps as ChartTooltipProps,
  ChartTooltipRootProps,
  ChartTooltipValueProps,
} from '@/components/chart-tooltip/ChartTooltip';
export type { ChartTooltipContentProps } from '@/components/chart-tooltip/ChartTooltipContent';
