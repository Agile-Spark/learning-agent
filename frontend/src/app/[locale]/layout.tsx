import type { PropsWithChildren } from 'react';
import { NextIntlClientProvider } from 'next-intl';
import { getMessages } from 'next-intl/server';
import { AppLayout } from '@/components/app-layout';
import { Providers } from '@/components/providers';
import { routing } from '@/i18n/routing';
import { fonts } from '@/themes/fonts';
import { Footer } from '@/views/shell/Footer';
import { Header } from '@/views/shell/Header';
import { cn } from '@heroui/react';
import '@/themes/globals.css';

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export default async function LocaleLayout(
  props: PropsWithChildren<PageProps>
) {
  const { locale } = await props.params;
  const messages = await getMessages();

  return (
    <html lang={locale} suppressHydrationWarning>
      <head>
        <link
          rel="apple-touch-icon"
          sizes="180x180"
          href="/favicons/apple-touch-icon.png"
        />
        <link rel="shortcut icon" href="/favicons/favicon-96x96.png" />
        <link rel="icon" href="/favicons/favicon.ico" />
        <link rel="manifest" href="/favicons/site.webmanifest" />
      </head>
      <body
        className={cn(
          'min-h-screen overflow-x-clip font-sans text-foreground antialiased',
          fonts.sans.variable
        )}
      >
        <NextIntlClientProvider locale={locale} messages={messages}>
          <Providers>
            <AppLayout
              defaultAsideOpen={true}
              navbar={<Header />}
              footer={<Footer />}
            >
              {props.children}
            </AppLayout>
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
