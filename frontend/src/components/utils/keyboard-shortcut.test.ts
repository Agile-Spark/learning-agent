import { describe, expect, it } from 'vitest';
import {
  matchesShortcut,
  parseToggleShortcut,
} from '@/components/utils/keyboard-shortcut';

describe('matchesShortcut', () => {
  const shortcut = parseToggleShortcut('mod+b')!;

  it('缺少 key 的按键事件不会抛错或匹配', () => {
    const event = {
      ctrlKey: true,
      shiftKey: false,
      altKey: false,
      metaKey: false,
    } as KeyboardEvent;

    expect(matchesShortcut(event, shortcut)).toBe(false);
  });

  it('仍匹配正常的快捷键', () => {
    const event = {
      key: 'B',
      ctrlKey: true,
      shiftKey: false,
      altKey: false,
      metaKey: false,
    } as KeyboardEvent;

    expect(matchesShortcut(event, shortcut)).toBe(true);
  });
});
