import type { ComponentProps } from 'react';
import {
  ChatLoaderDots,
  ChatLoaderPulse,
  ChatLoaderSkeleton,
  ChatLoaderSkeletonAvatar,
  ChatLoaderSkeletonBlock,
  ChatLoaderSkeletonLine,
  ChatLoaderSpinner,
} from '@/components/chat-loader/ChatLoader';

export type { ChatLoaderVariants } from '@/components/chat-loader/chat-loader.styles';
export { chatLoaderVariants } from '@/components/chat-loader/chat-loader.styles';
export type {
  ChatLoaderDotsProps,
  ChatLoaderPulseProps,
  ChatLoaderSkeletonAvatarProps,
  ChatLoaderSkeletonBlockProps,
  ChatLoaderSkeletonLineProps,
  ChatLoaderSkeletonProps,
  ChatLoaderSpinnerProps,
} from '@/components/chat-loader/ChatLoader';

const ChatLoader = {
  Dots: ChatLoaderDots,
  Pulse: ChatLoaderPulse,
  Skeleton: ChatLoaderSkeleton,
  SkeletonAvatar: ChatLoaderSkeletonAvatar,
  SkeletonBlock: ChatLoaderSkeletonBlock,
  SkeletonLine: ChatLoaderSkeletonLine,
  Spinner: ChatLoaderSpinner,
};

export {
  ChatLoader,
  ChatLoaderDots,
  ChatLoaderPulse,
  ChatLoaderSkeleton,
  ChatLoaderSkeletonAvatar,
  ChatLoaderSkeletonBlock,
  ChatLoaderSkeletonLine,
  ChatLoaderSpinner,
};

export type ChatLoader = {
  DotsProps: ComponentProps<typeof ChatLoaderDots>;
  PulseProps: ComponentProps<typeof ChatLoaderPulse>;
  SkeletonAvatarProps: ComponentProps<typeof ChatLoaderSkeletonAvatar>;
  SkeletonBlockProps: ComponentProps<typeof ChatLoaderSkeletonBlock>;
  SkeletonLineProps: ComponentProps<typeof ChatLoaderSkeletonLine>;
  SkeletonProps: ComponentProps<typeof ChatLoaderSkeleton>;
  SpinnerProps: ComponentProps<typeof ChatLoaderSpinner>;
};
