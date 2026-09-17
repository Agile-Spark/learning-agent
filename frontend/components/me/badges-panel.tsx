'use client';

import { userMessageFromApiError } from '@/lib/api/format-error';
import { copy } from '@/lib/i18n';
import { useBadgesQuery } from '@/lib/query/hooks';
import {
  type BadgeCatalogItem,
  type BadgeEarnedItem,
  pendingCatalogItems,
} from '@/lib/schemas/badges';

function kindLabel(kind: string): string {
  return copy.me.badgeKind[kind] ?? copy.me.badgeKindOther(kind);
}

function formatEarnedAt(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    return iso;
  }
  return d.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function EarnedBadgeCard({ item }: { item: BadgeEarnedItem }) {
  return (
    <li className="rounded-2xl border border-black/8 bg-[var(--bg)]/40 px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-medium">{item.title}</p>
        <span className="text-xs tracking-wide text-[var(--muted)] uppercase">
          {kindLabel(item.kind)}
        </span>
      </div>
      {item.description ? (
        <p className="mt-1 text-sm text-[var(--muted)]">{item.description}</p>
      ) : null}
      <p className="mt-2 text-xs text-[var(--muted)]">
        {copy.me.badgeEarnedAt} · {formatEarnedAt(item.earned_at)}
      </p>
    </li>
  );
}

function PendingBadgeCard({ item }: { item: BadgeCatalogItem }) {
  return (
    <li className="rounded-2xl border border-dashed border-black/12 px-4 py-3 opacity-90">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-medium text-[var(--muted)]">{item.title}</p>
        <span className="text-xs tracking-wide text-[var(--muted)] uppercase">
          {kindLabel(item.kind)}
        </span>
      </div>
      {item.description ? (
        <p className="mt-1 text-sm text-[var(--muted)]">{item.description}</p>
      ) : null}
      <p className="mt-2 text-xs text-[var(--muted)]">
        {copy.me.badgesUnlockHint}：{item.unlock_hint}
      </p>
    </li>
  );
}

type Props = {
  enabled: boolean;
};

export function BadgesPanel({ enabled }: Props) {
  const badgesQuery = useBadgesQuery(enabled);

  if (!enabled) {
    return null;
  }

  if (badgesQuery.isPending) {
    return (
      <div className="rounded-3xl bg-white p-7 shadow-sm" aria-busy="true">
        <h2 className="text-xl">{copy.me.badgesTitle}</h2>
        <p className="mt-3 text-[var(--muted)]" role="status">
          {copy.me.badgesLoading}
        </p>
      </div>
    );
  }

  if (badgesQuery.isError) {
    return (
      <div className="rounded-3xl bg-white p-7 shadow-sm" role="alert">
        <h2 className="text-xl">{copy.me.badgesTitle}</h2>
        <p className="mt-3 text-red-800">
          {userMessageFromApiError(badgesQuery.error) ||
            copy.me.badgesLoadError}
        </p>
        <button
          type="button"
          className="mt-4 rounded-full border border-black/15 px-4 py-2"
          onClick={() => {
            void badgesQuery.refetch();
          }}
        >
          {copy.me.retry}
        </button>
      </div>
    );
  }

  const data = badgesQuery.data;
  if (!data) {
    return null;
  }

  const pending = pendingCatalogItems(data.catalog);

  return (
    <div className="rounded-3xl bg-white p-7 shadow-sm">
      <h2 className="text-xl">{copy.me.badgesTitle}</h2>
      <p className="mt-2 text-sm text-[var(--muted)]">{copy.me.badgesHint}</p>

      <section className="mt-6" aria-labelledby="badges-earned-heading">
        <h3 id="badges-earned-heading" className="text-base font-medium">
          {copy.me.badgesEarned}
          <span className="ml-2 text-sm font-normal text-[var(--muted)]">
            ({data.earned.length})
          </span>
        </h3>
        {data.earned.length === 0 ? (
          <div className="mt-3">
            <p className="text-[var(--muted)]">{copy.me.badgesEarnedEmpty}</p>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {copy.me.badgesEarnedEmptyHint}
            </p>
          </div>
        ) : (
          <ul className="mt-3 grid gap-3">
            {data.earned.map((item) => (
              <EarnedBadgeCard key={item.id} item={item} />
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8" aria-labelledby="badges-pending-heading">
        <h3 id="badges-pending-heading" className="text-base font-medium">
          {copy.me.badgesPending}
          <span className="ml-2 text-sm font-normal text-[var(--muted)]">
            ({pending.length})
          </span>
        </h3>
        {pending.length === 0 ? (
          <p className="mt-3 text-[var(--muted)]">
            {copy.me.badgesPendingEmpty}
          </p>
        ) : (
          <ul className="mt-3 grid gap-3">
            {pending.map((item) => (
              <PendingBadgeCard key={item.badge_code} item={item} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
