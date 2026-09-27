import type { ComponentProps } from 'react';
import {
  ChatListViewIcon,
  ChatListViewItem,
  ChatListViewItemContent,
  ChatListViewMeta,
  ChatListViewPreview,
  ChatListViewRoot,
  ChatListViewText,
  ChatListViewTitle,
} from '@/components/chat-list-view/ChatListView';

export type { ChatListViewVariants } from '@/components/chat-list-view/chat-list-view.styles';
export { chatListViewVariants } from '@/components/chat-list-view/chat-list-view.styles';
export type {
  ChatListViewIconProps,
  ChatListViewItemContentProps,
  ChatListViewItemProps,
  ChatListViewMetaProps,
  ChatListViewPreviewProps,
  ChatListViewRootProps as ChatListViewProps,
  ChatListViewRootProps,
  ChatListViewTextProps,
  ChatListViewTitleProps,
} from '@/components/chat-list-view/ChatListView';

const ChatListView = Object.assign(ChatListViewRoot, {
  Icon: ChatListViewIcon,
  Item: ChatListViewItem,
  ItemContent: ChatListViewItemContent,
  Meta: ChatListViewMeta,
  Preview: ChatListViewPreview,
  Root: ChatListViewRoot,
  Text: ChatListViewText,
  Title: ChatListViewTitle,
});

export {
  ChatListView,
  ChatListViewIcon,
  ChatListViewItem,
  ChatListViewItemContent,
  ChatListViewMeta,
  ChatListViewPreview,
  ChatListViewRoot,
  ChatListViewText,
  ChatListViewTitle,
};

export type ChatListView = {
  IconProps: ComponentProps<typeof ChatListViewIcon>;
  ItemContentProps: ComponentProps<typeof ChatListViewItemContent>;
  ItemProps: ComponentProps<typeof ChatListViewItem>;
  MetaProps: ComponentProps<typeof ChatListViewMeta>;
  PreviewProps: ComponentProps<typeof ChatListViewPreview>;
  Props: ComponentProps<typeof ChatListViewRoot>;
  RootProps: ComponentProps<typeof ChatListViewRoot>;
  TextProps: ComponentProps<typeof ChatListViewText>;
  TitleProps: ComponentProps<typeof ChatListViewTitle>;
};
