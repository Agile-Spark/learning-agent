import { Suspense } from 'react';
import { AccountFrame } from '@/components/auth/account-frame';
import { RegisterRedirect } from '@/components/auth/register-redirect';

export default function RegisterPage() {
  return (
    <AccountFrame>
      <Suspense fallback={null}>
        <RegisterRedirect />
      </Suspense>
    </AccountFrame>
  );
}
