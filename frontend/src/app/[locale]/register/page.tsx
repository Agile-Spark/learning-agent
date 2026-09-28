import { Suspense } from 'react';
import { AccountFrame } from '@/components/account-frame';
import { LoginForm } from '@/views/login-form';

export default function RegisterPage() {
  return (
    <AccountFrame>
      <Suspense fallback={null}>
        <LoginForm entry="register" />
      </Suspense>
    </AccountFrame>
  );
}
