# PM2 VPS deployment

For the existing Ubuntu VPS with Node, npm, PM2, Nginx, Python dependencies and YOLO weights installed. Run from the master checkout as root:

```bash
bash aerion/deploy/start-vps.sh
```

AERION listens publicly through Nginx on **8088**. Next.js stays on loopback **3001**, FastAPI on loopback **8001**. The script replaces only AERION's PM2 entries and creates a dedicated Nginx site; existing sites and applications are retained. TCP 8088 must also be permitted in the provider's firewall if one is enabled. Access the public IP with `:8088`, rather than the private Next.js port.

The frontend is rebuilt with NEXT_PUBLIC_API_URL=/backend and AERION_API_URL=http://127.0.0.1:8001. Nginx proxies /backend/ directly to FastAPI with a 520 MiB request limit and one-hour inference timeout. Video uploads bypass Next.js request buffering. FastAPI's video limit remains 500 MiB. /api/preview, /api/benchmark, /api/activity and /api/vision are handled by Next.js.

The script checks the home page and FastAPI health through Nginx before saving PM2 state. If startup fails, use `pm2 logs aerion-web --nostream --lines 30` and `pm2 logs aerion-api --nostream --lines 30`. `--nostream` returns control to the shell so subsequent commands run.

Camera capture in browsers requires HTTPS or localhost. HTTP on a public IP supports file uploads but browsers generally deny camera access there. Add HTTPS when a hostname or trusted certificate is available.
