'use client';

import type { ReactNode } from 'react';
import { AppLayout } from '@/components/app-layout';
import { usePathname } from '@/i18n/navigation';
import { Footer } from '@/views/shell/Footer';
import { Header } from '@/views/shell/Header';

const hiddenNavbarPaths = new Set([
  '/login',
  '/register',
  '/reset-password',
  '/me/profile',
  '/goals/create',
]);

const classroomPath = /^\/goals\/[^/]+\/classroom$/;

function hidesSiteChrome(pathname: string): boolean {
  return hiddenNavbarPaths.has(pathname) || classroomPath.test(pathname);
}

export function SiteShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const showSiteChrome = !hidesSiteChrome(pathname);
  const isFullHeightChat =
    pathname === '/me/profile' ||
    pathname === '/goals/create' ||
    classroomPath.test(pathname);

  return (
    <AppLayout
      data-full-height-chat={isFullHeightChat ? '' : undefined}
      defaultAsideOpen={true}
      navbar={showSiteChrome ? <Header /> : undefined}
      footer={showSiteChrome ? <Footer /> : undefined}
      scrollMode={isFullHeightChat ? 'content' : 'page'}
    >
      {children}
    </AppLayout>
  );
}
