'use client';

import { actionsMessagePlugin } from '@/views/learning-chat/message/plugins/actions';
import { contentMessagePlugins } from '@/views/learning-chat/message/plugins/content';
import { reasoningMessagePlugin } from '@/views/learning-chat/message/plugins/reasoning';
import { sourceMessagePlugins } from '@/views/learning-chat/message/plugins/sources';
import { statusMessagePlugins } from '@/views/learning-chat/message/plugins/status';
import { toolMessagePlugins } from '@/views/learning-chat/message/plugins/tools';
import { userMessagePlugins } from '@/views/learning-chat/message/plugins/user';
import type { LearningChatMessagePlugin } from '@/views/learning-chat/message/types';

export const defaultLearningChatMessagePlugins: readonly LearningChatMessagePlugin[] =
  [
    ...userMessagePlugins,
    reasoningMessagePlugin,
    ...toolMessagePlugins,
    ...statusMessagePlugins,
    ...contentMessagePlugins,
    ...sourceMessagePlugins,
    actionsMessagePlugin,
  ];
