'use client';

import { createNavigation } from 'next-intl/navigation';
import { useRouter as useProgressRouter } from '@bprogress/next/app';
import { routing } from './routing';

const navigation = createNavigation(routing);

export const { Link, redirect, usePathname, getPathname } = navigation;

export function useRouter() {
  return useProgressRouter({
    customRouter: navigation.useRouter,
  });
}
