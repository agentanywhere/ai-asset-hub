# Put the Hub behind TLS and a reverse proxy

**Goal:** serve the web interface, the API and the public key document from one
HTTPS origin, for example `https://hub.example.com`.

**Prerequisites:** a production stack from
[Run with Docker Compose](run-with-docker-compose.md#production) or
[Helm](deploy-with-helm.md), a certificate for your hostname, and a reverse
proxy or ingress you control. Nothing in this repository terminates TLS.

## Contents

- [What sits behind the proxy](#what-sits-behind-the-proxy)
- [1. Route the paths](#1-route-the-paths)
- [2. Set the public URLs](#2-set-the-public-urls)
- [3. Pass the client address](#3-pass-the-client-address)
- [4. Allow uploads and long requests](#4-allow-uploads-and-long-requests)
- [5. Decide how clients reach object storage](#5-decide-how-clients-reach-object-storage)
- [Example](#example)
- [Check that it worked](#check-that-it-worked)
- [If it did not work](#if-it-did-not-work)

## What sits behind the proxy

| service | in-container port | Compose host port | serves |
|---|---|---|---|
| `frontend` (Next.js) | 3000 | 9000 | the web interface; it also forwards `/api/v1/*`, `/.well-known/hub-keys`, `/api/docs`, `/api/redoc` and `/openapi.json` to the API |
| `api` (FastAPI, Uvicorn) | 8000 | 9001 | `/api/v1/*`, `/api/health`, `/api/health/ready`, `/.well-known/hub-keys`, `/openapi.json`, `/api/docs`, and `/metrics` when enabled |

The browser always calls the API on its own origin (`/api/v1/...`), so the
sign-in cookie is sent. The frontend's forwarding is set by
`frontend/next.config.js` from `NEXT_PUBLIC_API_URL`, which is fixed when the
frontend image is built.

## 1. Route the paths

Send these paths to the API (port 8000 inside the network, 9001 on a Compose
host) and everything else to the frontend (3000, or 9000):

| path | to |
|---|---|
| `/api/` (prefix) | API |
| `/.well-known/hub-keys` | API |
| `/openapi.json` | API |
| everything else | frontend |

Routing `/.well-known/hub-keys` straight to the API matters most: receipt
verifiers fetch it, and a proxy that answers it with an HTML page breaks every
verification. Keep `/metrics` off the public origin unless you mean to expose
it; it needs `METRICS_TOKEN` as a bearer token either way.

The Helm chart's ingress follows the same idea for `/api` and `/`; see
[Deploy with Helm](deploy-with-helm.md).

## 2. Set the public URLs

In the production `.env` (or the matching Helm values), every URL a browser or
email link uses must be the public HTTPS origin:

```sh
API_PUBLIC_URL=https://hub.example.com
FRONTEND_BASE_URL=https://hub.example.com
CORS_ORIGINS=["https://hub.example.com"]
```

- `FRONTEND_BASE_URL` builds password-reset links and is the `issuer` in the
  key document.
- `CORS_ORIGINS` must list explicit origins; `*` is refused at startup.
- A non-loopback `FRONTEND_BASE_URL` or `API_PUBLIC_URL` also marks the
  deployment as production-shaped, which stops `DEMO_MODE` from publishing demo
  credentials.

`NEXT_PUBLIC_API_URL` is the address the frontend server itself uses to reach
the API, for server-side rendering and for its forwarding. It must be reachable
from inside the frontend container. The production Compose default is
`http://api:8000`, inside the Compose network; `docker-compose.prod.env.example`
uses the public origin instead. Either works if the frontend can reach it.
Because it is baked in at build time, rebuild the frontend image after
changing it.

## 3. Pass the client address

The Hub keys its per-address login and password-reset rate limits, and the
`ip` in login audit events, on the client address (`client_ip` in
`backend/app/core/rate_limit.py`). It works it out like this:

- With `TRUSTED_PROXIES` empty, the default, `X-Forwarded-For` is ignored and
  the address is the TCP peer, which behind a proxy is the proxy itself.
- With `TRUSTED_PROXIES` set to IPs or CIDRs, and the TCP peer inside one of
  them, the Hub reads `X-Forwarded-For` from the right and takes the first
  address that is not a trusted proxy. Entries further left, which a client
  could have written, are ignored.

So:

1. Set `TRUSTED_PROXIES` to the address or network the API sees your proxy
   connect from, for example `TRUSTED_PROXIES=172.18.0.0/16` for a proxy on the
   Compose network. With Compose, put it in `.env` and recreate the API
   (`docker compose up -d api`). On Helm, set `api.env.trustedProxies`.
2. Have the proxy set `X-Forwarded-For` to the client address, replacing any
   value the client sent (nginx: `proxy_set_header X-Forwarded-For $remote_addr;`).
3. Check: sign in once through the proxy, then read the newest `login` audit
   event (`GET /api/v1/audit/events?action=login&limit=1`). Its `details.ip`
   must be your own address, not the proxy's.

## 4. Allow uploads and long requests

- Raise the proxy's request-body limit to the largest file you will upload
  through the API. Module packages are capped at 200 MiB by the API itself.
- Keep the proxy's idle timeout to the upstream below 120 seconds. Uvicorn in
  the API image closes idle keep-alive connections after 120 seconds
  (`--timeout-keep-alive 120` in `backend/Dockerfile`).
- Custody ingest from a URI runs inside the request, so allow a read timeout
  long enough for the largest file the Hub will fetch.

## 5. Decide how clients reach object storage

Presigned upload and download URLs (`…/content/presign-upload`,
`…/content/download-url`) are signed for `MINIO_ENDPOINT`, which is `seaweedfs:9000`
in the Compose files. A client outside the Compose network cannot reach that
host. Either:

- publish the object store under a hostname that both the API and clients can
  reach, set `MINIO_ENDPOINT` to it and `MINIO_SECURE=true` if it uses TLS; or
- use `GET …/content/download` and `POST …/content/upload`, which stream
  through the API. The code comments describe this as fine for files of around
  100 MB and wrong for multi-gigabyte files.

## Example

An nginx server block that implements the routing above. It is illustrative:
nothing in this repository runs or tests it. Adjust names, certificate paths
and limits.

```nginx
server {
    listen 443 ssl;
    server_name hub.example.com;
    ssl_certificate     /etc/ssl/hub.example.com.crt;
    ssl_certificate_key /etc/ssl/hub.example.com.key;
    client_max_body_size 256m;

    location /api/                  { proxy_pass http://127.0.0.1:9001; include proxy_common.conf; }
    location = /.well-known/hub-keys { proxy_pass http://127.0.0.1:9001; include proxy_common.conf; }
    location = /openapi.json        { proxy_pass http://127.0.0.1:9001; include proxy_common.conf; }
    location /                      { proxy_pass http://127.0.0.1:9000; include proxy_common.conf; }
}
```

```nginx
# proxy_common.conf
proxy_set_header Host $host;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_read_timeout 300s;
```

## Check that it worked

```sh
curl -s https://hub.example.com/api/health/ready
curl -s https://hub.example.com/api/v1/edition | python3 -m json.tool
python3 scripts/assert_hub_keys.py \
  --url https://hub.example.com/.well-known/hub-keys \
  --expected-kid hub-prod-2026
```

The first returns `{"status":"ready","database":"ok"}`. The edition response
shows `frontend_base_url` as your public origin. The key assertion passes with
your configured identifier. Then open `https://hub.example.com` in a browser
and sign in.

## If it did not work

| what you see | cause and fix |
|---|---|
| `response is HTML, not a Hub key document` | `/.well-known/hub-keys` reaches the frontend or an error page; route it to the API |
| sign-in succeeds but the next page asks you to sign in again | the browser dropped the `auth_token` cookie; it is marked `Secure` unless `DEBUG=true`, so serve the interface over HTTPS |
| the API refuses to start naming `CORS_ORIGINS` | the value contains `*`; list explicit origins |
| password-reset links point at `localhost` | `FRONTEND_BASE_URL` is still the development default |
| presigned URLs fail from outside | see step 5 |
| 413 from the proxy on upload | raise the request-body limit |
| everyone hits the login rate limit together | `TRUSTED_PROXIES` is empty or does not contain the proxy's address, so every client counts as the proxy (step 3) |
