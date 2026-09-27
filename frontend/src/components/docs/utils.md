# @/components/utils

> UI 包共享工具：槽位 class 合并、cookie、快捷键解析与 `tv`/`cn`。

**导入:** `import { composeSlotClassName, cn, tv } from '@/components/utils'`  
**样式:** 无专用 CSS  
**客户端:** `'use client'` 否（纯工具；按调用方环境）

## 何时使用

- 扩展样式槽位或 React Aria `className` render prop
- Cookie 读写 / storage 适配
- 键盘快捷键解析与匹配
- 在包内写 `tv()` 变体

## Anatomy

```ts
import {
  composeSlotClassName,
  composeTwRenderProps,
  getCookie,
  setCookie,
  createCookieStorage,
  parseToggleShortcut,
  matchesShortcut,
  cn,
  tv,
  type VariantProps,
} from '@/components/utils';
```

## 关键 API

| API                                       | 说明                               |
| ----------------------------------------- | ---------------------------------- |
| `composeSlotClassName`                    | 合并 styles 槽位与外部 `className` |
| `composeTwRenderProps`                    | 合并 Aria render-prop `className`  |
| `getCookie` / `setCookie`                 | Cookie 读写                        |
| `createCookieStorage`                     | Cookie storage 适配                |
| `parseToggleShortcut` / `matchesShortcut` | 快捷键解析与匹配                   |
| `cn` / `tv` / `VariantProps`              | 来自 `tailwind-variants` 再导出    |

## 最小示例

```tsx
const className = composeSlotClassName(slots?.base, props.className);

<button className={cn('px-2', isActive && 'font-medium')} />;
```

## 依赖

- `tailwind-variants`（`cn` / `tv` / `VariantProps`）

## 注意

- 业务扩展组件时优先 `composeSlotClassName`，不要覆盖掉 BEM 基类。
- Aria 控件的动态 `className` 用 `composeTwRenderProps`，勿直接字符串拼接丢函数形态。
- 勿在日志中输出 cookie 中的敏感值。
