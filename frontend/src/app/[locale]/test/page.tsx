import { CHAT_MODELS, getChatThread } from '@/views/learning-chat/data/chat';
import { LearningChatDemo } from '@/views/learning-chat/demo/LearningChatDemo';

export default function TestPage() {
  const thread = getChatThread('pro-ai-showcase');

  return thread ? (
    <LearningChatDemo
      initialMessages={thread.messages}
      initialModelId={thread.modelId}
      models={CHAT_MODELS}
    />
  ) : null;
}
