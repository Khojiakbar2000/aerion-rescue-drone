import type { NextConfig } from 'next';
const nextConfig:NextConfig={
 turbopack:{root:process.cwd()},
 outputFileTracingIncludes:{'/api/**':['./data/**/*.json']},
 outputFileTracingExcludes:{'/api/**':['./public/**']},
 async rewrites(){
  const backend=(process.env.AERION_API_URL||'http://127.0.0.1:8000').replace(/\/$/,'');
  return [{source:'/backend/:path*',destination:`${backend}/:path*`}];
 },
};
export default nextConfig;
