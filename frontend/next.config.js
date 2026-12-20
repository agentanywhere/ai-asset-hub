/** @type {import('next').NextConfig} */
const fs = require('fs');
const path = require('path');

const commercialGovernancePage = path.resolve(
  __dirname,
  'components/aihub-commercial/admin/governance/page.tsx',
);
const unavailableGovernancePage = path.resolve(
  __dirname,
  'lib/commercial-governance-unavailable.tsx',
);

const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  webpack(config) {
    config.resolve.alias['@aihub-commercial/governance'] = fs.existsSync(
      commercialGovernancePage,
    )
      ? commercialGovernancePage
      : unavailableGovernancePage;
    return config;
  },
  async rewrites() {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:9001';
    return [
      { source: '/.well-known/hub-keys', destination: `${apiUrl}/.well-known/hub-keys` },
      { source: '/api/v1/:path*', destination: `${apiUrl}/api/v1/:path*` },
      // Browser-facing OpenAPI UI (help / quickstart links must not use Docker DNS).
      { source: '/api/docs', destination: `${apiUrl}/api/docs` },
      { source: '/api/docs/', destination: `${apiUrl}/api/docs` },
      { source: '/api/redoc', destination: `${apiUrl}/api/redoc` },
      { source: '/api/openapi.json', destination: `${apiUrl}/openapi.json` },
      { source: '/openapi.json', destination: `${apiUrl}/openapi.json` },
    ];
  },
};

module.exports = nextConfig;
