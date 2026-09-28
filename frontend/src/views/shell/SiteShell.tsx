'use client';

import type { ReactNode } from 'react';
import { AppLayout } from '@/components/app-layout';
import { usePathname } from '@/i18n/navigation';
import { Footer } from '@/views/shell/Footer';
import { Header } from '@/views/shell/Header';

const accountPaths = new Set(['/login', '/register', '/reset-password']);

export function SiteShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const showSiteChrome = !accountPaths.has(pathname);

  return (
    <AppLayout
      defaultAsideOpen={true}
      navbar={showSiteChrome ? <Header /> : undefined}
      footer={showSiteChrome ? <Footer /> : undefined}
    >
      {children}
    </AppLayout>
  );
}
