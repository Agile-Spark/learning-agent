'use client';

import { createNavigation } from 'next-intl/navigation';
import { useRouter as useProgressRouter } from '@bprogress/next/app';
import { routing } from './routing';

const navigation = createNavigation(routing);

export const { Link, redirect, usePathname, getPathname } = navigation;

type AppRouter = ReturnType<typeof navigation.useRouter>;

export function useRouter(): AppRouter {
  return useProgressRouter({
    customRouter: navigation.useRouter,
  }) as AppRouter;
}
