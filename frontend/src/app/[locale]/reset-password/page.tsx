import { Suspense } from 'react';
import { AccountFrame } from '@/components/account-frame';
import { ResetPasswordForm } from '@/views/reset-password-form';

export default function ResetPasswordPage() {
  return (
    <AccountFrame>
      <Suspense fallback={null}>
        <ResetPasswordForm />
      </Suspense>
    </AccountFrame>
  );
}
