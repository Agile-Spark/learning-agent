import type { ComponentProps } from 'react';
import {
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMain,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuActions,
  SidebarMenuChip,
  SidebarMenuHeader,
  SidebarMenuIcon,
  SidebarMenuIndicator,
  SidebarMenuItem,
  SidebarMenuItemContent,
  SidebarMenuLabel,
  SidebarMenuSection,
  SidebarMenuTrigger,
  SidebarMobile,
  SidebarPage,
  SidebarPages,
  SidebarProvider,
  SidebarRail,
  SidebarRoot,
  SidebarSeparator,
  SidebarSubmenu,
  SidebarTooltip,
  SidebarTrigger,
} from './sidebar';
export { useSidebar, useSidebarPages } from './sidebar';
export { sidebarVariants } from './sidebar.styles';

const Sidebar = Object.assign(SidebarRoot, {
  Content: SidebarContent,
  Footer: SidebarFooter,
  Group: SidebarGroup,
  GroupLabel: SidebarGroupLabel,
  Header: SidebarHeader,
  Main: SidebarMain,
  Menu: SidebarMenu,
  MenuAction: SidebarMenuAction,
  MenuActions: SidebarMenuActions,
  MenuChip: SidebarMenuChip,
  MenuHeader: SidebarMenuHeader,
  MenuIcon: SidebarMenuIcon,
  MenuIndicator: SidebarMenuIndicator,
  MenuItem: SidebarMenuItem,
  MenuItemContent: SidebarMenuItemContent,
  MenuLabel: SidebarMenuLabel,
  MenuSection: SidebarMenuSection,
  MenuTrigger: SidebarMenuTrigger,
  Mobile: SidebarMobile,
  Page: SidebarPage,
  Pages: SidebarPages,
  Provider: SidebarProvider,
  Rail: SidebarRail,
  Root: SidebarRoot,
  Separator: SidebarSeparator,
  Submenu: SidebarSubmenu,
  Tooltip: SidebarTooltip,
  Trigger: SidebarTrigger,
});

export {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMain,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuActions,
  SidebarMenuChip,
  SidebarMenuHeader,
  SidebarMenuIcon,
  SidebarMenuIndicator,
  SidebarMenuItem,
  SidebarMenuItemContent,
  SidebarMenuLabel,
  SidebarMenuSection,
  SidebarMenuTrigger,
  SidebarMobile,
  SidebarPage,
  SidebarPages,
  SidebarProvider,
  SidebarRail,
  SidebarRoot,
  SidebarSeparator,
  SidebarSubmenu,
  SidebarTooltip,
  SidebarTrigger,
};

export type {
  SidebarContentProps,
  SidebarFooterProps,
  SidebarGroupLabelProps,
  SidebarGroupProps,
  SidebarHeaderProps,
  SidebarMainProps,
  SidebarMenuActionProps,
  SidebarMenuActionsProps,
  SidebarMenuChipProps,
  SidebarMenuHeaderProps,
  SidebarMenuIconProps,
  SidebarMenuIndicatorProps,
  SidebarMenuItemContentProps,
  SidebarMenuItemProps,
  SidebarMenuItemTooltipProps,
  SidebarMenuLabelProps,
  SidebarMenuProps,
  SidebarMenuSectionProps,
  SidebarMenuTriggerProps,
  SidebarMobileProps,
  SidebarPageProps,
  SidebarPagesProps,
  SidebarRootProps as SidebarProps,
  SidebarProviderProps,
  SidebarRailProps,
  SidebarRootProps,
  SidebarSeparatorProps,
  SidebarSubmenuProps,
  SidebarTooltipProps,
  SidebarTriggerProps,
} from './sidebar';
export type { SidebarVariants } from './sidebar.styles';

export type Sidebar = {
  ContentProps: ComponentProps<typeof SidebarContent>;
  FooterProps: ComponentProps<typeof SidebarFooter>;
  GroupLabelProps: ComponentProps<typeof SidebarGroupLabel>;
  GroupProps: ComponentProps<typeof SidebarGroup>;
  HeaderProps: ComponentProps<typeof SidebarHeader>;
  MainProps: ComponentProps<typeof SidebarMain>;
  MenuActionProps: ComponentProps<typeof SidebarMenuAction>;
  MenuActionsProps: ComponentProps<typeof SidebarMenuActions>;
  MenuChipProps: ComponentProps<typeof SidebarMenuChip>;
  MenuHeaderProps: ComponentProps<typeof SidebarMenuHeader>;
  MenuIconProps: ComponentProps<typeof SidebarMenuIcon>;
  MenuIndicatorProps: ComponentProps<typeof SidebarMenuIndicator>;
  MenuItemContentProps: ComponentProps<typeof SidebarMenuItemContent>;
  MenuItemProps: ComponentProps<typeof SidebarMenuItem>;
  MenuLabelProps: ComponentProps<typeof SidebarMenuLabel>;
  MenuProps: ComponentProps<typeof SidebarMenu>;
  MenuSectionProps: ComponentProps<typeof SidebarMenuSection>;
  MenuTriggerProps: ComponentProps<typeof SidebarMenuTrigger>;
  MobileProps: ComponentProps<typeof SidebarMobile>;
  PageProps: ComponentProps<typeof SidebarPage>;
  PagesProps: ComponentProps<typeof SidebarPages>;
  Props: ComponentProps<typeof SidebarRoot>;
  ProviderProps: ComponentProps<typeof SidebarProvider>;
  RailProps: ComponentProps<typeof SidebarRail>;
  RootProps: ComponentProps<typeof SidebarRoot>;
  SeparatorProps: ComponentProps<typeof SidebarSeparator>;
  SubmenuProps: ComponentProps<typeof SidebarSubmenu>;
  TooltipProps: ComponentProps<typeof SidebarTooltip>;
  TriggerProps: ComponentProps<typeof SidebarTrigger>;
};
