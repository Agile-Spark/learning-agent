'use client';
import { useEffect, useState } from 'react';
import { checkHealth } from '@/lib/health';
export function HealthStatus() {
  const [state, setState] = useState<'loading' | 'ok' | 'error'>('loading');
  const run = () => {
    const c = new AbortController();
    const t = setTimeout(() => c.abort(), 4000);
    checkHealth(c.signal)
      .then(() => setState('ok'))
      .catch(() => setState('error'))
      .finally(() => clearTimeout(t));
  };
  useEffect(run, []);
  return (
    <div className="text-sm text-[var(--muted)]" role="status">
      {state === 'loading' ? (
        '正在连接服务…'
      ) : state === 'ok' ? (
        '服务已连接'
      ) : (
        <button className="underline" onClick={run}>
          连接失败，重试
        </button>
      )}
    </div>
  );
}
