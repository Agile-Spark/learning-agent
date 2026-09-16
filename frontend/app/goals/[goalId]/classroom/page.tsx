import Link from 'next/link';
import { Shell } from '@/components/shell';
export default function Classroom() {
  return (
    <Shell>
      <div className="py-12">
        <Link href="/goals" className="text-sm text-[var(--accent)]">
          ← 返回学习目标
        </Link>
        <h1 className="mt-8 text-4xl">课堂</h1>
        <div className="mt-8 rounded-3xl bg-white p-8">
          <p className="text-[var(--muted)]">课堂互动将在目标确认后开放。</p>
          <button className="mt-6 rounded-full border px-4 py-2">
            语音入口（即将开放）
          </button>
        </div>
      </div>
    </Shell>
  );
}
