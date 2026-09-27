import type { ComponentProps } from 'react';
import {
  ListViewDescription,
  ListViewItem,
  ListViewItemAction,
  ListViewItemContent,
  ListViewRoot,
  ListViewTitle,
} from '@/components/list-view/ListView';

export { listViewVariants } from '@/components/list-view/list-view.styles';

const ListView = Object.assign(ListViewRoot, {
  Description: ListViewDescription,
  Item: ListViewItem,
  ItemAction: ListViewItemAction,
  ItemContent: ListViewItemContent,
  Root: ListViewRoot,
  Title: ListViewTitle,
});

export {
  ListView,
  ListViewDescription,
  ListViewItem,
  ListViewItemAction,
  ListViewItemContent,
  ListViewRoot,
  ListViewTitle,
};

export type { ListViewVariants } from '@/components/list-view/list-view.styles';
export type {
  ListViewDescriptionProps,
  ListViewItemActionProps,
  ListViewItemContentProps,
  ListViewItemProps,
  ListViewRootProps as ListViewProps,
  ListViewRootProps,
  ListViewTitleProps,
} from '@/components/list-view/ListView';

export type ListView = {
  DescriptionProps: ComponentProps<typeof ListViewDescription>;
  ItemActionProps: ComponentProps<typeof ListViewItemAction>;
  ItemContentProps: ComponentProps<typeof ListViewItemContent>;
  ItemProps: ComponentProps<typeof ListViewItem>;
  Props: ComponentProps<typeof ListViewRoot>;
  RootProps: ComponentProps<typeof ListViewRoot>;
  TitleProps: ComponentProps<typeof ListViewTitle>;
};
