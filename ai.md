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

Staff modules cover front desk, enquiries, follow-ups, appointments, queue, Doctor Desk, clinical review, lab and radiology, documents, pharmacy, stock, beds and IPD, billing, insurance, reports, staff setup and audit. The portal also includes doctor profiles, communications, referrals, feedback and campaigns. Check current role visibility in `crmModules.ts` and permissions in each backend endpoint. Module presence alone does not establish pilot readiness.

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

15 December 2026 · Moved About the Hospital directly below the homepage hero in hospitalLanding.tsx and kept the About Us destination at `/#portal-about`. hospitalAbout.tsx, design.css and hospital.css add a three-photo sliding gallery and descriptions of outpatient appointments, lab services and patient records. The photos are bundled locally and labelled illustrative. Approved brand or public profile copy takes precedence over the fallback introduction. The slideshow has pause, play and keyboard-operable photo controls and respects reduced-motion preferences.

Verification passed with `npm run build`, `git diff --check` and local PostgreSQL readiness. Chrome against the running demo checked the About Us link, section order, content, image loading and horizontal layout at 320, 390, 768 and 1440 px. It also verified automatic advance, pause, resume, keyboard navigation, wraparound, all three images and reduced motion. No backend changes.

15 December 2026 · Adapted the public CareOS website after reviewing [Hostinger's St. Catherine's hospital template](https://www.hostinger.com/templates/website/hospital/st-catherine-s-regional-hospital-regional-hospital). Updated design.css, hospitalConfig.ts and hospitalLanding.tsx with a navy header, blue palette, full-width local hospital exterior, and higher-contrast booking and service links. The homepage now opens on the exterior image. The existing local video plays on request and pauses when reduced motion is enabled. The About gallery remains directly below the hero.

`npm run build` and `git diff --check` passed. Local Chrome checked header fit and About navigation at 320, 390, 768, 1024, 1280 and 1440 px, both login dialogs, six public routes, video controls and the About slideshow. All website requests in the Chrome check stayed on the local origin. The earlier film.cjs autoplay assertion predates this design.

15 December 2026 · Updated the homepage motion in hospitalLanding.tsx, hospitalAbout.tsx, hospitalMotion.tsx, publicCare.tsx and design.css. The local hospital-view.mp4 is [illustrative aerial hospital footage by Juan Manuel Ferraro](https://www.pexels.com/video/aerial-view-of-hospital-5603767/) from Pexels. It plays muted and loops automatically with no visible controls. About photos and all publicly listed doctor cards flow continuously from left to right with no slideshow controls. The highlighted Our Doctors banner follows About. Hover pauses the rails, keyboard focus exposes the original items in a scrollable row, and reduced motion displays the hero image and static scrollable rows. The full doctor directory and appointment flow reuse the same data and routes.

`npm --prefix frontend run build`, `git diff --check` and PostgreSQL readiness passed. Local Chrome checked 720p autoplay and looping, rightward motion, three gallery images, all ten public demo doctors, the booking preselection, the doctor directory and reduced motion at viewport widths from 320 to 1440 px. Opened the updated homepage in Chrome. No backend changes.

15 December 2026 · Replaced the aerial hero with the locally bundled 1080p [doctor–patient consultation clip by Pavel Danilyuk](https://www.pexels.com/video/a-doctor-talking-to-her-patient-5998352/) and a matching fallback frame in doctor-consultation.webp. hospitalLanding.tsx and design.css place the copy next to the unfiltered video on desktop and below it on smaller screens. Muted autoplay and looping continue. Reduced motion shows the still frame. The previous aerial video is no longer imported by the frontend.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome verified the unfiltered 1080p loop, fallback frame, booking link visibility and layouts from 320 to 1440 px. Chrome also confirmed the About section and all ten public demo doctor cards are present. Opened the updated local homepage in Chrome.

15 December 2026 · The homepage hero video now fills the screen width behind the copy. Added a 1.25px blur and directional contrast overlay. The five supplied photos are bundled as WebP in frontend/src/hospital-photos and used in the About gallery, service cards, department artwork, sign-in screens, patient portal and CRM banners. Fictional doctor records use neutral icons with an illustrative profile label.

Removed the test credential shortcuts from patient and staff sign-in and the public sample-number button. The local report verification code is still available to enrolled test accounts. displayNames.ts changes the presentation of the known seeded facility, account and patient labels without renaming accounts, changing permissions or editing database records. Authentication and patient access rules remain server-side.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome verified the five photos, full-width video from 320 to 1440 px, six public pages, both sign-in screens, manual staff sign-in, a sample patient profile and all 27 modules visible to that staff account. The updated homepage was opened in Chrome.

15 December 2026 · Restored doctor portraits where available in publicCare.tsx, videoConsultation.tsx, patientPortal.tsx and doctorDirectory.tsx. The prior icon-only treatment for fictional doctors was too broad. The website and CRM still label fictional profiles as illustrative and use their existing photo endpoints. Build and Git whitespace checks passed. Chrome verified all ten homepage portraits, the public directory and an individual profile, video consultation, CRM portraits and the five supplied About photos. Opened the homepage at Our Doctors in Chrome.

15 December 2026 · Phase 4 guest appointment update. guestVisit.tsx and design.css consolidate booking into department and doctor, day and time, and contact details. The public slots endpoint in public_hospital.py and urls.py uses the same ClinicHours, exceptions, booked Visit conflict checks and IST window as the patient and CRM calendar. It serves only public doctors with a published department and excludes staff-only hours. Selected slots are rechecked on submit before creating a reception enquiry. The enquiry remains pending until reception confirms the appointment. The reception-assisted path accepts a preferred time and older callers retain their existing request format.

Ran `seed_demo_doctors --clinic-hours` against the local synthetic facility. It added ten 20-minute example OPD schedules for existing fictional doctors and the seven missing specialty departments. The ignored Mac launcher explicitly allows those seven names plus General Medicine. General Medicine uses reception assistance when no listed doctor is available. An actual facility needs its approved department allowlist and real clinic hours before publication. No schema changes.

`npm --prefix frontend run build` and `git diff --check` passed. Django `test clinic --noinput` passed all 77 tests, including the new coverage in test_lab_requests.py for blocked days, busy slots, unapproved departments, staff-only schedules and stale or mismatched submissions. Local Chrome verified all eight departments, doctor filtering, blocked Sundays, the three-step form on mobile, and doctor-card preselection. Synthetic website request #5 was assigned to reception with the chosen specialty and IST time. Opened the booking page in Chrome.

15 December 2026 · Added Emergency Help to the public header in hospitalLanding.tsx, emergencyHelp.tsx and design.css. The panel links to [India's 112 emergency response number](https://www.mha.gov.in/emergency-response-support-system-erss) and displays the hospital emergency desk and reception numbers when configured in the public hospital profile. The callback form is for non-urgent enquiries. public_hospital.py and urls.py validate, throttle and audit callbacks as reception Enquiries for the configured facility. No schema changes.

Frontend build, `git diff --check` and all 78 Django clinic tests passed, including test_reception_callback.py for CSRF, validation, facility routing and audit. Chrome verified header fit from 320 to 1440 px, keyboard dismissal and focus return, the 112 dial link and synthetic callback #7 from the appointment page. No emergency call was placed. Opened the updated homepage in Chrome.

15 December 2026 · Replaced the Contact Us panel with a Hospital Location section after FAQs and before the footer. hospitalLanding.tsx and design.css retain the #portal-contact bookmark and link to it from the header and footer. The panel uses an approved local map image when configured and the supplied hospital photo otherwise. It displays the published address, phone numbers and hours when available. Get directions uses the configured link or the public address to construct a [Google Maps directions URL](https://developers.google.com/maps/documentation/urls/get-started). The local profile has no published address or map details.

Frontend build and `git diff --check` passed. Chrome verified navigation from the appointment page, last-section placement, layouts from 320 to 1440 px, the local photo fallback, and address, call and directions links with a synthetic browser fixture. Opened the new section in Chrome. No backend changes.

15 December 2026 · Added a loopback-only Hospital Location preview in hospitalLanding.tsx and design.css. Connaught Place, New Delhi is a sample destination with a locally rendered WebP map in frontend/src/hospital-photos/delhi-location.webp, a fictional phone number and a reserved example email address. The map uses [OpenStreetMap data](https://api.openstreetmap.org/api/0.6/map?bbox=77.211,28.627,77.229,28.6385) and displays attribution. The initial map needs no external connection. Get Directions opens Google Maps when selected. Published location details take precedence, and the sample contact details have no dial or email actions. No facility records changed.

Frontend build and `git diff --check` passed. Chrome verified the local map and contact display from 320 to 1440 px with external requests blocked, the directions destination and attribution, and replacement of preview data when a published address is present.

15 December 2026 · Added an attributed Apollo Hospitals overview to the homepage About section in hospitalAbout.tsx and design.css. The five network counts retain the supplied screenshot figures and are labelled as a reference snapshot. History and care volumes are paraphrased from the Apollo Hospitals Delhi profile. These values are presented as Apollo's figures. The section is available at #portal-apollo-overview. Frontend build and Git whitespace checks passed. Chrome verified the five figures, background copy, links, five existing gallery photos and layout from 320 to 1440 px. Opened the section in Chrome.

15 December 2026 · Replaced the separate Apollo overview with CareOS copy in the main About section. hospitalAbout.tsx uses the facility name, its published introduction when supplied, booking, lab and patient records guidance, and the count of public departments from hospitalLanding.tsx. Removed the Apollo figures and their styles from design.css. Old bookmarks redirect to #portal-about. Frontend build and `git diff --check` passed. Chrome verified the CareOS copy, eight public departments, five gallery images, bookmark redirect and 320–1440 px layout. Opened the section in Chrome.

15 December 2026 · Restyled the main About section using the supplied layout reference. hospitalAbout.tsx and design.css put the CareOS heading and introduction side by side, followed by large figures and the existing moving photo gallery. hospitalLanding.tsx and publicCare.tsx share the public directory response for the listed doctor count and the directory cards. The overview shows public department and profile counts, the shared booking step count from guestVisit.tsx, and two lab collection options. Approved brand statistics can override these values. Frontend build and `git diff --check` passed. Chrome verified the layout from 320 to 1440 px, the local counts, one directory request, all five gallery entries and the doctor directory. No backend changes.

15 December 2026 · Updated CareOS branding from the supplied Health Care.png. The built-in ImageGen tool isolated the design on a transparent background. frontend/src/branding contains a compact mark and the full wordmark, both bundled locally. branding.tsx and branding.css apply the shared assets, with a brightness adjustment on navy. Updated the public header and footer, browser favicon, staff and patient sign-in, patient portal, CRM, dashboard preview, public stations and billing print layouts. Existing public brand configuration can still supply a facility logo.

`npm --prefix frontend run build` and `git diff --check` passed. Local Chrome verified image transparency and placement, the favicon, both signed-in workspaces and both public stations at 320 and 1440 px. Chrome print emulation verified the logo on invoices, cash receipts and payment receipts with synthetic data. Opened the homepage in Chrome.

15 December 2026 · Phase 4 public booking now opens the shared Our Doctors directory. hospitalLanding.tsx supplies one directory response, publicCare.tsx shows the published doctor and department counts and reuses the department and search filters, and guestVisit.tsx takes a card or profile selection directly to the doctor's schedule. design.css styles the selectable cards and appointment steps. Dates list only days with openings and times use IST. Reception assistance remains available. The existing API rechecks slots and creates a request pending reception confirmation.

`npm --prefix frontend run build` and `git diff --check` passed. `.careos-local/venv/bin/python .careos-local/manage.py test clinic.test_lab_requests --noinput` passed all 9 tests. Chrome at 320 and 1440 px verified directory counts, specialty filtering, live schedule dates and slots, profile entry, reception assistance and reopening the directory. The browser also verified stale-slot recovery and the request receipt with synthetic responses for submission.

15 December 2026 · Replaced the four Popular services thumbnails with locally bundled WebP stock photos mapped directly to their service cards in hospitalLanding.tsx. design.css handles mobile and desktop crops. theme.css retains the shared photo style for other screens and removes the old positional overrides for these cards. Photos from Pexels show [a telemedicine call by Kaboompics](https://www.pexels.com/photo/patient-using-a-laptop-to-describe-medical-problems-to-a-doctor-7195076/), [a hospital team by RDNE Stock project](https://www.pexels.com/photo/doctors-and-nurses-in-a-hospital-6129507/), [lab technicians by Pavel Danilyuk](https://www.pexels.com/photo/female-medical-practitioner-looking-at-test-tubes-samples-8442499/) and [a surgical team by Jonathan Borba](https://www.pexels.com/photo/a-surgeon-operating-on-a-patient-13697933/).

`npm --prefix frontend run build` and `git diff --check` passed. Chrome verified all four photos load with external requests blocked at 320, 768 and 1440 px, the service links and search navigation, and the mobile and desktop crops.

15 December 2026 · The eight published department cards and detail pages now share department-specific images from hospitalConfig.ts. Critical Care uses the supplied hospital ward photo. The other images are bundled WebP stock photos from Pexels for [Cardiology](https://www.pexels.com/photo/a-patient-getting-an-ecg-at-a-clinic-7108340/), [Dermatology](https://www.pexels.com/photo/dermatologist-examining-patient-s-scalp-with-dermatoscope-40594081/), [Emergency Medicine](https://www.pexels.com/photo/paramedics-standing-by-a-stretcher-outside-an-ambulance-8942700/), [Endocrinology](https://www.pexels.com/photo/a-person-measuring-his-glucose-blood-level-using-a-glucometer-6823509/), [General Medicine](https://www.pexels.com/photo/a-doctor-taking-a-patient-s-blood-pressure-14558560/), [Pediatrics](https://www.pexels.com/photo/a-doctor-examining-a-child-patient-5998459/), and [Radiology](https://www.pexels.com/photo/photo-of-person-laying-down-on-a-cat-scanner-7088484/). hospitalLanding.tsx and publicCare.tsx apply the crop positions.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome verified all eight cards and matching detail images at 320 and 1440 px with external requests blocked.

15 December 2026 · The homepage Departments section now uses one navy banner with the supplied hospital exterior photo. In hospitalLanding.tsx the banner controls the department list and the first four cards remain the default. design.css gives the cards a consistent photo and action layout and uses four columns from 960 px, two from 600 px, and one on smaller phones. hospital.css removes the superseded department-only layout rules. Department detail routes and booking entry remain available.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome at 320, 768, 960 and 1440 px verified the banner, responsive column counts, all eight departments via the banner control and the Cardiology booking entry.

15 December 2026 · Redesigned the homepage visit guide in hospitalLanding.tsx and design.css. The facilities panel uses the supplied hospital exterior photo and links to Hospital Location. The patient-experience panel explains requesting a visit, confirming by phone and checking records, then links to Patient Login. The panels sit side by side on wide screens and stack on narrower screens. The section is available at #portal-visit-guide.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome verified the responsive layout, locally bundled photo, three steps, Hospital Location navigation and Patient Login at 320, 768 and 1440 px.

15 December 2026 · Applied a deep plum, violet and lavender palette to the public website, patient portal and shared sign-in dialogs. design.css defines the scoped palette and applies it to the hero, header and footer, department and doctor banners, appointment flow and patient dashboard. hospital.css, theme.css, hospitalConfig.ts and the access dialog, patient chart, lab, surgery and video consultation styles use the same colors. The facility brand can still override the public primary and accent. CareOS artwork and emergency/error colors retain their original colors. The authenticated staff CRM remains on its existing workspace palette.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome at 320 and 1440 px verified the homepage, the six public service routes, booking controls, emergency actions, sign-in, the authenticated patient dashboard and foreground/background contrast for key buttons. Opened the homepage in Chrome.

15 December 2026 · Changed the public website header in design.css to deep teal with mint booking, active-navigation and focus accents. The contact strip and expanded mobile menu use the header palette. The public content retains its plum theme and Emergency Help retains red. Frontend build and Git whitespace checks passed. Chrome at 320 and 1440 px verified the header and navigation, emergency styling and booking access.

15 December 2026 · Changed the public header and mobile menu to warm cream with plum text and a violet booking button in design.css. hospitalLanding.tsx uses the standard CareOS logo on the cream header and the brighter version in the dark footer. Removed the homepage video and still-image blur and its overscan scaling. A left-to-right shade keeps the hero copy readable and leaves the right side clear. Frontend build and Git whitespace checks passed. Chrome verified the header, mobile menu, unfiltered looping video and reduced-motion still at 320 and 1440 px.

15 December 2026 · Homepage hero copy in design.css now uses a warm cream first line, a golden-yellow to apricot gradient on “Our Priority.” and a matching gold eyebrow. The gradient falls back to solid text when background clipping is unavailable or a forced-color palette is active. Build and Git whitespace checks passed. Chrome verified the gradient, forced-color fallback and unfiltered autoplay at 320 and 1440 px.

15 December 2026 · Added the shared transparent CareOS mark above the About CareOS heading in hospitalAbout.tsx, with responsive sizing in design.css. The heading provides the brand name to screen readers. Frontend build and Git whitespace checks passed. Chrome verified the same logo asset as the header and checked the section layout at 320 and 1440 px.

15 December 2026 · Fixed the footer wordmark by limiting the full-width image rule in hospital.css to photos inside grid articles. The shared logo keeps its intrinsic square and contain fit, and design.css aligns the footer brand link to its content width. Added #portal-footer in hospitalLanding.tsx for preview. Frontend build and Git whitespace checks passed. Chrome verified the unclipped logo, one-line name and Home link at 320, 768, 1078 and 1440 px.

15 December 2026 · Restored Autofill demo login in the shared AccessDialog for both Patient Login and Staff Login. accessDialog.tsx reads the matching synthetic account from the existing loopback-gated endpoint. The button fills the username and masked password and leaves sign-in to the user. Activation and disabled demo states omit the button. accessDialog.css styles the control using the current theme.

`npm --prefix frontend run build` and `git diff --check` passed. `.careos-local/venv/bin/python .careos-local/manage.py test clinic.test_demo_otp --noinput` passed all 10 tests. Chrome at 320 and 1440 px verified both demo accounts, autofill, explicit sign-in, activation and the disabled-demo state.

15 December 2026 · Restored the navy and light-blue palette in design.css for the public website, booking and service pages, shared sign-in and patient portal. The public header and mobile menu use navy with a pale blue booking button, and the homepage headline accents use light blue. hospitalLanding.tsx uses the dark-surface CareOS mark in both the header and footer. The homepage video retains its sharp presentation.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome at 320 and 1440 px verified the homepage, expanded mobile menu, all six public routes, emergency styling, appointment controls, sign-in and the authenticated patient dashboard.

15 December 2026 · Updated the public header and mobile menu to white with navy text and a blue booking button, while retaining the navy and light blue site palette. The homepage heading uses soft yellow and a gold-to-orange gradient. hospitalLanding.tsx uses the regular CareOS mark on the white header and the brightened mark in the navy footer. Frontend build and Git whitespace checks passed. Chrome at 320 and 1440 px verified the header, mobile menu, headline colors, forced-colors fallback and unblurred autoplay.

15 December 2026 · Adapted the supplied seed_live_demo.py into a one-time static import in backend/clinic/management/commands/seed_live_demo.py. The command verifies the configured synthetic main facility and demo settings, runs in one transaction, and uses an audit marker to prevent duplicate imports. It generates appointment records, inventory, beds and admissions, lab orders, prescriptions, billing, insurance and reception examples. Booked visits use existing clinic openings. Contact fields for imported patients are blank and sample communications are suppressed. The existing synthetic patient login received a completed visit, released report, medicine entries, bill and booked visit. Existing portal and CRM credentials and role assignments were preserved.

Ran `CAREOS_DEMO_OTP=true PATIENT_PORTAL_FACILITY_ID=1 .careos-local/venv/bin/python .careos-local/manage.py seed_live_demo --facility-id 1 --seed 7`. It imported 60 patients, 188 visits, 55 lab orders, 176 prescription items, 135 bills, 7 admissions and 15 insurance claims. A second run reported that the dataset was already installed. test_seed_live_demo.py covers facility restrictions, rollback, repeat safety, stock totals and chart visibility. All 80 Django clinic tests and `git diff --check` passed. Chrome verified the imported patient chart data and 79 total patients in Staff CRM, including the existing 19.

15 December 2026 · Removed the nine Operations tools pages from Staff Portal navigation, dashboard shortcuts and page dispatch in crmModules.ts, live.tsx and workflow.tsx. Unrecognized hashes, including former equipment QR links, select the dashboard. Inventory and Beds & IPD no longer link to Purchasing or Bed turnover. Existing backend records, APIs, standalone station routes and appointment check-in references were preserved. Removed the retired station launcher from operations.tsx and dashboard panel styles from styles.css.

`npm --prefix frontend run build` and `git diff --check` passed. Chrome at 320 and 1440 px verified the sidebar, dashboard, old tool URLs, Inventory, Beds & IPD and Appointments. The standalone kiosk route also rendered.

15 December 2026 · Prepared the local website, portal and clinical workflow changes for publication on top of the two GitHub sidebar icon commits. Kept one TypeScript declaration for PNG imports so both branding and module icons build. In the combined checkout, the frontend build and Git whitespace checks passed. Django system checks passed, migration drift was clear and all 87 tests passed against disposable local PostgreSQL data.
