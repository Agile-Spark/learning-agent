'use client';

import { cn } from '@heroui/react';

export function Shell({
  children,
  fullWidth = false,
}: {
  children: React.ReactNode;
  fullWidth?: boolean;
}) {
  return (
    <div
      className={cn(
        'mx-auto h-full w-full pb-8',
        fullWidth ? 'max-w-full' : 'max-w-6xl px-4 sm:px-6'
      )}
    >
      {children}
    </div>
  );
}
