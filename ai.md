# CareOS AI — read before starting work

Last reviewed 14 December 2026. Git baseline `3542f25` plus local changes described below. This is a handoff for any coding assistant. The owner prefers simple flows, a working local app and concise Hindi/Hinglish updates.

## Start here every session

1. Read this file, [AGENTS.md](AGENTS.md) and the [implementation roadmap](docs/implementation-roadmap.md) before implementation. Check for additional product requirements in `CareOS_AI_CLAUDE.md` or `CLAUDE.md`. The current Claude file points here. Read each file once.
2. Run `git status --short`, `git log -1 --oneline` and inspect relevant diffs, untracked files and actual code. Preserve existing work. If this snapshot is stale, use current evidence and flag conflicts affecting the request.
3. Follow the user's latest request within one roadmap phase. Check the relevant acceptance criteria. Stop at the requested scope.
4. After meaningful changes, update this file's affected sections, date, verification and open items. Report changed files, commands, actual results and blockers. Keep instructions in other model files short and point them here.

## Product and boundaries

CareOS supports outpatient clinics and hospital teams. The core workflow is registration → appointment → check-in → OPD queue → doctor draft → authorized clinician sign-off → bill and receipt → audit history.

- React/TypeScript frontend with esbuild, Django/DRF backend and PostgreSQL. Keep one codebase for hosted and facility LAN installations. Bundle assets and fonts locally. Keep OCR and any future translation local. Voice and TTS are outside the core scope.
- Use synthetic patients in development and tests. Enforce organization, facility, role and patient ownership on the server. Keep same-origin sessions, CSRF, audit events and draft-first notes. Keep patient data out of logs, metrics, service worker caches and this file.
- Keep credentials and private configuration outside Git. Use [.env.example](.env.example) for placeholders. Never copy local secrets, session cookies or patient screenshots into documentation.
- The actual local app uses Django and PostgreSQL on the same web origin. `?preview=1` is a separate design preview. The owner wants the real app for workflow testing.

## Work to date

| Git history | Delivered work |
| --- | --- |
| `36c55c5`, `e98800c` | Architecture and development foundation, including local services and health checks |
| `bdd9b03`, `d3da828` | CareOS rebuild with clinic and hospital workflows, restored CI |
| `98791f8`, `b6a4797` | Insurance, facility reports, local handoff, expanded CRM and patient portal |
| `305cd70`, `9b05e0a`, `cf72efd`, `c077b7b` | Appointment management and shortcuts, staff navigation cleanup, completed visit history, doctor names and Doctor Desk form fixes |
| `3542f25` | Vercel configuration. Hosted deployment has not been verified in this session |
| Working tree on 12 December | Shared User and Admin login, local demo OTP, CRM schedule refresh, self-registration, username suggestions, automatic sign-in, alternative login and private doctor search |

The working tree includes edits to `.env.example`, `backend/config/settings.py`, `backend/clinic/urls.py`, `backend/clinic/patient_portal.py`, `frontend/src/patientPortal.tsx` and `frontend/src/styles.css`. The new `backend/clinic/test_registration.py` was untracked at review. A checkout of the baseline alone will lack these changes.

## Where to work

| Area | Entry points |
| --- | --- |
| Routing, landing, sessions, API helpers | [main.tsx](frontend/src/main.tsx), [hospitalLanding.tsx](frontend/src/hospitalLanding.tsx), [live.tsx](frontend/src/live.tsx), [views.py](backend/clinic/views.py) |
| Staff access and navigation | [crmModules.ts](frontend/src/crmModules.ts), [access.py](backend/clinic/access.py), [urls.py](backend/clinic/urls.py) |
| Clinical workflow | [workflow.tsx](frontend/src/workflow.tsx), [workflow.py](backend/clinic/workflow.py), [workflow_models.py](backend/clinic/workflow_models.py), [models.py](backend/clinic/models.py) |
| Patient workspace | [patientPortal.tsx](frontend/src/patientPortal.tsx), [patientTools.tsx](frontend/src/patientTools.tsx), [styles.css](frontend/src/styles.css), [patient_portal.py](backend/clinic/patient_portal.py) |
| Tests and deployment | [Registration tests](backend/clinic/test_registration.py), [workflow tests](backend/clinic/test_enquiries.py), [CI](.github/workflows/ci.yml), [Compose](compose.yaml), [Vercel](vercel.json) |

Staff modules cover front desk, enquiries, follow-ups, appointments, queue, Doctor Desk, clinical review, lab and radiology, documents, pharmacy, stock, beds and IPD, billing, insurance, reports, staff setup and audit. Other tools include doctor profiles, communications, referrals, feedback, campaigns, kiosk, waiting-room display, handover, housekeeping, equipment, consent, transport, purchasing and international enquiries. Check current role visibility in `crmModules.ts` and permissions in each backend endpoint. Module presence alone does not establish pilot readiness.

## Patient experience to preserve

Use these paths relative to [the local app](http://127.0.0.1:15175/).

| Path | Expected behavior |
| --- | --- |
| `/` | Public hospital search, services, registration, patient and staff access |
| `/?crm=1&launch=1` | Admin-only sign-in form, preserving CRM roles |
| `/?patient=1` | Signed-out users see the shared login dialog with an inline Register option. Signed-in patients stay on the website at Patient Services |
| `/#portal-services` | Nine service cards follow a dedicated #portal-doctors section below the hero. Doctor profiles require login. All ten tools open inline on the website. Only Admin CRM has a separate workspace. Legacy patient URLs are normalized by main.tsx |
| `/#portal-service-appointments` | Website booking and appointment history after login |
| `/#portal-register` | Registration view. Enter name, birth date, mobile number and optional email. Demo mode verifies an on-screen code. Standard registration uses an editable username suggestion and password |
| `/#user-login` | User login on the website (legacy #portal-login still works) with local demo OTP when enabled. Password users can sign in by username or by name and birth date |
| `/?patient=1#patient-login` | Legacy link to website login |
| `/#portal-service-our-doctors` | Private directory for authenticated patients. Search active facility profiles by name or specialty and open appointment booking |

The [login dialog](frontend/src/accessDialog.tsx) renders one form at a time. Admin Portal has no user panel, tabs or demo OTP request. Website patient sign-in stays separate. The public Admin label maps to the existing staff workspace. Preserve actual roles and access checks, including the reception role for the appointment schedule. Keep allowlisted service destinations through login. Keep doctor details off public pages and registration responses. Other patient tools include appointments, completed visit history, feedback, released reports, queue position, medicines, bills, receipts, BMI calculator and hospital contacts.

- Configure `PATIENT_PORTAL_FACILITY_ID` for the intended facility. It defaults to unset. Registration and name-based login require a configured facility. Never assume the local demo ID applies elsewhere.
- API prefix is `/api/v1/`. Fetch CSRF from `auth/session/`. Standard patient login uses `auth/login/` with workspace `patient`. The portal uses `patient-portal/registration/`, `patient-portal/name-login/`, `patient-portal/doctors/` and `patient-portal/`.
- Registration creates a user, a new patient, a portal account and audit events in a transaction. A matching name and birth date in that facility blocks duplicate registration. A newly suggested username may be unavailable and cannot recover a previous account.
- Name-based login requires one matching portal account and valid credentials. Never grant access based on demographics alone. Existing medical records without portal credentials require staff provisioning with both admin and reception roles. No self-service password reset was added.

## Local demo login and CRM appointments

- [Demo OTP endpoint](backend/clinic/demo_otp.py) at `/api/v1/auth/demo-otp/` is an on-screen simulation with synthetic data only. No SMS or email is sent. It is disabled by default. Never enable in a shared or clinical environment. The Mac launcher enables it for the loopback synthetic main facility. It uses a local cache and requires a single process. Codes expire after 5 minutes, are bound to the requesting session and form, have five attempts, and are replaced on resend.
- Migration 0026 adds an opt-in flag defaulting to false. Only explicitly enrolled demo accounts with unusable passwords and no staff privileges can log in via the simulation. Never enroll existing records automatically. Use the normal registration/password flow when demo mode is off. Real OTP delivery and contact verification need a production provider.
- With the synthetic main facility selected and `CAREOS_DEMO_OTP=true`, run `python manage.py seed_demo_user` after migrating to create the optional demo account. Its contact shortcuts appear in the form. [Tests](backend/clinic/test_demo_otp.py) cover access restrictions, replay, optional email and booking visibility.
- Patient appointments and the CRM read/write the same facility-scoped Visit records. [AppointmentDesk](frontend/src/workflow.tsx) refreshes its visible schedule every 15 seconds and on tab return. Use different browser profiles to test admin and patient concurrently since the session is shared within a profile.

## Shared visual theme · 12 December 2026

- The reference is the owner's Polycore project (`plastic-bussiness`). Keep the CareOS identity, healthcare content and workflows. The public site uses a dark navy header, warm orange navigation accents, a centred yellow-highlighted heading, royal blue actions and pale blue sections. The hero uses local hospital photography with subtle motion and a reduced-motion fallback.
- [Shared styles](frontend/src/theme.css) load after the base styles in [main.tsx](frontend/src/main.tsx). Poppins and Instrument Sans are bundled with license files in `frontend/src/fonts/`. Keep fonts and assets local. [Login styles](frontend/src/accessDialog.css) retain the combined user and admin dialog. The patient workspace and CRM share navigation, forms and dashboard styles. The CRM menu switches at 720px.
- Historical check `node .careos-local/theme.cjs` uses synthetic sessions and saves ignored screenshots under `.careos-local/screens/theme-*`. The two plastic repositories are references only.

## Public hospital website · 12 December 2026

Homepage redesign in the working tree. [HospitalLanding](frontend/src/hospitalLanding.tsx) uses [scoped CSS](frontend/src/hospital.css), [typed content](frontend/src/hospitalConfig.ts), local Poppins and Instrument Sans fonts and illustrative hospital photography. Local assets are bundled by [esbuild](frontend/package.json). The site uses existing patient and staff sessions. The CRM and the public site share one origin.

- [Public hospital endpoint](backend/clinic/public_hospital.py) serves `GET /api/v1/hospital/`. Set `PATIENT_PORTAL_FACILITY_ID` and the exact comma-separated approved department names in `PUBLIC_DEPARTMENTS`. The local demo explicitly lists General Medicine. Set `PUBLIC_HOSPITAL_PROFILE=true` only after approving the facility profile name, description, address, OPD timings and reception/emergency phones. No profile fields are published by default.
- Use the typed config for local branding, specialty descriptions, approved infrastructure, verified statistics, consented testimonials, reviewed articles, hours, contact links, directions, local map and policies. Empty optional collections stay hidden. The hero and building are illustrative. Replace with approved photographs for rollout.
- Department selection uses a CSRF-protected POST to the hospital endpoint and a Django session value. The portal validates destinations against known tools and `#find-care`. Department and doctor choices are checked against the patient facility. The last department selection is shared by tabs in the same session. Patient-only photos use `patient-portal/doctors/<id>/photo/`.
- Doctor search filters by specialty and experience. Department matching uses exact specialty text and indicates when the full facility list is shown. Booking prefills choices and offers review, edit and confirmation. The server checks time conflicts on submit. Live schedules, fees, formal doctor-to-department mapping and multi-branch selection still need verified data and backend support.
- The local Mac launcher also allows WOFF2. Use `.careos-local/website.cjs` to exercise the current sign-in dialogs with synthetic accounts in Chrome. Older dialog.cjs, home.cjs and browser.cjs checks expect the superseded selection page. Screenshots live under `.careos-local/screens/`. These files are ignored by Git. Recheck the actual environment on another machine.

## Running and verifying

For a fresh setup follow [README.md](README.md) and [local handoff](docs/local-handoff.md). The documented Docker setup uses an ignored `.env.rebuild`. Use `seed_demo` only for a fresh synthetic database and `seed_demo_doctors` for ten fictional profiles. Preserve existing volumes and accounts.

On this Mac, Docker was unavailable. A private, ignored `.careos-local/` contains a Python 3.14 environment, PostgreSQL data, local launchers and browser checks. These files are machine-specific and absent from a fresh clone. The local launcher currently targets demo facility 1, runs migrations and serves the built frontend without automatic reload. Check existing listeners before starting anything. PostgreSQL listens on loopback port 15432 and Django serves the app on 15175.

```sh
curl -fsS http://127.0.0.1:15175/api/v1/ready/
(cd frontend && npm run build)
git diff --check
```

If this Mac's existing services are stopped, run each server in its own terminal from the project root. Use only with the existing initialized local cluster.

```sh
.careos-local/node_modules/@embedded-postgres/darwin-arm64/native/bin/postgres -D .careos-local/data -h 127.0.0.1 -p 15432 -k '' -c log_statement=none -c log_min_error_statement=panic -c log_error_verbosity=terse
.careos-local/venv/bin/python -u .careos-local/run.py
```

Focused checks on this Mac use the following commands. The browser script creates synthetic accounts in the running demo database.

```sh
.careos-local/venv/bin/python .careos-local/manage.py test clinic.test_registration clinic.test_enquiries clinic.test_demo_otp
node .careos-local/website.cjs
```

For the standard environment use the [CI checks](.github/workflows/ci.yml) including Django check, migration drift and full tests. See [local OCR](docs/local-ocr.md), [performance](docs/local-performance.md) and [recovery](docs/local-recovery.md) for separate rehearsals. The Mac launcher alone does not start OCR workers or exercise the complete deployment.

## Last verification and open items

- 14 December 2026. Build and whitespace checks passed. Chrome at 360 and 1440px confirmed hero, Our Doctors, then Services with nine cards, no horizontal overflow and login on doctor access.

- 12 December 2026 website integration. Frontend build and Git whitespace checks passed. Chrome opened all ten services inline, verified both demo identifiers, legacy report navigation, registration without email and returning OTP login. A synthetic website booking appeared automatically in a separate open CRM session. No browser errors.

- Polycore theme pass on 12 December 2026. TypeScript, production build and Git whitespace checks passed. Chrome checked the public site, login, patient overview, doctors, booking form, admin dashboard and appointment schedule at 360, 390, 768, 1024 and 1440px. No horizontal page overflow or console errors were observed. Used synthetic login and logout, without submitting a new appointment during the theme pass.

- Shared login update, 12 December 2026. Frontend build and TypeScript passed. PostgreSQL migration 0026 applied locally, Django check and migration drift checks passed, 54 clinic tests passed. Two independent Chrome sessions verified demo phone and email login, resend, registration without email, returning login, Admin access and a website appointment appearing automatically in the open CRM schedule. Checked the 360px mobile switch and desktop layout. No browser console errors in this run.

- Direct login update on 12 December 2026 passed the TypeScript/frontend build and local Chrome checks. Desktop and mobile dialogs, registration from department search, both returning login methods, reports continuation, staff role visibility, logout and legacy entry links passed without console errors. The earlier separate patient pages are superseded.

- Homepage checks on 12 December 2026 passed. `npm run build` includes TypeScript. Django check and migration drift checks passed. `.careos-local/venv/bin/python .careos-local/manage.py test clinic --noinput` passed 48 tests. Chrome verified 360, 390, 768, 1024 and 1440px with no horizontal overflow or console errors. It exercised navigation, empty search, login continuation, synthetic doctor selection, appointment confirmation and display, logout, both patient sign-ins and staff reception visibility. Config-dependent content without approved data and external integrations were not exercised.

- During the local portal work the frontend build passed, 12 focused Django tests passed, and Chrome exercised separate entry pages, username suggestions and edits, registration, automatic login, sign-out, both returning login methods and private doctor search at mobile width. The final entry-page split was checked with a frontend build and Chrome. These results used synthetic accounts.
- Full CI, a real user's login, live hosting, physical LAN operation, offline acceptance and automated backup schedules were not verified in this session. Confirm pilot approvals, duplicate handling, billing rules, recovery and real-data readiness before rollout. Consult the roadmap for acceptance criteria.
- Keep future updates factual. Distinguish local experiments, committed changes and deployments. Never infer completion of a roadmap phase from a passing subset of tests.

- 14 December 2026. Our Doctors uses four linked photo cards from the supplied screenshot in frontend/src/care-cards.png. CSS embeds the PNG via esbuild for LAN use. Chrome verified photos and doctor login at 360 and 1440px. The pictures are illustrative. Confirm publication rights before public rollout.

- 14 December 2026. Reference card titles restored in hospitalLanding.tsx with theme.css typography. Video offers clinic booking only, doctor search is facility scoped, Lab Tests opens reports, Surgeries directs to reception. Build and Chrome cards.cjs passed at 360 and 1440px.
