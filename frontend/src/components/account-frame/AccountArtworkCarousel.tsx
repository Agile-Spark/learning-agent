'use client';

import { useEffect, useState, useSyncExternalStore } from 'react';
import Image from 'next/image';
import { useTranslations } from 'next-intl';
import { Button } from '@heroui/react';

const slides = [
  { image: '/auth-carousel/goals.jpg', key: 'goals' },
  { image: '/auth-carousel/mentor.jpg', key: 'mentor' },
  { image: '/auth-carousel/practice.jpg', key: 'practice' },
] as const;

function subscribeToMotionPreference(onChange: () => void) {
  const media = window.matchMedia('(prefers-reduced-motion: reduce)');
  media.addEventListener('change', onChange);
  return () => media.removeEventListener('change', onChange);
}

function getMotionPreference() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function AccountArtworkCarousel() {
  const t = useTranslations('auth.carousel');
  const [activeIndex, setActiveIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const reducedMotion = useSyncExternalStore(
    subscribeToMotionPreference,
    getMotionPreference,
    () => false
  );
  const activeSlide = slides[activeIndex] ?? slides[0];

  useEffect(() => {
    if (paused || reducedMotion) return;
    const timer = window.setInterval(
      () => setActiveIndex((current) => (current + 1) % slides.length),
      6000
    );
    return () => window.clearInterval(timer);
  }, [activeIndex, paused, reducedMotion]);

  return (
    <aside
      aria-label={t('label')}
      className="relative hidden min-h-170 overflow-hidden bg-[#123b68] text-white lg:block"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) {
          setPaused(false);
        }
      }}
    >
      {slides.map((slide, index) => (
        <div
          key={slide.key}
          aria-hidden={index !== activeIndex}
          className={`absolute inset-0 transition-opacity duration-700 motion-reduce:transition-none ${index === activeIndex ? 'opacity-100' : 'opacity-0'}`}
        >
          <Image
            src={slide.image}
            alt=""
            fill
            sizes="(min-width: 1024px) 50vw, 100vw"
            className="object-cover"
            preload={index === 0}
          />
        </div>
      ))}
      <div className="pointer-events-none absolute inset-0 bg-linear-to-b from-[#08243b]/5 via-transparent to-[#071b34]/85" />
      <div className="absolute inset-x-0 bottom-0 flex flex-col gap-8 p-10 xl:p-14">
        <div aria-live={paused ? 'polite' : 'off'} className="max-w-md">
          <p className="mb-3 text-xs font-semibold tracking-[0.25em] text-sky-200 uppercase">
            {t('eyebrow')}
          </p>
          <h2 className="text-3xl leading-tight font-semibold tracking-tight xl:text-4xl">
            {t(`${activeSlide.key}.title`)}
          </h2>
          <p className="mt-3 max-w-sm text-sm leading-relaxed text-white/85 xl:text-base">
            {t(`${activeSlide.key}.description`)}
          </p>
        </div>
        <div className="flex items-center gap-2" aria-label={t('controls')}>
          {slides.map((slide, index) => (
            <Button
              key={slide.key}
              isIconOnly
              variant="ghost"
              aria-label={t('showSlide', { number: index + 1 })}
              aria-current={index === activeIndex ? 'true' : undefined}
              onPress={() => setActiveIndex(index)}
              className={`h-11 min-w-11 rounded-full border border-white/30 p-0 text-white hover:bg-white/15 ${index === activeIndex ? 'bg-white/25' : 'bg-transparent'}`}
            >
              <span
                aria-hidden="true"
                className={`block h-1.5 rounded-full bg-white transition-all motion-reduce:transition-none ${index === activeIndex ? 'w-5' : 'w-1.5'}`}
              />
            </Button>
          ))}
        </div>
      </div>
    </aside>
  );
}
