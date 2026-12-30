# Decisions

Choices already in the code, so they are not reopened by accident. Add one when a choice would be
hard to guess from the code, and mark it replaced instead of deleting it.

| # | Decision | Why | Cost |
|---|---|---|---|
| 1 | The bot never publishes on the primary channel, enforced in the radio connection itself (v0.13.67) | It is the public channel; a rule in each sender would be forgotten by the next one | Bot features need a second channel |
| 2 | Sign-in is delegated to Pocket ID over OpenID Connect (v0.13.62) | Passkeys, one place for accounts, no password store here | Pocket ID must be up to sign in |
| 3 | The Drive and the main site are separate clients with separate sessions (v0.13.72) | Signing in to the site must not open the files | Two clients to configure, two sign-ins |
| 4 | Access is default deny, by path list (v0.13.73) | A new page starts hidden | Lists sit apart from their routes |
| 5 | Permissions come from Pocket ID groups (v0.13.73 to v0.13.78) | Membership changes need no code or config | Group names are constants; changes apply at the next sign-in |
| 6 | With no main-site client, the site is fully open apart from password-protected parts | An installation without Pocket ID keeps working | Blanking a key exposes the Mesh and Events pages |
| 7 | The Drive is closed without its client (v0.13.64) | Personal files should never fall back to open or to a shared password | No emergency sign-in |
| 8 | State is JSON and text files, optionally encrypted | No database to run; easy to copy | One process must own them |
| 9 | Web code can be reloaded inside the running process | Dashboard work must not interrupt the radio | Reload machinery to maintain; disappears with a process split |
| 10 | Server-rendered pages and plain JavaScript | No build step | Large hand-kept scripts and stylesheet |
