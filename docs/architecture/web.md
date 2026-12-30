# Web dashboard

All routes are registered in `WebServer._register_routes` in `web/web_server.py`.

## Menu layout

The menu is built in `web/templates/partials/_header.html`.

```mermaid
flowchart LR
    nav["Menu bar"] --> dash["Dashboard"]
    nav --> mesh["Mesh"]
    nav --> pages["Joy, History,<br/>Events, Survival"]
    nav --> cloud["O'Malley Land"]
    nav --> admin["Administration"]
    nav --> about["About (icon)"]
    mesh --> m["Dashboard, Nodes, Map, Chat,<br/>Settings, Bot Test,<br/>mesh admin sign-in or out"]
    cloud --> c["Drive, Photos"]
    admin --> a["Dashboard, Verification code,<br/>Console, Claude, Storage,<br/>Pi-Hole Admin, Pocket ID, Sign out"]
```

- **O'Malley Land** shows only to members of the Pocket ID group `omalleyland` who are signed in to
  MeshBot, while the Drive's sign-in is set up. **Photos** opens the Immich library in a new tab.
- With MeshBot sign-in set up, **Administration** shows only to the Pocket ID group `meshbot_admin`.
  Without it, **Administration** is a sign-in link until a site admin signs in. **Verification code** needs
  `EncryptionKey`, and **Pi-Hole Admin** needs Pi-hole enabled.
- On a phone-width screen the menu opens from a button in the header.
- On `drive.omalleyland.com` there is no menu: only an **O'Malley Land** header over the Files page.

The home page (`/`) leads with Joy and upcoming events, above mesh chat (survival tips when signed out) and Today in History. The
mesh dashboard (`/mesh`) has chat, node counts, the bot's node and a mini-map. The full node table
is only on `/nodes`.

## Feature areas and routes

| Area | Pages | API prefix | Who can use it |
|---|---|---|---|
| Home | `/`, `/about` | `/api/joy`, `/api/readme`, `/api/release-notes` | Anyone |
| Mesh | `/mesh`, `/nodes`, `/map`, `/settings` | `/api/nodes`, `/api/map-nodes`, `/api/favorites`, `/api/trace`, `/api/settings`, `/tiles` | Anyone |
| Chat | `/chat`, `/dm` | `/api/history`, `/api/chat-*`, `/api/send`, `/api/dm`, `/api/web-user` | Primary history: anyone. Bot channel: chat password |
| Content | `/joy`, `/history`, `/survival` | `/api/joy*`, `/api/history-*`, `/api/today-in-history` | Anyone |
| Events | `/events` | `/api/events*`, `/events/<id>/...` | View and submit: anyone. Publish and edit: organizer passcode |
| Mesh admin | `/mesh-admin/login`, Purge on `/nodes` | `/api/mesh-admin/*` | Mesh admin or site admin |
| Profile | `/profile` | | MeshBot Pocket ID sign-in |
| Drive | `/files`, `/drive/login`, `/drive/logout`, `/drive/oidc/*` | `/api/files*` | Pocket ID sign-in or site admin |
| Administration | `/admin`, `/admin/login`, `/console`, `/storage` | `/api/console`, `/api/storage*`, `/api/pihole` | Site admin |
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
- The Drive has no password of its own. It uses Pocket ID (OpenID Connect with PKCE), on the Drive's
  host name or on the main site; other host names send the browser to the main site first. Every Pocket ID
  account gets full use of the Drive. A sign-in lasts 12 hours.
- With Pocket ID not set up, the Drive is closed to everyone, site admin included.
- On the Drive's host name, pages outside the Drive redirect to `/files` and other requests are
  refused.
- Wrong password attempts are rate limited per visitor address. `ClientIp` trusts proxy headers only from
  the local reverse proxy (and Cloudflare's header only when the peer is Cloudflare).
- Drive and mesh-admin changes also require a custom request header, as a cross-site guard.

## Front end

Each page is a Jinja template sharing `partials/_header.html`, with its own script in
`web/static/`. Pages refresh by polling. The largest scripts are `events.js`, `files.js`,
`storage.js` and `dm.js`. `style.css` is a 5,600-line sheet shared by the pages; Claude, Files, Storage
and the admin dashboard add their own.
