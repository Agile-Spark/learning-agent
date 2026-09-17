'use client';

import { copy } from '@/lib/i18n';
import type { ClassroomChatMessage } from '@/lib/schemas/classroom';

type Props = {
  messages: ClassroomChatMessage[];
};

export function MessageList({ messages }: Props) {
  if (messages.length === 0) {
    return (
      <div
        className="rounded-3xl bg-white p-8 text-center text-[var(--muted)] shadow-sm"
        role="status"
      >
        {copy.classroom.messagesEmpty}
      </div>
    );
  }

  return (
    <ul
      className="flex flex-col gap-3"
      aria-label={copy.classroom.messagesRegion}
      aria-live="polite"
    >
      {messages.map((msg) => {
        const isUser = msg.role === 'user';
        const isSystem = msg.role === 'system';
        return (
          <li
            key={msg.id}
            className={`rounded-3xl px-4 py-3 shadow-sm ${
              isUser
                ? 'ml-8 bg-[var(--accent)] text-white'
                : isSystem
                  ? 'bg-amber-50 text-amber-950'
                  : 'mr-8 bg-white'
            }`}
          >
            <p className="text-xs opacity-70">
              {isUser
                ? copy.classroom.you
                : isSystem
                  ? copy.classroom.system
                  : copy.classroom.teacher}
            </p>
            <p className="mt-1 leading-relaxed whitespace-pre-wrap">
              {msg.text}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
