# Existing patient portal handoff

14 December 2026 · Local development · Synthetic records only

## Start and sign in

Use the existing initialized cluster on this Mac. Do not start duplicate listeners. Run the servers in separate terminals from the repository root. The ignored launcher migrates the development database on startup. It serves the built frontend without automatic reload.

```sh
(cd frontend && npm run build)
.careos-local/node_modules/@embedded-postgres/darwin-arm64/native/bin/postgres -D .careos-local/data -h 127.0.0.1 -p 15432 -k '' -c log_statement=none -c log_min_error_statement=panic -c log_error_verbosity=terse
.careos-local/venv/bin/python -u .careos-local/run.py
```

- [Existing Patient](http://127.0.0.1:15175/?patient=1&access=existing) opens the new patient workspace.
- [New Patient](http://127.0.0.1:15175/?patient=1&access=new) opens the existing guest appointment intake at `/#portal-service-appointments`. Both patient links previously went to services. Reception still registers the patient after checking possible duplicates.
- [Hospital staff](http://127.0.0.1:15175/?crm=1&launch=1) opens staff sign-in. Use separate browser profiles for staff and patient because the session is shared within a profile.

The local launcher provisions synthetic-demo for reception and administration. In a fresh synthetic facility, run the following once after migrating. This was already run on this Mac. The command refuses to overwrite its doctor.

```sh
PATIENT_PORTAL_FACILITY_ID=1 CAREOS_DEMO_OTP=true .careos-local/venv/bin/python .careos-local/manage.py seed_portal_chart
```

1. Use Fill staff login and sign in. Under Patients, search for Synthetic Chart A (published follow-up and private draft) or Synthetic Chart B (empty chart). Use the patient number to verify the match. The sample clinician has weekly hours and one leave date. To sign in as this doctor, use the interactive Django command `.careos-local/venv/bin/python .careos-local/manage.py changepassword synthetic-chart-doctor` on this Mac. No shared doctor password is seeded.
2. For the demo, simulate the identity check in Patient portal. In real operation the reception administrator must verify identity under the approved hospital procedure. Use Enable patient portal or Issue invitation and revoke previous login on an existing account. Apply verified action. Copy the User ID and one-time link privately. Clinical access requires both reception and admin roles for provisioning, then the patient's own login. Issuing an invitation revokes old access immediately. Only reissue for the intended synthetic account.
3. In a separate browser profile, open the link within 30 minutes, choose a password and sign in. The link uses a fragment removed by the client. The server stores a digest. Browser tests used ephemeral passwords. Reissue a link to try either sample. There is no need to self-register. Recovery and disablement use the same verified staff panel.
4. Use Doctor Desk with an assigned consultation or completed visit. Find older visits by number. Patient 360 publication entries support private draft, preview, release and withdrawal. Signed visit notes stay internal. Visit and discharge summaries require a signed note. Pending doctor-assigned follow-ups and theatre bookings can be linked to a new publication. OPD prescriptions still come from the signed encounter and pharmacy workflow. The inpatient and discharge order records are clinician-managed displays with revisions. They do not record administration or drive dispensing.
5. Use Beds & IPD to allocate and transfer. The original admission and bed constraints remain authoritative. A discharged bed requires the existing housekeeping clearance before reuse. Transfers use the existing release rules. The active assignment comes from Admission and timestamped history uses bed IDs in facility audit events. Older missing history cannot be reconstructed.
6. Use Patients → Historical PDFs to stage documents. Stable facility, source and external ID identify imports. Match both patient and visit numbers manually. Leave ambiguous items in the queue. The assigned doctor reviews the private original and publishes the entry. A repeated source with changed content is rejected. PDFs are size and format checked, not malware scanned.
7. Configure OPD hours under Setup or Appointments. Use split IST ranges for breaks and date exceptions for leave, holidays or overrides. One schedule per doctor and facility defines department, OPD location, duration and staff-only restrictions. Capacity is one. The portal offers 30 calendar days. Doctors without configured hours have no online slots. Reception can request resolution of affected visits without automatically moving them. Patient requests and non-urgent contact go to Enquiries. Only the original patient message and status are returned.

## Code and migration inventory

| Area | Files under the repository root |
| --- | --- |
| Server | `backend/clinic/` — `availability.py`, `longitudinal.py`, `models.py`, `urls.py`, `views.py`, `patient_portal.py`, `workflow.py`, `inpatient.py` |
| Fixtures and tests | `backend/clinic/management/commands/seed_portal_chart.py`, `backend/clinic/test_longitudinal.py` |
| Database | `backend/clinic/migrations/0029_chartentry_chartrevision_clinichours_portalaccess_and_more.py`, `0030_bed_room_chartentry_regimen_archiveintake.py`, `0031_chartentry_theatre.py`, `0032_portalrequest.py` |
| Client | `frontend/src/` — `patientChart.tsx`, `patientChart.css`, `chartStaff.tsx`, `main.tsx`, `hospitalLanding.tsx`, `hospitalConfig.ts`, `frontDesk.tsx`, `inpatient.tsx`, `workflow.tsx` |
| Handoff | `ai.md`, `docs/existing-patient-portal.md` |

0029 adds access state, publications, revisions, schedules and patient booking keys. 0030 adds optional room, medication details and a staging queue. 0031 links theatre bookings. 0032 connects portal requests to Enquiries. Existing patient IDs and visits are preserved. These depend on the existing working tree through 0028. Include those dependencies in any release. Do not publish or enable records in bulk. Before a deployment, snapshot PostgreSQL and private media together, test restoration on an isolated copy, inspect `manage.py migrate --plan`, then apply migrations only to the intended database. Reversing these migrations drops new history. Prefer restoring the matching database, media and app snapshot if rollback is needed.

## Verification

- `cd frontend && npm run build` passed TypeScript and esbuild. No separate lint script is defined. `git diff --check` passed.
- With `.careos-local/venv/bin/python .careos-local/manage.py` as the command prefix, `migrate --noinput` applied 0029–0032 locally, `check` found no issues, `makemigrations --check --dry-run` found no drift and `test clinic --noinput` passed 75 tests on PostgreSQL. Coverage includes existing registration through check-in, sign-off, billing and receipt, facility permissions, report access, private drafts, reissue and expiry, revocation, admission transfers and discharge, order changes, archive reconciliation, cross-patient denials, appointment retries and failed rescheduling. Concurrent transactions competed for the same doctor slot and the same bed. One reservation won in each test.
- `node .careos-local/check-chart.cjs` passed in Chrome. This machine-specific ignored helper resets the two sample logins and books, moves and cancels a synthetic follow-up. It checks all three entries, staff login, Patient 360 links, activation, all patient sections at 360 and 1280 px, an empty record, simulated API failure, and staff calendar persistence. Refreshing an active admission and clinical publication were exercised by API tests. Full bedside, archive and pharmacy workflows were not exercised in Chrome. Readiness returned database OK.

## Remaining before rollout

- The record scope is one canonical patient in one facility. No automatic merging, cross-branch patient aggregation or external structured encounter import is implemented. Historical OPD and IPD rows already held in CareOS are read directly. External history support is limited to PDF reconciliation against existing visits. No separate waiting-for-bed state exists in the authoritative admission model.
- Booking rules support one duration and department per doctor per branch. No fee catalogue, different appointment-type quotas, recurring global holiday feed or per-patient daily cap exists. Unconfigured legacy reception scheduling and legacy self-service APIs still exist. Review or retire those routes and the older dual-role password provisioning API before rollout. The longitudinal chart requires verified activation. The separate website report OTP flow is unchanged.
- Review the hospital's identity checks, historical visibility, release and withdrawal rules, rights to access records, retention, deletion and audit policy with authorized privacy and clinical owners. The repository provides no approved retention schedule. Confirm whether signed prescriptions, assignment history and issued bills may be shown automatically. Configure secure cookies, TLS, private media, shared throttling cache, production contact numbers, upload scanning, backup retention and access monitoring. Verify clinician order governance and release permissions before any clinical use.
- In-app updates refresh every minute and on return. No live messages were sent. There is no external reminder provider, medication administration feed, online payment, caregiver access, live chat or video integration in this work. No hosted, physical LAN, production performance, accessibility certification or compliance verification was performed.
