import type { ComponentProps } from 'react';
import {
  MarkdownRoot,
  StreamMarkdownRoot,
} from '@/components/markdown/Markdown';

export { markdownVariants } from '@/components/markdown/markdown.styles';

const Markdown = MarkdownRoot;
const StreamMarkdown = StreamMarkdownRoot;

export { Markdown, MarkdownRoot, StreamMarkdown, StreamMarkdownRoot };

export type {
  MarkdownProps,
  MarkdownRootProps,
  StreamMarkdownProps,
  StreamMarkdownRootProps,
} from '@/components/markdown/Markdown';
export type { MarkdownVariants } from '@/components/markdown/markdown.styles';

export type Markdown = {
  Props: ComponentProps<typeof MarkdownRoot>;
};

export type StreamMarkdown = {
  Props: ComponentProps<typeof StreamMarkdownRoot>;
};
