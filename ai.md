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
| `/` | Public hospital services, Existing Patient, New Patient and Staff Login |
| `/?patient=1&access=existing` | Verified existing patient sign-in and chart |
| `/?patient=1&access=new` | Existing guest appointment intake |
| `/?crm=1&launch=1` and `/#user-login` | Staff-only CRM login. Synthetic staff shortcut on this Mac only |
| `/?patient=1`, `/#portal-register`, `/#patient-login` | Legacy links return to website services |
| `/#portal-services` | Four photo cards below the hero |
| `/#portal-service-our-doctors` | Public directory of active local synthetic doctors with portraits, profile details, specialty and experience filters and doctor selection |
| `/#portal-service-appointments` | Guest appointment request routed to reception Enquiries. Only demo doctor profiles may be public. Reception confirms the actual visit |
| `/#portal-service-surgeries` | Public surgery topics, specialty filters and guest callback form for reception |
| `/#portal-service-video-consultation` | Specialty and doctor search, first available or preferred time request. Reception confirms availability. No live calls or payments |
| `/#portal-service-lab-tests` | Separate lab page with guest checkout, prescription upload, session-scoped request history and cancellation |
| `/#portal-service-my-reports` | Registered mobile OTP for released reports only. Same verification in Lab Tests |

Current owner request supersedes older login and registration UI notes below. Legacy patient authentication APIs still exist for compatibility. The staff login requires workspace staff. Patient 360 now supports verified invitations for dual-role admin and reception staff. Website OTP downloads remain separate from the new authenticated chart.

- Configure PATIENT_PORTAL_FACILITY_ID and PUBLIC_DEPARTMENTS. Guest submissions never link to a chart by phone. Lab requests are linked to the submitting browser session and facility. Use synthetic data only.
- hospital/report-otp/ checks a single facility patient by registered Indian mobile. Local demo codes appear only for enrolled synthetic accounts on loopback. Five minute challenge and download grant, five attempts, no patient login. Outside demo mode configure CAREOS_REPORT_SMS_SENDER with an approved dotted Python callable accepting E.164 number and code. SMS is unavailable by default. No live delivery was tested. Configure shared cache and verify delivery, phone ownership, access expiry, retention and abuse controls before deployment.

## Local demo login and CRM appointments

- [Demo OTP endpoint](backend/clinic/demo_otp.py) at `/api/v1/auth/demo-otp/` is an on-screen simulation with synthetic data only. No SMS or email is sent. It is disabled by default. Never enable in a shared or clinical environment. The Mac launcher enables it for the loopback synthetic main facility. It uses a local cache and requires a single process. Codes expire after 5 minutes, are bound to the requesting session and form, have five attempts, and are replaced on resend.
- Migration 0026 adds an opt-in flag defaulting to false. Only explicitly enrolled demo accounts with unusable passwords and no staff privileges can log in via the simulation. Never enroll existing records automatically. Use the normal registration/password flow when demo mode is off. Real OTP delivery and contact verification need a production provider.
- With the synthetic main facility selected and `CAREOS_DEMO_OTP=true`, run `python manage.py seed_demo_user` after migrating to create the optional demo account. Its contact shortcuts appear in the form. [Tests](backend/clinic/test_demo_otp.py) cover access restrictions, replay, optional email and booking visibility.
- Patient appointments and the CRM read/write the same facility-scoped Visit records. [AppointmentDesk](frontend/src/workflow.tsx) refreshes its visible schedule every 15 seconds and on tab return. Use different browser profiles to test admin and patient concurrently since the session is shared within a profile.

## Shared visual theme · 12 December 2026

- The reference is the owner's Polycore project (`plastic-bussiness`). Keep the CareOS identity, healthcare content and workflows. The public site uses a dark navy header, warm orange navigation accents, a centred yellow-highlighted heading, royal blue actions and pale blue sections. The hero uses local hospital photography with subtle motion and a reduced-motion fallback.
- [Shared styles](frontend/src/theme.css) load after the base styles in [main.tsx](frontend/src/main.tsx). Poppins and Instrument Sans are bundled with license files in `frontend/src/fonts/`. Keep fonts and assets local. [Login styles](frontend/src/accessDialog.css) style the staff-only dialog. The patient workspace and CRM share navigation, forms and dashboard styles. The CRM menu switches at 720px.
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

- 14 December 2026. Reference card titles restored in hospitalLanding.tsx with theme.css typography. Video offers clinic booking only, doctor search is facility scoped, Lab Tests originally opened reports, Surgeries directs to reception. Build and Chrome cards.cjs passed at 360 and 1440px.

- 14 December 2026. hospitalLanding.tsx and theme.css now show only the four reference cards under Services. Removed the old nine-card grid. npm run build passed. Headless Chrome verified all four titles, no horizontal overflow and doctor login at 360 and 1440px. Video still offers clinic booking only.
14 December 2026. Updated hospitalLanding.tsx to place the four cards immediately after the homepage banner. Chrome verified section order at both widths. npm run build and Chrome doctor login passed at 1440 and 360px. Desktop shows one row and mobile shows two. The desktop screenshot crop differs by one pixel in height.

14 December 2026. Removed separate Admin links from website navigation and footer. Updated accessDialog.tsx, hospitalLanding.tsx and hospital.css. npm run build and node .careos-local/shared-login-check.cjs passed for synthetic reception CRM schedule and role visibility, mobile patient demo OTP and legacy admin form. Patient password routing was not exercised with a live account.

14 December 2026. accessDialog.tsx displays staff demo credentials with autofill when demo_otp.py returns them. Only the ignored loopback launcher sets LOCAL_DEMO_STAFF_PASSWORD from its private seed file. Anyone using this local demo can access the synthetic staff account. Never enable this on shared systems. npm run build, shared-login-check.cjs (autofill, reception access, mobile patient OTP and legacy admin) and six clinic.test_demo_otp tests passed.

## Lab requests · 14 December 2026

- Phase 8 lab module. The Lab Tests card and service search open `/#portal-service-lab-tests` publicly. The synthetic demo facility with DEMO_OTP has 16 example tests and packages. Other facilities can accept callback requests and show released reports. Demo prices never create invoice lines.
- Patient search, filters, cart, home collection or centre time requests (IST), callback with optional JPEG/PNG, request history, pending cancellation and reports are in frontend/src/labRequests.tsx and labRequests.css, mounted from hospitalLanding.tsx with the route registered in patientPortal.tsx. The new CRM Enquiries panel was removed at the owner’s request. Reception APIs remain role restricted with no scheduling UI. Status updates require a refresh. The cart is in memory.
- backend/clinic/lab_requests.py, urls.py, models.py, workflow_models.py and migration 0027 implement the patient and reception endpoints. Uploaded prescriptions are validated and stored in PostgreSQL with the request. Only facility reception can download through this endpoint. No OCR or automatic clinical orders. Verify retention, capacity, facility catalogues, approved prices and collection coverage before rollout. No live slots, online payments, automatic calls, multi-centre locator or external integrations.
- Local launcher applied 0027. npm run build passed. Django makemigrations --check --dry-run showed no changes. manage.py test clinic --noinput passed 58 tests including four new test_lab_requests.py cases. node .careos-local/labs-check.cjs verified public browsing, cart continuity through patient login, mobile home request, absence of the new CRM panel, patient cancellation, packages and reports navigation in Chrome against local synthetic data. git diff --check passed.

14 December 2026. Website-only lab catalogue via GET hospital/lab-catalogue/ provides synthetic products only. Lab checkout uses the patient-only flow in accessDialog.tsx. No staff demo shortcut in this flow. Existing clinical CRM lab tools remain unchanged.

14 December 2026. hospitalLanding.tsx now renders a dedicated Lab Tests page at /#portal-service-lab-tests instead of expanding the catalogue below the cards. labRequests.tsx, labRequests.css and patientPortal.tsx keep authenticated reports within the page. Homepage shows only the entry card. npm run build, git diff --check and node .careos-local/labs-check.cjs passed, including browser back, forward, reload, checkout, cancellation, reports and return to services.


## Guest website update · 14 December 2026

- Updated accessDialog.tsx, hospitalLanding.tsx, hospitalConfig.ts, main.tsx, labRequests.tsx, patientPortal.tsx, guestVisit.tsx, frontDesk.tsx, workflow.tsx and crmModules.ts. Legacy patient tools are no longer exposed through the homepage. Clinical CRM permissions remain unchanged.
- Backend changes include public_hospital.py, lab_requests.py, workflow_models.py, migration 0028, patient_portal.py, report_access.py, urls.py, settings.py, .env.example and tests in test_demo_otp.py, test_lab_requests.py and test_enquiries.py.
- Local launcher applied migration 0028. npm run build and git diff --check passed. Django makemigrations --check --dry-run found no changes. manage.py test clinic --noinput passed 63 tests. node .careos-local/guest-check.cjs verified Chrome guest lab request and cancellation, report OTP and close, no patient session, doctor request form, legacy links and staff CRM login. SMS delivery was mocked in tests. Earlier shared-login and labs-check scripts refer to the former patient UI.

14 December 2026. Restored Our Doctors and Find Doctors Near You using the directory in patientPortal.tsx, routing in hospitalLanding.tsx and selected doctor in guestVisit.tsx. public_hospital.py and urls.py serve only active demo profiles and portraits at the configured synthetic facility. Non-demo publication requires approval. npm run build and git diff --check passed. Django test clinic --noinput passed 64 tests including the test_lab_requests.py visibility case. node .careos-local/directory.cjs passed at 360 and 1440px for 10 portraits, filters, profile expansion and booking preselection without login.


## Video consultation requests · 14 December 2026

- The first card now opens videoConsultation.tsx with local assets and videoConsultation.css through hospitalLanding.tsx, patientPortal.tsx and icons.tsx. This supersedes the old clinic-only link. No patient login. Public specialty choices use public departments and synthetic doctor profiles. No private profiles are published.
- public_hospital.py routes video requests to facility reception Enquiries with an explicit video label and separate audit action. No live connection, automatic scheduling, provider availability or payment integration. Check service eligibility, clinical approvals, fees and provider setup before rollout.
- npm run build, git diff --check and Django test clinic --noinput passed (65 tests including test_lab_requests.py). node .careos-local/video-check.cjs passed at 360, 768 and 1440px. Two synthetic reception enquiries were created for first available and scheduled requests. Desktop and mobile screenshots reviewed.

## Surgery enquiries · 14 December 2026

- Surgeries opens a separate website page via hospitalLanding.tsx and patientPortal.tsx. surgeries.tsx and surgeries.css use the supplied local surgeon image. 33 enquiry topics across ten categories do not imply available treatments. No fees, insurance guarantees or direct surgery bookings. Verify facility capabilities and artwork rights before rollout.
- backend/clinic/surgery_enquiries.py, urls.py and the shared website_enquiry helper in public_hospital.py handle facility-scoped reception callbacks with CSRF, throttling, validation and audit. Tests in test_surgery_enquiries.py.
- npm run build, git diff --check and manage.py test clinic --noinput passed (67 tests). node .careos-local/surgery-check.cjs verified the card, search, selection, return and layout at 360, 768, 1024 and 1440px. One synthetic mobile submission persisted and was verified against the reception assignment in Django shell. No external call was made.

## Existing patient portal · 14 December 2026

Working baseline f48d1c8 plus pre-existing local changes. See [portal handoff](docs/existing-patient-portal.md) for scope, exact files, synthetic setup, startup commands, migration safety and remaining decisions. This supersedes older website-only routing notes. Patient identity comes from the Django session and the verified portal account. No bulk activation or historical release.

Applied local migrations 0029–0032. npm run build, Django check, migration drift check, git diff --check and 75 clinic tests passed including concurrent doctor and bed reservations. Chrome check-chart.cjs verified both sample activations, staff login, guest intake, all patient screens at 360 and 1280 px, empty and error states, Patient 360 appointment link and shared book/reschedule/cancel. Reissue an invite through reception to try a synthetic account. No credentials stored in this handoff. External history ingestion is PDF-only. Production policy, integration, capacity, privacy and deployment verification remain open.

### Local patient demo shortcut · 14 December 2026

- Patient Portal now appears in website navigation and footer, with a prominent Existing Patient link on the homepage. The local sign-in screen shows Fill demo login for a dedicated synthetic preview account. The original two test accounts still use reception invites.
- Changed hospitalLanding.tsx, patientChart.tsx, patientChart.css, demo_otp.py and test_demo_otp.py. This Mac's ignored .careos-local/run.py loads the separate generated patient password from an ignored local file. The shortcut requires loopback, demo mode, the synthetic facility, an active matching patient account without staff roles and a valid matching password. No migration.
- npm run build, git diff --check, Django test clinic.test_demo_otp --noinput (10 passed) and node .careos-local/preview-check.cjs (Chrome 360 and 1440 px website links, autofill and login) passed.

14 December 2026 · Header update supersedes the previous shortcut placement. hospitalLanding.tsx now shows Patient Login beside Staff Login. Removed duplicate portal navigation and both patient hero links, retaining bookmarked routes. Adjusted hospital.css and removed unused patientChart.css rules. npm run build and git diff --check passed. Chrome preview-check.cjs verified both buttons, header fit, demo autofill and patient sign-in at 320, 360, 450, 768, 1391 and 1440 px.

14 December 2026 · Patient Login and activation now share the staff AccessDialog with separate authentication roles, demo payloads and recovery guidance. Updated frontend/src/accessDialog.tsx, hospital.css, patientChart.tsx and patientChart.css to use navy, blue, white and shared typography. npm run build and git diff --check passed. Chrome theme-portal.cjs compared computed dialog styles at 360 and 1440 px and verified patient autofill, password visibility, login, all tabs, sign-out, activation layout and Escape. No schema or server changes.

14 December 2026 · CareOS redesign in the existing React app. Added design.css, local Inter and Plus Jakarta Sans with licences, publicCare.tsx and guestVisit.tsx. Updated main.tsx, hospitalConfig.ts, hospitalLanding.tsx, patientPortal.tsx, patientChart.tsx and live.tsx for public navigation, profiles, appointment requests, patient workspace and staff tools. Extended clinic/public_hospital.py and test_lab_requests.py for public department and availability data. Guest preferences require reception confirmation. Show visit guidance while approved testimonials are absent.

Verification passed with npm run build, Django check, makemigrations --check --dry-run, test clinic --noinput (76 tests), git diff --check, local readiness and served JS/CSS comparisons. Local Chrome design.cjs visited six public services, 14 patient sections and 27 demo staff modules. booking-check.cjs submitted synthetic request #4, then rechecked review and layout at widths from 320 to 1440 after contrast and header fixes. Other staff roles and production deployment remain unverified.

14 December 2026 · Homepage video hero in frontend/src/hospitalLanding.tsx and design.css. Local hospital-walk.mp4 from https://www.pexels.com/video/medical-worker-walking-in-the-hallway-8381605/ is illustrative stock footage. Added MP4 handling in frontend/package.json, src/images.d.ts and the ignored local Django preview runner. npm run build and git diff --check passed. Chrome film.cjs verified muted loop playback, pause, resume, reduced motion and no horizontal overflow at 320, 390, 920 and 1440 px. Local preview only.

14 December 2026 · Restored original navy, royal blue and orange colours across the website and both portals using theme.css variables in frontend/src/design.css and original brand values in frontend/src/hospitalConfig.ts. Kept layout, typography and film unchanged. npm run build and git diff --check passed. Chrome design.cjs visited six services, 14 patient sections and 27 staff modules. film.cjs verified playback controls, reduced motion and homepage width at 320, 390, 920 and 1440 px.
- 14 December 2026. The staff CRM sidebar uses the supplied PNGs for matching modules, bundled locally from frontend/src/module-icons. Unmatched modules use their existing icons. The original icons folder is preserved. Docker frontend build and database readiness passed. Edge verified 13 visible custom icons in expanded and collapsed sidebar and navigation to Appointments with the demo staff account.
- Staff sidebar PNGs use a light blue tint against the dark theme and turn white on hover or selection. Docker frontend build passed, and the updated CSS was verified on the localhost gateway.
- Merged the sidebar icon changes with the current website and portal updates. npm ci and npm run build passed against the combined checkout. Original source PNGs remain in the local icons folder.

## Production release · 15 December 2026

- Deployed GitHub master fd91728 from a clean Git archive through the Vercel CLI. Staged the production build without assigning the domain, then promoted the Ready deployment after smoke checks and schema verification.
- Created an encrypted PostgreSQL snapshot and verified an isolated PostgreSQL 18 restore before applying clinic migrations 0026–0032. Production migrate --check passed. The live domain serves the updated homepage video assets and staff icon tint. Staff/patient entry routes, session endpoint, public hospital endpoint and database readiness returned HTTP 200. Authenticated production workflows were not exercised.
- The Vercel CLI twice rejected connecting the private GitHub repository. Project inspection still shows Git Repository Not connected. Future automatic deployments require granting the Vercel GitHub App access to the repository. The temporary verification bypass was revoked.
