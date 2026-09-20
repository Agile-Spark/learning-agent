import { Suspense } from 'react';
import { AccountFrame } from '@/components/auth/account-frame';
import { LoginForm } from '@/components/auth/login-form';

export default function LoginPage() {
  return (
    <AccountFrame>
      <Suspense fallback={null}>
        <LoginForm />
      </Suspense>
    </AccountFrame>
  );
}
