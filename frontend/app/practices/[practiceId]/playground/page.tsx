import Link from 'next/link';
import { Shell } from '@/components/shell';
export default function Playground() {
  return (
    <Shell>
      <div className="py-12">
        <Link href="/practices" className="text-sm text-[var(--accent)]">
          ← 返回练习记录
        </Link>
        <h1 className="mt-8 text-4xl">Playground</h1>
        <div className="mt-8 rounded-3xl bg-white p-8">
          <p className="text-[var(--muted)]">练习内容将在记录可用后展示。</p>
        </div>
      </div>
    </Shell>
  );
}
