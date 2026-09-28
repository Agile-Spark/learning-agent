'use client';

import { useEffect, useRef, useState } from 'react';
import type { ChatStatus } from '@/components/prompt-input';
import type { LearningChatModel } from '@/views/learning-chat/composer/types';
import { LearningChat } from '@/views/learning-chat/LearningChat';
import type {
  LearningChatAttachment,
  LearningChatLabels,
  LearningChatMessage,
} from '@/views/learning-chat/message/types';

const labels: LearningChatLabels = {
  approve: 'Approve',
  approvalNeeded: 'Approval needed',
  assistantAvatar: 'Assistant',
  assistantAvatarFallback: 'AI',
  attach: 'Attach file',
  copy: 'Copy',
  loading: 'Loading response',
  menu: 'More actions',
  model: 'Model',
  placeholder: 'What do you want to know?',
  regenerate: 'Regenerate',
  reject: 'Reject',
  removeAttachment: 'Remove attachment',
  scrollToBottom: 'Scroll to bottom',
  selectModel: 'Select model',
  send: 'Send message',
  stop: 'Stop',
  thumbsDown: 'Thumbs down',
  thumbsUp: 'Thumbs up',
  toolUsed: 'Used',
};

export interface LearningChatDemoProps {
  initialMessages: readonly LearningChatMessage[];
  initialModelId: string;
  models: readonly LearningChatModel[];
}

export function LearningChatDemo({
  initialMessages,
  initialModelId,
  models,
}: LearningChatDemoProps) {
  const [messages, setMessages] = useState(() => [...initialMessages]);
  const [attachments, setAttachments] = useState<LearningChatAttachment[]>([]);
  const [modelId, setModelId] = useState(initialModelId);
  const [status, setStatus] = useState<ChatStatus>('ready');
  const [value, setValue] = useState('');
  const attachmentUrlsRef = useRef<string[]>([]);

  useEffect(
    () => () => attachmentUrlsRef.current.forEach(URL.revokeObjectURL),
    []
  );

  const handleFilesSelected = (files: File[]) => {
    setAttachments((current) => [
      ...current,
      ...files.map((file) => {
        const src = file.type.startsWith('image/')
          ? URL.createObjectURL(file)
          : undefined;
        if (src) attachmentUrlsRef.current.push(src);
        return {
          id: globalThis.crypto.randomUUID(),
          mimeType: file.type,
          name: file.name,
          src,
        };
      }),
    ]);
  };

  const handleSubmit = (content: string) => {
    setMessages((current) => [
      ...current,
      {
        attachments,
        id: globalThis.crypto.randomUUID(),
        role: 'user',
        text: content,
      },
    ]);
    setAttachments([]);
    setValue('');
    setStatus('ready');
  };

  const handleAttachmentRemove = (attachment: LearningChatAttachment) => {
    if (attachment.src?.startsWith('blob:')) {
      URL.revokeObjectURL(attachment.src);
      attachmentUrlsRef.current = attachmentUrlsRef.current.filter(
        (url) => url !== attachment.src
      );
    }
    setAttachments((current) => current.filter((item) => item !== attachment));
  };

  return (
    <div className="h-[calc(100svh-8rem)] min-h-0">
      <LearningChat
        attachments={attachments}
        labels={labels}
        messages={messages}
        modelId={modelId}
        models={models}
        status={status}
        value={value}
        onAttachmentRemove={handleAttachmentRemove}
        onFilesSelected={handleFilesSelected}
        onModelChange={setModelId}
        onStop={() => setStatus('ready')}
        onSubmit={handleSubmit}
        onValueChange={setValue}
      />
    </div>
  );
}
