const path = require('node:path');
const root = path.resolve(__dirname, '../..');
module.exports = {apps: [
  {name: 'aerion-api', cwd: path.join(root, 'aerion/api'),
   script: '.venv/bin/uvicorn', interpreter: 'none',
   args: 'app.main:app --host 127.0.0.1 --port 8001',
   instances: 1, env: {PYTHONUNBUFFERED: '1'}},
  {name: 'aerion-web', cwd: path.join(root, 'aerion/web'),
   script: 'node_modules/next/dist/bin/next',
   args: 'start --hostname 127.0.0.1 --port 3001',
   env: {NODE_ENV: 'production', NEXT_PUBLIC_API_URL: '/backend',
         AERION_API_URL: 'http://127.0.0.1:8001'}}
]};
