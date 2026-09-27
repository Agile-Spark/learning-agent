import type { ComponentProps } from 'react';
import {
  ResizableHandle,
  ResizableIndicator,
  ResizablePanel,
  ResizableRoot,
} from './resizable';
export { ResizableContext, useResizableContext } from './resizable';
export { resizableVariants } from './resizable.styles';

const Resizable = Object.assign(ResizableRoot, {
  Handle: ResizableHandle,
  Indicator: ResizableIndicator,
  Panel: ResizablePanel,
  Root: ResizableRoot,
});

export {
  Resizable,
  ResizableHandle,
  ResizableIndicator,
  ResizablePanel,
  ResizableRoot,
};
export type {
  ResizableContextValue,
  ResizableHandleProps,
  ResizableIndicatorProps,
  ResizablePanelGroupResizeBehavior,
  ResizablePanelProps,
  ResizableRootProps as ResizableProps,
  ResizableRootProps,
  ResizableSize,
} from './resizable';
export type { ResizableVariants } from './resizable.styles';
export type {
  GroupImperativeHandle,
  Layout,
  LayoutStorage,
  PanelImperativeHandle,
  PanelSize,
} from 'react-resizable-panels';

export type Resizable = {
  HandleProps: ComponentProps<typeof ResizableHandle>;
  IndicatorProps: ComponentProps<typeof ResizableIndicator>;
  PanelProps: ComponentProps<typeof ResizablePanel>;
  Props: ComponentProps<typeof ResizableRoot>;
  RootProps: ComponentProps<typeof ResizableRoot>;
};
