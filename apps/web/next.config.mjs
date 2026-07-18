/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Emit a self-contained server bundle so the production Docker image can run
  // `node server.js` without node_modules. Ignored by Vercel (which builds
  // natively), used by the Docker/Render/Fly path.
  output: "standalone",
};

export default nextConfig;
