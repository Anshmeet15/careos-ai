# CareOS AI — Project Instructions

## Before starting

- Read [ai.md](ai.md) first for current project context, decisions and verification history.
- Read `docs/implementation-roadmap.md` before implementing anything.
- If `CareOS_AI_CLAUDE.md` or `CLAUDE.md` exists, read it for product requirements.
- Check the existing files and Git status. Preserve existing work.
- Work on one roadmap phase at a time. Report conflicts that affect the current task.

## Technology and deployment

- Use React PWA, a modular Django/DRF backend, and PostgreSQL.
- Use one codebase for hosted and on-prem deployments.
- Keep app assets and fonts local so the on-prem app works over the facility LAN without internet.
- Keep voice and text-to-speech outside the core build. Any OCR or translation added later must run locally.

## Patient data and access

- Use synthetic patient data during development and testing.
- Enforce organization and facility permissions on the server.
- Use same-origin sessions, CSRF protection, and audit events for sensitive changes.
- Keep patient data out of logs, metrics, and service worker caches.
- Save clinical notes as drafts until an authorized clinician signs them.
- Use `.env.example` for configuration placeholders. Keep actual secrets out of Git.

## Before completing a phase

- Run the relevant tests and roadmap acceptance checks.
- Keep [ai.md](ai.md) current after meaningful changes, including checks run and remaining issues.
- Report the files changed, commands run, actual test results, and any blockers.
- Stop at the end of the requested phase.
