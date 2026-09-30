import type { NextConfig } from 'next';
import createNextIntlPlugin from 'next-intl/plugin';

const withNextIntl = createNextIntlPlugin('./src/i18n/request.ts');

const apiInternalUrl = process.env.API_INTERNAL_URL || 'http://127.0.0.1:3001';

const nextConfig: NextConfig = {
  allowedDevOrigins: ['127.0.0.1'],
  experimental: {
    // Root layout is app/[locale], so unmatched URLs need their own document.
    globalNotFound: true,
  },
  async rewrites() {
    return {
      fallback: [
        {
          source: '/api/backend/:path*',
          destination: `${apiInternalUrl}/api/v2/:path*`,
        },
      ],
    };
  },
};

export default withNextIntl(nextConfig);
