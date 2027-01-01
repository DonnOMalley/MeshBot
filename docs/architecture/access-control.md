# Access control

## Who signs in, and how

| Sign-in | Checked against | Opens | Lasts |
|---|---|---|---|
| **Sign in** (main site) | Pocket ID client `MeshBotOidc*` | Whatever the user's groups allow | 12 hours |
| Drive | Pocket ID client `DriveOidc*` | The Drive only; any account the client accepts | 12 hours |
| Admin password | `AdminUsername` / `AdminPassword` | Site admin, only while the main-site client is not set up | Browser session |
| Mesh admin | `MeshAdminUsername` / `MeshAdminPassword` | Purging a node | Browser session |
| Chat password | `ChatPassword` | The bot channel's chat (also `!last` by direct message) | Browser session |
| App API token | `AppApiToken`, sent with each call | `/api/v1/` only; blank closes it | One request |
| Passkey | Any passkey, mixed with `EncryptionKey` | A six-digit code on `/mfa` | While the page is in use |

Accounts, passkeys and group membership live in Pocket ID. MeshBot stores no user accounts.

## Groups

| Pocket ID group | Effect |
|---|---|
| `meshbot_admin` | Site admin: every page, including Administration and Claude |
| `selbtoria` (any capitals) | The Mesh and Events pages and APIs; adding events and managing their own |
| `omalleyland` | Shows the O'MalleyLand menu. It is a menu setting only: it grants and removes no access |

Each event records the Pocket ID user ID of the member who added it. That member and admins may
change it; event replies never include the ID.

Groups are read when the user signs in and kept in the session cookie, so a change takes effect at
the next sign-in, or when the 12 hours run out.

Who may sign in to the Drive is set on the Drive's client in Pocket ID (its allowed user groups),
not by MeshBot.

## How a request is checked

Two checks run before every route (and a third refuses event changes without the Events page's header), then the route checks again for what it needs.

```mermaid
flowchart TD
    req["Request"] --> host{"Host is<br/>drive.omalleyland.com?"}
    host -->|yes| dpath{"A Drive path?"}
    dpath -->|no| drefuse["Redirect to /files,<br/>or not found"]
    dpath -->|yes| route
    host -->|no| sel{"A Mesh or Events path?"}
    sel -->|yes| mesh{"Mesh access?"}
    mesh -->|no| refuse["Redirect to the Dashboard,<br/>or 403"]
    mesh -->|yes| route
    sel -->|no| open{"On the limited-view list,<br/>or full view,<br/>or a Drive path with a Drive sign-in?"}
    open -->|no| refuse
    open -->|yes| route["Route's own check<br/>(admin, event creator, chat password, Drive)"]
```

- **Default deny.** The limited view is a list of allowed paths (`_LIMITED_VIEW_PATHS` and its
  prefixes in `common/constants.py`). A new route is closed to the public until it is added there.
  A new Mesh or Events route must be added to `_SELBTORIA_PATHS`, or only admins will reach it.
- **The limited view depends on the main-site client.** While `MeshBotOidc*` is not set there is no
  sign-in to ask for, so every page is open and Administration uses the admin password.
- **The Drive is closed, not open, when its client is not set**, to admins too.
- On `www`, a visit to `/files` without a Drive sign-in goes to the Dashboard. The menu links to
  `/drive/login`, which starts the sign-in.

The app API (`/api/v1/`) is open to every visitor as far as these two checks go, and then checks its
own bearer token on each request. It uses no cookie and no sign-in.

## Protections

| Concern | What does it |
|---|---|
| Sign-in exchange | OpenID Connect authorization code with PKCE; state, nonce, issuer, audience and expiry checked |
| Session state | Signed Flask cookie, `SameSite=Lax`. The signing key is made at startup, so a restart signs everyone out |
| Config changes | Passwords, passcodes and clients are read on every check; changing one ends the sessions it made |
| Password guessing | Sliding-window limits per visitor address for logins, chat password and passkeys |
| Visitor address | Proxy headers believed only from the local reverse proxy, and Cloudflare's only from Cloudflare |
| Cross-site changes | Drive, mesh-admin and event changes need a custom request header |
| Path traversal | The Drive refuses `..`, absolute paths and symlinks |
| The public mesh | `GuardedSerialInterface` refuses every broadcast on the primary channel |
| Secrets in logs | `!last` passwords are redacted before logging |

The signed cookie is readable by its owner. For a signed-in user it holds the name, group flags, Pocket ID user ID and
the profile details shown on `/profile`.
