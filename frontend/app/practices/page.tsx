import { Shell } from '@/components/shell';
import { copy } from '@/lib/i18n';
export default function Practices() {
  return (
    <Shell>
      <div className="py-12">
        <h1 className="text-4xl">{copy.nav.practices}</h1>
        <p className="mt-3 text-[var(--muted)]">
          完成的 Playground 会在这里留下足迹。
        </p>
        <div className="mt-10 rounded-3xl border border-dashed p-12 text-center text-[var(--muted)]">
          {copy.empty}
        </div>
      </div>
    </Shell>
  );
}
