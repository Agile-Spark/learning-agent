import { HealthStatus } from '@/components/health-status';
import { Shell } from '@/components/shell';
import { copy } from '@/lib/i18n';
export default function Home() {
  return (
    <Shell>
      <section className="grid gap-8 py-12 md:grid-cols-[1.4fr_1fr]">
        <div>
          <p className="mb-3 text-sm tracking-[.25em] text-[var(--accent)] uppercase">
            {copy.subtitle}
          </p>
          <h1 className="max-w-xl text-5xl leading-tight">
            你好，学习者。
            <br />
            今天想推进哪一步？
          </h1>
          <div className="mt-8 flex gap-3">
            <a
              className="rounded-full bg-[var(--accent)] px-5 py-3 text-white"
              href="/goals"
            >
              查看学习目标
            </a>
            <a
              className="rounded-full border border-black/15 px-5 py-3"
              href="/practices"
            >
              浏览练习记录
            </a>
          </div>
        </div>
        <div className="rounded-3xl bg-white p-7 shadow-sm">
          <h2 className="text-xl">个人画像</h2>
          <p className="mt-3 text-[var(--muted)]">
            完成画像后，学习目标会更贴合你的节奏。
          </p>
          <button className="mt-6 rounded-full border px-4 py-2">
            设置画像（即将开放）
          </button>
          <div className="mt-8 border-t pt-4">
            <HealthStatus />
          </div>
        </div>
      </section>
    </Shell>
  );
}
