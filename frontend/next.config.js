/** @type {import('next').NextConfig} */
const nextConfig = {
  // Allow connecting to the backend WebSocket in development
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8080/:path*",
      },
    ];
  },
  // Standalone output for Docker
  output: "standalone",
};

module.exports = nextConfig;
