import { Suspense } from 'react';
import { AccountFrame } from '@/components/auth/account-frame';
import { ResetPasswordForm } from '@/components/auth/reset-password-form';

export default function ResetPasswordPage() {
  return (
    <AccountFrame>
      <Suspense fallback={null}>
        <ResetPasswordForm />
      </Suspense>
    </AccountFrame>
  );
}
