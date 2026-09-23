import type { NextConfig } from 'next';
import createNextIntlPlugin from 'next-intl/plugin';

const withNextIntl = createNextIntlPlugin('./i18n/request.ts');

const apiInternalUrl = process.env.API_INTERNAL_URL || 'http://127.0.0.1:3001';

const nextConfig: NextConfig = {
  allowedDevOrigins: ['127.0.0.1'],
  async rewrites() {
    return [
      {
        source: '/api/backend-v2/:path*',
        destination: `${apiInternalUrl}/api/v2/:path*`,
      },
      {
        source: '/api/backend/:path*',
        destination: `${apiInternalUrl}/api/v1/:path*`,
      },
    ];
  },
};

export default withNextIntl(nextConfig);
