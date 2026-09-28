import { describe, expect, it } from 'vitest';
import { resolveLearningChatMessagePlugins } from '@/views/learning-chat/message/resolve-plugins';
import type {
  LearningChatMessage,
  LearningChatMessagePlugin,
} from '@/views/learning-chat/message/types';

interface ExtendedMessage extends LearningChatMessage {
  kind?: 'assessment';
}

const message: ExtendedMessage = {
  id: 'message-1',
  kind: 'assessment',
  role: 'assistant',
};

const textPlugin: LearningChatMessagePlugin<ExtendedMessage> = {
  id: 'text',
  matches: () => true,
  order: 40,
  render: () => 'text',
  role: 'assistant',
};

describe('resolveLearningChatMessagePlugins', () => {
  it('组合多个匹配片段并按顺序渲染', () => {
    const assessmentPlugin: LearningChatMessagePlugin<ExtendedMessage> = {
      id: 'assessment',
      matches: (candidate) => candidate.kind === 'assessment',
      order: 20,
      render: () => 'assessment',
      role: 'assistant',
    };

    expect(
      resolveLearningChatMessagePlugins(
        message,
        [textPlugin],
        [assessmentPlugin]
      ).map((plugin) => plugin.id)
    ).toEqual(['assessment', 'text']);
  });

  it('同 ID 插件替换默认片段并沿用其顺序', () => {
    const replacement: LearningChatMessagePlugin<ExtendedMessage> = {
      id: 'text',
      matches: () => true,
      render: () => 'replacement',
      role: 'assistant',
    };

    const resolved = resolveLearningChatMessagePlugins(
      message,
      [textPlugin],
      [replacement]
    );

    expect(resolved).toHaveLength(1);
    expect(resolved[0]).toMatchObject({ id: 'text', order: 40 });
    expect(resolved[0]?.render).toBe(replacement.render);
  });

  it('过滤不匹配的角色和类型', () => {
    const userPlugin: LearningChatMessagePlugin<ExtendedMessage> = {
      id: 'user',
      matches: () => true,
      render: () => 'user',
      role: 'user',
    };
    const unrelatedPlugin: LearningChatMessagePlugin<ExtendedMessage> = {
      id: 'other',
      matches: () => false,
      render: () => 'other',
      role: 'assistant',
    };

    expect(
      resolveLearningChatMessagePlugins(
        message,
        [],
        [userPlugin, unrelatedPlugin]
      )
    ).toEqual([]);
  });
});
