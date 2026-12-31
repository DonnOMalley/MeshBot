# MeshBot developer documentation

For people working on the repository. The web dashboard does not serve or link to this folder.

## The application as it is today (v0.13.83, app API added in v0.13.110)

| Document | What is in it |
|---|---|
| [Overview](architecture/overview.md) | What the system does, its surroundings, hosting and components |
| [Runtime](architecture/runtime.md) | Process, threads, startup, reconnect, message flows |
| [Web dashboard](architecture/web.md) | Menu layout, feature areas and routes |
| [Access control](architecture/access-control.md) | Sign-ins, groups, who can reach what, and how it is enforced |
| [Data and integrations](architecture/data.md) | Files, storage, encryption, outside services |
| [Decisions](architecture/decisions.md) | Choices already made, and why |
| [Findings](architecture/findings.md) | Coupling, defects and limits |
| [Operations](operations.md) | Releasing, restarting, backing up, getting back in |

## Where it should go

The target design. The application is still one process; the status column in the migration plan
says which parts have been done.

| Document | What is in it |
|---|---|
| [Target architecture](recommendation/target-architecture.md) | Where we are, where we are going, and why |
| [Hosting and hardware](recommendation/hosting-and-hardware.md) | Where each piece runs, and Pi / ESP32 builds |
| [Migration plan](recommendation/migration-plan.md) | Order of work and progress |

When a change touches routes, access rules, config keys, data files or outside services, update
these documents in the same pull request.

Diagrams are [Mermaid](https://mermaid.js.org/), which GitHub draws in place.

This repository is public: keep passwords, keys, private network addresses and unfixed
security weaknesses out of these documents.
