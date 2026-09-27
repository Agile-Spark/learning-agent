# @/components/icons

> 命名 SVG 图标导出，供 UI 包与业务直接引用。

**导入:** `import { ArrowUp, Copy, ChevronDown } from '@/components/icons'`  
**样式:** 无专用 CSS  
**客户端:** `'use client'` 否

## 何时使用

- 按钮、空态、附件类型、消息操作等需要一致图标
- 避免业务内联任意 SVG

## Anatomy

```tsx
import { Copy, ThumbsUp, FilePdf } from '@/components/icons';

<button type="button" aria-label="Copy">
  <Copy />
</button>;
```

## 关键 API

常用导出（不完全列表）：

- 导航/布局：`ArrowUp`、`Bars`、`ChevronDown`、`ChevronLeft`、`ChevronRight`、`ChevronUp`、`ChevronsExpandVertical`、`Grip`、`GripHorizontal`、`LayoutSideContentLeft`、`LayoutSideContentRight`、`Minus`、`Plus`
- 状态：`Check`、`CircleCheck`、`CircleExclamation`、`CircleXmark`、`Xmark`、`StopFill`
- 操作：`Copy`、`Ellipsis`、`TrashBin`、`ArrowsRotateLeft`、`CloudArrowUpIn`、`Wrench`
- 反馈：`ThumbsUp`、`ThumbsDown`
- 文件：`FileText`、`FilePdf`、`FileDoc`、`FileSpreadsheet`、`FileCode`、`FileZip`、`FileImage`、`FileVideo`、`FileAudio`

均接受标准 SVG/`IconProps`。

## 最小示例

```tsx
import { ChevronDown } from '@/components/icons';

<ChevronDown aria-hidden />;
```

## 依赖

- 无 npm 图标库硬依赖（内联 SVG）

## 注意

- 从 `@/components/icons` 导入，不要从 `@/components` 根 barrel。
- 图标按钮需 `aria-label`（或视觉旁有文字）。
- 非 client 模块，可在 Server Component 中安全导入。
