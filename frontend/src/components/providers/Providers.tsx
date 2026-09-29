'use client';

import type { ReactNode } from 'react';
import dynamic from 'next/dynamic';
import { ThemeProvider } from 'next-themes';
import { getQueryClient } from '@/lib/query/get-query-client';
import { ProgressProvider } from '@bprogress/next/app';
import { Toast } from '@heroui/react';
import { QueryClientProvider } from '@tanstack/react-query';

const AppTanStackDevtools =
  process.env.NODE_ENV === 'development'
    ? dynamic(
        () =>
          import('@/lib/devtools/tanstack-devtools').then(
            (mod) => mod.AppTanStackDevtools
          ),
        { ssr: false }
      )
    : () => null;

export function Providers({ children }: { children: ReactNode }) {
  const queryClient = getQueryClient();
  return (
    <ThemeProvider
      attribute={['class', 'data-theme']}
      defaultTheme="system"
      disableTransitionOnChange
      enableSystem
      scriptProps={{ type: 'text/plain' }}
    >
      <ProgressProvider
        color="var(--accent)"
        options={{ showSpinner: false }}
        shallowRouting
        height="3px"
      >
        <QueryClientProvider client={queryClient}>
          {children}
          <AppTanStackDevtools />
          <Toast.Provider placement="bottom end" />
        </QueryClientProvider>
      </ProgressProvider>
    </ThemeProvider>
  );
}
