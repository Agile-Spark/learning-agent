# frontend/src/components — 跨组件约定

在实现或改 UI 包前读本页。细节 API 见各组件文档。

## 导入

```ts
// ✅ 按包导入
import { PromptInput } from '@/components/prompt-input';
import { ChatMessage } from '@/components/chat-message';
import { Copy } from '@/components/icons';
import { composeSlotClassName } from '@/components/utils';
```

路径别名：`tsconfig` 中 `"@/*": ["./*"]`。

## Compound 组件

多数包：`Object.assign(Root, { Sub })`，根既可当组件用，也挂子节点。

```tsx
<PromptInput value={v} onValueChange={setV} onSubmit={send}>
  <PromptInput.Shell>
    <PromptInput.Content>
      <PromptInput.TextArea />
    </PromptInput.Content>
    <PromptInput.Toolbar>
      <PromptInput.ToolbarEnd>
        <PromptInput.Send />
      </PromptInput.ToolbarEnd>
    </PromptInput.Toolbar>
  </PromptInput.Shell>
</PromptInput>
```

例外：`ChatMessage`、`ChatLoader` 是命名空间对象（没有可调用的 Root），用 `ChatMessage.Assistant` / `ChatLoader.Dots`。

## 样式

| 层        | 位置                                                   | 职责                              |
| --------- | ------------------------------------------------------ | --------------------------------- |
| 变体/槽位 | `src/components/<pkg>/*.styles.ts`                     | `tv()`，槽位字符串是 **BEM 类名** |
| 真实 CSS  | `src/themes/chat/<pkg>.css`                            | 布局、颜色、状态                  |
| 入口      | `src/themes/globals.css` → `src/themes/chat/index.css` | 全局引入                          |

- 用 `composeSlotClassName(slots?.base, className)` 合并静态 class。
- React Aria 的 render-prop `className` 用 `composeTwRenderProps`。
- 节点尽量带 `data-slot="…"`，便于测样式与查询。
- 不要在业务里复制一整套 `src/themes/chat`；缺样式改 CSS / styles，不另起主题。

## 交互与无障碍

- HeroUI / React Aria 控件用 **`onPress`**，不用 `onClick`（除非原生非 Aria 元素）。
- 图标按钮提供 `aria-label` 或 `tooltip`。
- 几乎所有展示组件模块是 `'use client'`。

## 与 HeroUI 的关系

- 基础控件来自 `@heroui/react`（Button、Disclosure、TextArea、Tooltip…）。
- 本目录是产品侧 **AI 聊天表面** 封装，不是 `@heroui-pro/react` 的再导出。
- 视觉 token 走项目 `src/themes/globals.css` + DESIGN 基线，勿默认套紫色 Pro demo 主题。

## 测试与 i18n

- 文案由调用方 / `next-intl` 传入；组件本身少写死中文（部分默认 aria 可能有英文）。
- 优先用 `data-slot` 定位，避免依赖易变的 class 字符串。
