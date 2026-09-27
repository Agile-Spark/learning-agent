import { Suspense } from 'react';
import { AccountFrame } from '@/components/account-frame';
import { LoginForm } from '@/views/login-form';

export default function LoginPage() {
  return (
    <AccountFrame tone="login" layout="centered">
      <Suspense fallback={null}>
        <LoginForm entry="login" />
      </Suspense>
    </AccountFrame>
  );
}
