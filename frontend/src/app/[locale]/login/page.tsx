import { Suspense } from 'react';
import { AccountFrame } from '@/components/account-frame';
import { LoginForm } from '@/views/login-form';

export default function LoginPage() {
  return (
    <AccountFrame>
      <Suspense fallback={null}>
        <LoginForm appearance="clerk" entry="login" />
      </Suspense>
    </AccountFrame>
  );
}
