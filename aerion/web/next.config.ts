import type { NextConfig } from 'next';
const nextConfig:NextConfig={
 turbopack:{root:process.cwd()},
 outputFileTracingIncludes:{'/api/**':['./data/**/*.json']},
 outputFileTracingExcludes:{'/api/**':['./public/**']},
};
export default nextConfig;
