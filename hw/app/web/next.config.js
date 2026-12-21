/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // ให้ forbidden() ตอบ HTTP 403 จริง (G12)
  experimental: { authInterrupts: true },
  poweredByHeader: false,
  // pg ใช้ native bindings แบบ optional — ไม่ให้ bundler รวมเข้า server bundle
  serverExternalPackages: ['pg'],
  // build ใน Docker ไม่ต้องหยุดเพราะ lint/type (ตรวจด้วย tsc แยก)
  eslint: { ignoreDuringBuilds: true },
};

module.exports = nextConfig;
