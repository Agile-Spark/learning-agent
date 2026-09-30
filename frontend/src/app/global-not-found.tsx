import { cookies } from 'next/headers';
import Link from 'next/link';
import { AnomalyBoxFrame } from '@/components/anomaly-box/AnomalyBoxFrame';
import { ThemeScript } from '@/components/providers';
import en from '@/messages/en.json';
import zh from '@/messages/zh.json';
import { fonts } from '@/themes/fonts';
import { buttonVariants, cn } from '@heroui/react';
import '@/themes/globals.css';

const catalogs = { en, zh } as const;

export default async function GlobalNotFound() {
  const cookieStore = await cookies();
  const cookieLocale = cookieStore.get('NEXT_LOCALE')?.value;
  const locale = cookieLocale === 'en' ? 'en' : 'zh';
  const copy = catalogs[locale].anomalyBox['404'];

  return (
    <html lang={locale} className="overflow-x-clip" suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body
        className={cn(
          'min-h-dvh overflow-x-clip font-sans text-foreground antialiased',
          fonts.sans.variable
        )}
      >
        <AnomalyBoxFrame
          priority
          action={
            <Link
              className={buttonVariants()}
              href={locale === 'en' ? '/en' : '/'}
            >
              {copy.action}
            </Link>
          }
          className="min-h-dvh"
          description={copy.description}
          kind="404"
          title={copy.title}
        />
      </body>
    </html>
  );
}
