import type {
  LearningChatMessage,
  LearningChatMessagePlugin,
} from '@/views/learning-chat/message/types';

export function resolveLearningChatMessagePlugins<
  TMessage extends LearningChatMessage,
>(
  message: TMessage,
  defaults: readonly LearningChatMessagePlugin<TMessage>[],
  extensions: readonly LearningChatMessagePlugin<TMessage>[]
): LearningChatMessagePlugin<TMessage>[] {
  const plugins = new Map<string, LearningChatMessagePlugin<TMessage>>();

  for (const plugin of defaults) plugins.set(plugin.id, plugin);
  for (const plugin of extensions) {
    const previous = plugins.get(plugin.id);
    plugins.set(plugin.id, {
      ...plugin,
      order: plugin.order ?? previous?.order ?? 100,
    });
  }

  return [...plugins.values()]
    .filter((plugin) => plugin.role === message.role && plugin.matches(message))
    .sort((first, second) => (first.order ?? 100) - (second.order ?? 100));
}
