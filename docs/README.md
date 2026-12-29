# MeshBot developer documentation

For people working on the repository. The web dashboard does not serve or link to this folder.

## The application as it is today (v0.13.66)

| Document | What is in it |
|---|---|
| [Overview](architecture/overview.md) | What the system does, its surroundings, hosting and components |
| [Runtime](architecture/runtime.md) | Process, threads, startup, reconnect, message flows |
| [Web dashboard](architecture/web.md) | Menu layout, feature areas, routes, sign-ins |
| [Data and integrations](architecture/data.md) | Files, storage, encryption, outside services |
| [Findings](architecture/findings.md) | Coupling, defects and limits found while documenting |

## Where it should go (proposal, nothing here is built yet)

| Document | What is in it |
|---|---|
| [Target architecture](recommendation/target-architecture.md) | How to split the application, and why |
| [Hosting and hardware](recommendation/hosting-and-hardware.md) | Where each piece runs, and Pi / ESP32 builds |
| [Migration plan](recommendation/migration-plan.md) | Order of work, each step usable on its own |

Diagrams are [Mermaid](https://mermaid.js.org/), which GitHub draws in place.

This repository is public: keep passwords, keys, private network addresses and unfixed
security weaknesses out of these documents.
