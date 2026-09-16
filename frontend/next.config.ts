import type { NextConfig } from 'next';
const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: '/api/backend/health/live',
        destination: `${process.env.API_INTERNAL_URL || 'http://127.0.0.1:3001'}/api/v1/health/live`,
      },
    ];
  },
};
export default nextConfig;
