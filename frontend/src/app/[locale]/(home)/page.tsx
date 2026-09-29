import { useTranslations } from 'next-intl';
import { LinkButton } from '@/components/link-button';
import { Link } from '@/i18n/navigation';
import { Shell } from '@/views/shell';
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  CirclePlay,
  Sparkles,
} from '@gravity-ui/icons';

const featureIcons = [Sparkles, CirclePlay, Check] as const;

export default function Home() {
  const t = useTranslations('home');

  return (
    <Shell fullWidth>
      <main className="relative isolate overflow-hidden bg-[#ebf5ff] text-[#0a0d12]">
        <div
          className="pointer-events-none absolute inset-0 -z-10 overflow-hidden"
          aria-hidden="true"
        >
          <div className="absolute top-40 -left-24 size-64 rounded-full bg-[#d3f6e3]/70 blur-3xl" />
          <div className="absolute top-20 right-[-7rem] size-80 rounded-full bg-[#f1e6ff]/75 blur-3xl" />
          <div className="absolute bottom-0 left-1/3 size-72 rounded-full bg-[#fff2be]/55 blur-3xl" />
        </div>
        <section className="mx-auto flex max-w-7xl flex-col items-center px-5 pt-20 pb-24 text-center sm:px-8 sm:pt-28 lg:px-12 lg:pt-36 lg:pb-32">
          <div className="max-w-4xl">
            <p className="mx-auto mt-8 max-w-2xl text-base leading-7 tracking-[-0.01em] text-[#535862] sm:text-lg sm:leading-8">
              {t('description')}
            </p>
            <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
              <LinkButton
                href="/goals/create"
                size="lg"
                className="group rounded-full bg-[#181d27] px-8 text-white shadow-[0_1px_2px_rgba(10,13,18,0.8),0_0_0_1px_#0a0d12] hover:bg-[#2d3440]"
              >
                {t('primaryCta')}
                <ArrowUpRight
                  className="size-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                  aria-hidden="true"
                />
              </LinkButton>
              <Link
                href="#how-it-works"
                className="group inline-flex h-11 items-center gap-2 px-2 text-sm font-medium text-[#535862] hover:text-[#0a0d12]"
              >
                {t('secondaryCta')}
                <ChevronRight
                  className="size-4 transition-transform group-hover:translate-x-1"
                  aria-hidden="true"
                />
              </Link>
            </div>
            <div className="mt-12 flex items-center justify-center gap-3 text-sm text-[#535862]">
              <div className="flex -space-x-2" aria-hidden="true">
                {['bg-[#d4eaa5]', 'bg-[#f1c76f]', 'bg-[#b8d3cb]'].map(
                  (color, index) => (
                    <span
                      key={color}
                      className={`flex size-8 items-center justify-center rounded-full border-2 border-[#ebf5ff] ${color} text-xs font-medium text-[#0a0d12]`}
                    >
                      {['A', 'M', 'K'][index]}
                    </span>
                  )
                )}
              </div>
              <span>{t('socialProof')}</span>
            </div>
          </div>

          <div className="relative mx-auto mt-20 w-full max-w-4xl sm:mt-24">
            <div
              className="absolute -inset-5 rounded-[2.5rem] bg-[#cce7ff]/60 blur-2xl"
              aria-hidden="true"
            />
            <div className="relative rounded-[2rem] bg-[#fafdff] p-3 sm:rounded-[2.25rem] sm:p-5">
              <div className="rounded-[1.5rem] bg-[#cce7ff] p-5 text-left sm:rounded-[1.75rem] sm:p-8">
                <div className="flex items-center justify-between gap-4">
                  <div>
                    <p className="text-[10px] font-semibold tracking-[0.14em] text-[#535862] uppercase">
                      {t('cardLabel')}
                    </p>
                    <p className="mt-2 text-xl leading-tight font-medium tracking-[-0.03em] text-[#0a0d12] sm:text-3xl">
                      {t('cardTitle')}
                    </p>
                  </div>
                  <span className="shrink-0 rounded-full bg-[#fafdff]/80 px-3 py-1.5 text-xs font-medium text-[#535862]">
                    {t('cardStatus')}
                  </span>
                </div>
                <div className="mt-7 grid gap-3 sm:grid-cols-3">
                  {[t('cardStep1'), t('cardStep2'), t('cardStep3')].map(
                    (step, index) => (
                      <div
                        key={step}
                        className="rounded-2xl bg-[#fafdff]/80 p-4"
                      >
                        <span
                          className={`flex size-8 items-center justify-center rounded-full text-xs font-medium ${index === 0 ? 'bg-[#181d27] text-white' : 'bg-[#ebf5ff] text-[#535862]'}`}
                        >
                          {index === 0 ? (
                            <Check className="size-4" aria-hidden="true" />
                          ) : (
                            index + 1
                          )}
                        </span>
                        <p className="mt-4 text-sm leading-5 font-medium tracking-[-0.01em] text-[#0a0d12]">
                          {step}
                        </p>
                      </div>
                    )
                  )}
                </div>
                <div className="mt-8 flex items-center justify-between rounded-xl bg-[#181d27] px-4 py-3 text-white">
                  <span className="text-sm font-medium">{t('cardFooter')}</span>
                  <ArrowUpRight className="size-4" aria-hidden="true" />
                </div>
              </div>
            </div>
            <div className="absolute -right-2 -bottom-6 rounded-2xl bg-[#d3f6e3] px-4 py-3 text-left sm:-right-6">
              <p className="text-[10px] font-semibold tracking-[0.12em] text-[#535862] uppercase">
                {t('floatingLabel')}
              </p>
              <p className="mt-1 text-sm font-medium text-[#0a0d12]">
                {t('floatingValue')}
              </p>
            </div>
          </div>
        </section>

        <section id="how-it-works" className="bg-[#fafdff]">
          <div className="mx-auto max-w-7xl px-5 py-24 sm:px-8 lg:px-12 lg:py-32">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-semibold tracking-[0.16em] text-[#0099ff] uppercase">
                {t('featuresEyebrow')}
              </p>
              <h2 className="mt-4 text-4xl leading-tight font-medium tracking-[-0.055em] text-[#0a0d12] sm:text-6xl">
                {t('featuresTitle')}
              </h2>
              <p className="mt-6 text-base leading-7 tracking-[-0.01em] text-[#535862] sm:text-lg">
                {t('featuresDescription')}
              </p>
            </div>
            <div className="mt-16 grid gap-5 md:grid-cols-3">
              {[1, 2, 3].map((number, index) => {
                const Icon = featureIcons[index]!;
                const surfaces = [
                  'bg-[#f1e6ff]',
                  'bg-[#d3f6e3]',
                  'bg-[#fff2be]',
                ];
                return (
                  <article
                    key={number}
                    className={`rounded-[2rem] ${surfaces[index]} p-8 sm:p-10`}
                  >
                    <div className="flex size-11 items-center justify-center rounded-full bg-[#fafdff]/80 text-[#0a0d12]">
                      <Icon className="size-5" aria-hidden="true" />
                    </div>
                    <p className="mt-12 text-xs font-semibold tracking-[0.14em] text-[#535862] uppercase">
                      0{number}
                    </p>
                    <h3 className="mt-3 text-2xl leading-tight font-medium tracking-[-0.04em] text-[#0a0d12]">
                      {t(`feature${number}Title`)}
                    </h3>
                    <p className="mt-4 text-sm leading-6 tracking-[-0.01em] text-[#535862]">
                      {t(`feature${number}Body`)}
                    </p>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:px-12 lg:py-28">
          <div className="flex flex-col items-center justify-between gap-8 rounded-[2rem] bg-[#181d27] px-6 py-12 text-center sm:px-12 md:flex-row md:text-left lg:px-16">
            <div>
              <p className="text-xs font-semibold tracking-[0.16em] text-[#cce7ff] uppercase">
                {t('bottomEyebrow')}
              </p>
              <h2 className="mt-4 max-w-2xl text-3xl leading-tight font-medium tracking-[-0.05em] text-white sm:text-5xl">
                {t('bottomTitle')}
              </h2>
            </div>
            <LinkButton
              href="/goals/create"
              size="lg"
              className="group shrink-0 rounded-full bg-white px-8 text-[#181d27] hover:bg-[#cce7ff]"
            >
              {t('primaryCta')}
              <ArrowUpRight
                className="size-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                aria-hidden="true"
              />
            </LinkButton>
          </div>
        </section>
      </main>
    </Shell>
  );
}
