# Web dashboard

All routes are registered in `WebServer._register_routes` in `web/web_server.py`.

## Menu layout

The menu is built in `web/templates/partials/_header.html`.

```mermaid
flowchart LR
    nav["Menu bar"] --> dash["Dashboard"]
    nav --> mesh["Mesh"]
    nav --> pages["Joy, History,<br/>Events, Survival"]
    nav --> cloud["O'MalleyLand"]
    nav --> admin["Administration"]
    nav --> about["About (icon)"]
    mesh --> m["Dashboard, Nodes, Map, Chat,<br/>Settings, Bot Test,<br/>mesh admin sign-in or out"]
    cloud --> c["Drive, Photos"]
    admin --> a["Dashboard, Verification code,<br/>Console, Claude, Storage,<br/>Pi-Hole Admin, Pocket ID, Sign out"]
```

- What each visitor sees is decided by their sign-in; see [Access control](access-control.md).
  The menu hides what the server would refuse.
- A signed-in user's name in the header opens **/profile**.
- **Verification code** needs `EncryptionKey`, and **Pi-Hole Admin** needs Pi-hole enabled.
- On a phone-width screen the menu opens from a button in the header.
- On `drive.omalleyland.com` there is no menu: only an **O'MalleyLand** header over the Files page.

The home page (`/`) leads with Joy and upcoming events, above mesh chat and Today in History.
Without access to the Mesh and Events pages, the events are left out and survival tips take the
place of mesh chat. The mesh dashboard (`/mesh`) has chat, node counts, the bot's node and a
mini-map. The full node table is only on `/nodes`.

## Feature areas and routes

"Full view" means a member of `meshbot_admin`; "Mesh access" means `selbtoria` or full view.

| Area | Pages | API and other paths | Needs |
|---|---|---|---|
| Home and content | `/`, `/joy`, `/history`, `/survival`, `/survival/manual/<key>` | `/api/joy*`, `/api/history-calendar`, `/api/history-day`, `/api/today-in-history` | Nothing |
| About | `/about` | `/api/readme`, `/api/release-notes` | Full view |
| Sign-in and profile | `/profile` | `/oidc/login`, `/oidc/callback`, `/oidc/logout`, `/admin/login`, `/admin/logout` | Nothing to start; profile needs a sign-in |
| Mesh | `/mesh`, `/nodes`, `/map`, `/settings` | `/api/nodes`, `/api/map-nodes`, `/api/favorites`, `/api/trace`, `/api/settings`, `/api/channel*`, `/tiles` | Mesh access |
| Chat | `/chat`, `/dm` | `/api/history/<channel>`, `/api/chat-*`, `/api/send`, `/api/dm`, `/api/web-user` | Mesh access; the bot channel also needs the chat password |
| Events | `/events` | `/api/events*`, `/events/<id>/...` | Mesh access; adding needs a Selbtoria or admin sign-in, changing needs the creator or an admin |
| Mesh admin | `/mesh-admin/login`, Purge on `/nodes` | `/mesh-admin/logout`, `/api/mesh-admin/*` | Mesh access, plus the mesh admin login or site admin |
| Drive | `/files` | `/api/files*`, `/drive/login`, `/drive/logout`, `/drive/oidc/*`, `/drive/signed-out` | Drive sign-in or site admin |
| Administration | `/admin`, `/console`, `/storage` | `/api/console`, `/api/storage*`, `/api/pihole` | Site admin |
| Claude | `/claude` | `/api/claude/*` | Site admin |
| Musings | `/musings` | `/api/musings` | Site admin |
| App API | None | `/api/v1/*` | Its own bearer token (`AppApiToken`) |
| Verification code | `/mfa` | `/mfa/code`, `/mfa/release` | A passkey; off without `EncryptionKey` |

## App API

`/api/v1/` is a Flask blueprint (`web/app_api.py`, with the musing routes in
`web/musings_api.py`) for the O'MalleyLand glasses apps. Its routes are listed in the
[README](../../README.md#app-api). The two dashboard widget routes take the token in the body.

## Front end

Each page is a Jinja template sharing `partials/_header.html`, with its own script in
`web/static/`. Pages refresh by polling. The largest scripts are `events.js`, `files.js`,
`storage.js` and `dm.js`. `style.css` is a 5,700-line sheet shared by the pages; Claude, Files, Storage
and the admin dashboard add their own.
