# ADR 0001 — Hosted and on-prem deployment

Status · Accepted for Phase 1

Use one React PWA and Django/DRF codebase backed by PostgreSQL. Deployment
configuration controls hostnames, secrets, and infrastructure. Serve the UI and
API through one HTTPS origin in production. For on-prem installations, that
origin is reachable on the facility LAN, with certificate trust configured on
staff devices.

Bundle assets and fonts locally so the on-prem app can operate without internet
access once installed. If the service worker caches resources, restrict that
cache to public application shell assets. Keep patient data, authenticated
responses, and patient downloads out of service worker caches. Use Docker
Compose for local development. Validate offline LAN operation and encrypted
backup restoration in Phase 6. Defer hybrid sync.

The pilot deployment mode and facility hosting details are Pending in the
[pilot workflow checklist](../pilot-workflow-checklist.md).
