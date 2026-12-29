# Web dashboard

All routes are registered in `WebServer._register_routes` in `web/web_server.py`.

## Feature areas and routes

| Area | Pages | API prefix | Who can use it |
|---|---|---|---|
| Home | `/`, `/about` | `/api/joy`, `/api/readme`, `/api/release-notes` | Anyone |
| Mesh | `/mesh`, `/nodes`, `/map`, `/settings` | `/api/nodes`, `/api/map-nodes`, `/api/favorites`, `/api/trace`, `/api/settings`, `/tiles` | Anyone |
| Chat | `/chat`, `/dm` | `/api/history`, `/api/chat-*`, `/api/send`, `/api/dm`, `/api/web-user` | Primary history: anyone. Bot channel: chat password |
| Content | `/joy`, `/history`, `/survival` | `/api/joy*`, `/api/history-*`, `/api/today-in-history` | Anyone |
| Events | `/events` | `/api/events*`, `/events/<id>/...` | View and submit: anyone. Publish and edit: organizer passcode |
| Mesh admin | (on `/nodes`) | `/api/mesh-admin/*` | Mesh admin or site admin |
| Drive | `/files` | `/api/files*` | Pocket ID sign-in or site admin |
| Administration | `/admin`, `/console`, `/storage` | `/api/console`, `/api/storage*`, `/api/pihole` | Site admin |
| Claude | `/claude` | `/api/claude/*` | Site admin |
| Verification code | `/mfa` | `/mfa/code`, `/mfa/release` | Anyone with a passkey; off without `EncryptionKey` |

## Sign-ins

```mermaid
flowchart LR
    anon["Visitor"] --> pub["Public pages"]
    anon -->|chat password| chat["Bot channel chat"]
    anon -->|events passcode| org["Event organizer"]
    anon -->|mesh admin login| madm["Purge nodes"]
    anon -->|Pocket ID| drv["Drive"]
    anon -->|admin login| adm["Console, Storage, Pi-hole, Claude"]
    adm -.also grants.-> madm
    adm -.also grants.-> drv
```

- Passwords come from `meshbot.config` and are read on each check, so changes apply at once.
- State is a signed Flask session cookie. The signing key is made at startup: a restart signs
  everyone out, a hot reload does not.
- Wrong attempts are rate limited per visitor address. `ClientIp` trusts proxy headers only from
  the local reverse proxy (and Cloudflare's header only when the peer is Cloudflare).
- Drive and mesh-admin changes also require a custom request header, as a cross-site guard.

## Front end

Each page is a Jinja template sharing `partials/_header.html`, with its own script in
`web/static/`. Pages refresh by polling. The largest scripts are `events.js`, `files.js` and
`storage.js`; `style.css` is one 5,600-line sheet for every page.
