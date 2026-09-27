import type { ComponentProps } from 'react';
import { TextShimmer } from '@/components/text-shimmer/TextShimmer';

export { TextShimmer };
export type {
  TextShimmerRenderProps,
  TextShimmerVariants,
} from '@/components/text-shimmer/text-shimmer.styles';
export { textShimmerVariants } from '@/components/text-shimmer/text-shimmer.styles';
export type { TextShimmerProps } from '@/components/text-shimmer/TextShimmer';

export type TextShimmer = {
  Props: ComponentProps<typeof TextShimmer>;
};
