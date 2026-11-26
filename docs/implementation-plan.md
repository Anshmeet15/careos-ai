# Implementation plan

Phase 1 establishes the repository and records the architecture for the
[roadmap](implementation-roadmap.md). The
[pilot workflow checklist](pilot-workflow-checklist.md) tracks requirements for
clinic owner and clinician review.

## Architecture decisions

- [Hosted and on-prem deployment](adr/0001-deployment.md)
- [Organization and facility data boundaries](adr/0002-data-boundaries.md)
- [Authentication and audit](adr/0003-authentication.md)
- [Deferred local AI](adr/0004-local-ai.md)

## Dependency choices

| Scope | Choice |
| --- | --- |
| Frontend | React PWA with locally bundled assets and fonts |
| Backend | Modular Django with Django REST Framework and a versioned API |
| Data | PostgreSQL with Django ORM and migrations |
| Local development | Docker Compose for frontend, backend, and database |
| Authentication | Django sessions and CSRF protection in Phase 3 |
| Background document processing | Celery and Redis in Phase 5 |

Pin core dependency versions when creating the Phase 2 manifests and commit
lockfiles where the package tooling supports them. OCR model and translation
pair selection remain Pending until Phase 5 requirements are known.

## First implementation task

Build the Phase 2 development foundation. Start with the smallest end-to-end
slice that connects the React shell to Django/DRF and PostgreSQL under Docker
Compose. Serve the UI and API through one browser origin. Add a versioned health
endpoint and a database readiness check, and display the actual backend status
in the UI. Record startup and migration commands in the README.

Verify all three services start from a clean setup and that readiness fails
when PostgreSQL is unavailable. Phase 3 then adds staff authentication,
organization and facility authorization, and auditing. Use the approved pilot
workflow to define the forms, role permissions, and acceptance tests for Phase 4.
