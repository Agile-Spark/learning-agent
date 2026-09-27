'use client';

import type { ComponentProps } from 'react';
import { Link } from '@/i18n/navigation';
import { buttonVariants } from '@heroui/react';

type LinkButtonProps = Omit<ComponentProps<typeof Link>, 'className'> & {
  className?: string;
  fullWidth?: boolean;
  size?: 'sm' | 'md' | 'lg';
  variant?:
    'primary' | 'secondary' | 'tertiary' | 'outline' | 'ghost' | 'danger';
};

export function LinkButton({
  className,
  fullWidth,
  size = 'md',
  variant = 'primary',
  ...props
}: LinkButtonProps) {
  return (
    <Link
      {...props}
      className={buttonVariants({
        className,
        fullWidth,
        size,
        variant,
      })}
    />
  );
}
