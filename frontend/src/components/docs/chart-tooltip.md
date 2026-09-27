# @/components/chart-tooltip

> 面向 Recharts 的图表 Tooltip 结构：标题、条目、指示器与数值。

**导入:** `import { ChartTooltip } from '@/components/chart-tooltip'`  
**样式:** `themes/chat/chart-tooltip.css`  
**客户端:** `'use client'` 是

## 何时使用

- Recharts / 同类图表自定义 tooltip 内容
- 需要统一的 Header / Item / Value 排版

## Anatomy

```tsx
<ChartTooltip>
  <ChartTooltip.Header>Date</ChartTooltip.Header>
  <ChartTooltip.Content>
    <ChartTooltip.Item>
      <ChartTooltip.Indicator />
      <ChartTooltip.Label>Series A</ChartTooltip.Label>
      <ChartTooltip.Value>42</ChartTooltip.Value>
    </ChartTooltip.Item>
  </ChartTooltip.Content>
</ChartTooltip>
```

## 关键 API

子件：`Header`、`Item`、`Indicator`、`Label`、`Value`、`Content`。

面向 Recharts `content` render prop 组装；具体 payload 映射由调用方完成。

## 最小示例

```tsx
<ChartTooltip>
  <ChartTooltip.Header>{label}</ChartTooltip.Header>
  <ChartTooltip.Content>
    {payload?.map((p) => (
      <ChartTooltip.Item key={p.dataKey}>
        <ChartTooltip.Indicator />
        <ChartTooltip.Label>{p.name}</ChartTooltip.Label>
        <ChartTooltip.Value>{p.value}</ChartTooltip.Value>
      </ChartTooltip.Item>
    ))}
  </ChartTooltip.Content>
</ChartTooltip>
```

## 依赖

- 与 Recharts tooltip `content` 槽配合（调用方引入 recharts）

## 注意

- 本包提供结构与样式，不内置数据解析；自行从 Recharts payload 取值。
- 颜色指示器需与 series 色同步，避免硬编码冲突。
