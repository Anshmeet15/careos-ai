# CareOS AI — Implementation Roadmap

## Project goal

Build a clinic management application that supports one complete workflow:
patient registration → appointment → check-in → queue → doctor note draft
→ authorized sign-off → billing and receipt → audit history.

Use React PWA, a modular Django/DRF backend, and PostgreSQL. Use the same
application code for hosted and on-prem deployments. The on-prem version
must support staff access over the facility LAN without internet.

Use synthetic patient records during development. Keep voice and TTS
outside the core build. Add local OCR and translation after the clinic
workflow works end to end.

## Phase 0 — Confirm the pilot workflow

Choose one clinic or small hospital. Document staff roles, registration
fields, duplicate patient rules, appointment and queue steps, clinical
note sign-off authority, billing requirements, and required printouts.
Record whether the pilot will run hosted or on-prem.

Completion check: The clinic owner and clinician reviewer agree on the
workflow and acceptance criteria. Mark unconfirmed requirements as pending.

## Phase 1 — Set up the repository and architecture

Inspect Git status, existing files, manifests, and AGENTS.md. For a fresh
repository, create README.md, .gitignore, and .env.example.

Create docs/implementation-plan.md and architecture decision records
covering deployment, the organization and facility data boundaries,
authentication, and deferred local AI. Record dependency choices.

Completion check: The architecture and first implementation task are
documented before domain development starts.

## Phase 2 — Build the development foundation

Set up the React PWA shell, Django/DRF backend, PostgreSQL, local Docker
Compose, and a versioned API. Add a health endpoint and database readiness
check. Show actual backend status in the frontend. Document setup and
migration commands in README.md.

Completion check: Frontend, backend, and database start from a clean setup.
Readiness fails when PostgreSQL is unavailable.

## Phase 3 — Build login, permissions, and audit

Implement login/logout, same-origin sessions, and CSRF protection.
Create organizations, facilities, departments, and role assignments.
Enforce organization and facility access on the server across records,
exports, and background jobs as those paths are implemented. Record
sensitive actions in an audit log.

Completion check: Tests cover allowed access and denied cross-facility
and cross-organization access.

## Phase 4 — Build the complete clinic workflow

1. Admin creates departments and staff users.
2. Reception registers or searches for a patient.
3. Reception books an appointment and checks the patient in.
4. The queue board shows the patient's status.
5. The doctor saves an encounter note as a draft.
6. An authorized clinician reviews and signs the note.
7. Billing creates the bill and receipt.
8. Audit history records the relevant actions.

Keep clinical notes as drafts until human sign-off. Use the pilot's
approved forms and duplicate patient rules.

Completion check: Staff can complete the workflow using synthetic data.
Verify role restrictions, repeated check-in, and billing retry behavior.

## Phase 5 — Add documents and local OCR

Add file validation, local storage, patient attachment history, and OCR
drafts. Use Celery and Redis for background jobs. Return a job ID and show
progress in the UI. Store the original file separately from the editable
draft. Add a local translation pair only if the pilot requires it.

Completion check: OCR runs with outbound internet disabled. Staff can
correct the draft. The model version, license, and checksum are recorded.

## Phase 6 — Verify hosted and offline LAN deployment

Package the same application for hosted and on-prem use. Bundle app assets
and fonts locally. On-prem staff connect through the facility LAN. Add
encrypted scheduled backups and verify restoration from a separate backup.
Plan hybrid sync as a later project.

Completion check: The core clinic workflow runs with internet blocked,
and a backup restores successfully in a test environment.

## Phase 7 — Measure performance and improve reliability

Measure browser action-to-render time, API round-trip time, Django
processing time, database queries, worker queue wait, job runtime, CPU,
memory, and storage. Record p50 and p95 with workload and hardware details.

Use query plans to find slow queries, fix N+1 queries, and add indexes or
pagination where measurements justify them. Bound worker concurrency.
Use Prometheus and Grafana where appropriate for approved environments.
Keep logs local and redacted, with no patient data in metrics.

Completion check: Record measured bottlenecks, improvements, and
remaining capacity limits.

## Phase 8 — Expand based on pilot demand

Add lab, pharmacy, inventory, inpatient care, or reports one module at
a time. Keep modules linked to the patient and encounter, with
facility-scoped access.

## Phase 9 — Prepare the pilot release

Provide installation, upgrade, rollback, backup, restore, and training
documentation. Verify the agreed pilot acceptance criteria. Evaluate
government procurement requirements against a specific tender when needed.

## How to begin in Codex

Open the careos-ai folder. Ask Codex to read AGENTS.md and this roadmap,
inspect the repository, and report what exists, what is missing, and the
smallest first implementation task. Complete that review before asking
Codex to build the development foundation.