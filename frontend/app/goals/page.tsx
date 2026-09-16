import { Shell } from '@/components/shell';
import { copy } from '@/lib/i18n';
export default function Goals() {
  return (
    <Shell>
      <div className="py-12">
        <h1 className="text-4xl">{copy.nav.goals}</h1>
        <p className="mt-3 text-[var(--muted)]">
          从一个清晰的问题开始，逐步形成学习计划。
        </p>
        <div className="mt-10 rounded-3xl border border-dashed p-12 text-center">
          <p className="text-[var(--muted)]">{copy.empty}</p>
          <button className="mt-5 rounded-full bg-[var(--accent)] px-5 py-3 text-white">
            创建学习目标（即将开放）
          </button>
        </div>
      </div>
    </Shell>
  );
}
