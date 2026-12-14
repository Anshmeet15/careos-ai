# CareOS AI

**AI assistants** should read [ai.md](ai.md) first, then follow [AGENTS.md](AGENTS.md) before starting work.

Browser-based clinic software for localhost development. The clinic workflow supports staff setup, patient registration and search, appointments and check-in, the OPD queue, draft notes with separate clinician sign-off, and cash bills with printable receipts.

## Start the rebuild on Windows

Start Docker Desktop in Linux container mode. Run these commands from the repository root in PowerShell. The configuration step creates a separate, ignored file and preserves an existing configuration.

```powershell
if (-not (Test-Path -LiteralPath .env.rebuild)) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $secret = New-Object byte[] 48
        $dbPassword = New-Object byte[] 32
        $rng.GetBytes($secret)
        $rng.GetBytes($dbPassword)
        $config = (Get-Content .env.example -Raw).Replace('replace-with-a-random-local-secret', [Convert]::ToBase64String($secret)).Replace('replace-with-a-random-database-password', [Convert]::ToBase64String($dbPassword))
        [IO.File]::WriteAllText((Join-Path $PWD '.env.rebuild'), $config)
    } finally {
        $rng.Dispose()
    }
}
docker compose --env-file .env.rebuild up --build -d --wait
docker compose --env-file .env.rebuild exec backend python manage.py seed_demo
```

Enter a new local demo password when prompted. Visit **http://127.0.0.1:15175/**, select **Launch CareOS CRM**, and sign in as `synthetic-demo`. Run the seed command once per fresh database. To change the existing demo password, run `docker compose --env-file .env.rebuild exec backend python manage.py changepassword synthetic-demo`.

The Django admin at `/admin/` is a separate maintenance interface. Use `docker compose --env-file .env.rebuild exec backend python manage.py createsuperuser` to create a local maintenance account if needed. The dashboard checks facility role assignments independently of Django admin access.

The Compose project uses its own `careos-rebuild_postgres-data` volume. The frontend gateway serves static files and proxies the API on the same localhost origin. Versioned endpoints `/api/v1/health/` and `/api/v1/ready/` report backend liveness and PostgreSQL readiness respectively.

## Checks and shutdown

```powershell
docker compose --env-file .env.rebuild exec backend python manage.py check
docker compose --env-file .env.rebuild exec backend python manage.py makemigrations --check --dry-run
docker compose --env-file .env.rebuild exec backend python manage.py test
docker compose --env-file .env.rebuild stop
```

## Try the clinic workflow with synthetic data

Sign in as `synthetic-demo`. In **Facility Setup**, create a synthetic doctor, clinician reviewer and billing user with separate passwords. The demo account can register patients and book, manage and check in visits. Use the doctor account to start its assigned visit and save a draft. Use the clinician reviewer account to sign it and the billing account to issue and print the cash receipt. The demo account can then review the events in **Audit History**.

The live dashboard counts scheduled, non-cancelled appointments for the current IST date, current waiting and consulting visits, and signed visits across all dates. The queue and counters follow the signed-in role and selected facility. The queue displays up to 30 active visits and has a refresh control.

For optional attachments, open **Documents** and find a patient. Authorized staff can upload an English PNG or JPEG, follow OCR progress, and download the original. Clinicians can correct the draft. See [local OCR setup and measurements](docs/local-ocr.md).

In **Laboratory**, the attending doctor can order a test after starting an assigned encounter. A lab technician saves the result. The attending doctor or an authorized clinician reviewer marks it reviewed using a separate account from the result author. Reviewed results are locked, and each action appears in facility audit history. Pilot test catalog, structured units and reference ranges, and result print formats remain pending.

In **Pharmacy**, a staff member with the facility Pharmacy role adds catalog items, receives whole-unit stock and records dispensing against a signed visit. Dispensing and stock receipt are audited and retries of the same request do not move stock twice. Prescription rules, lot and expiry tracking, returns, and bill integration are pending pilot decisions.

In **Inventory**, facility administrators and Inventory staff add general supplies with a unit, receive stock and issue supplies to departments within the selected facility. The recent movement log shows the quantity, destination and remaining stock. Supplier purchasing, stock adjustments and reorder thresholds remain pending.

In **Beds & IPD**, facility administrators and Inpatient desk staff configure wards and beds, admit a patient from a checked-in visit, transfer to an available bed and record discharge. Availability updates after each action. Discharge summaries, clinical discharge authorization rules and inpatient charges remain pending pilot decisions.

In **Insurance**, facility administrators and Insurance desk staff record patient coverage and track one claim per bill. Enter a submission reference after submitting externally, then record the insurer's decision. Claim tracking leaves existing cash receipts and bill totals unchanged. Eligibility verification, insurer integration, partial approvals and settlements remain pending pilot decisions.

In **Reports**, facility administrators can select an inclusive IST date range for appointment, billing, lab, dispensing, supply issue, admission, discharge and claim totals. Beds and stock availability show the current facility snapshot. Reports show aggregates and are scoped to the selected facility.

See the [offline LAN and restore rehearsal](docs/local-recovery.md) and [local performance results](docs/local-performance.md) for the isolated verification commands and measured limits.

The [local handoff guide](docs/local-handoff.md) lists startup and shutdown commands, staff access and current module coverage.

To review the synthetic reference design separately, visit `http://127.0.0.1:15175/?preview=1`. Pilot-specific registration fields, duplicate-patient rules, currency and receipt format are pending. Translation and additional hospital modules require their own approved steps.

## Local simulation and KPI definitions

- **Communication Centre and Campaigns.** SMS, email, and WhatsApp record a simulated delivery in this build. Manual calls are logged locally. Only opted-in patients are eligible for the selected channel and purpose. Campaigns require an approved template and a due date. An authorized administrator can run a due campaign in the app. A deployment scheduler can also invoke `python manage.py run_due_campaigns --facility FACILITY_ID --actor ADMIN_USERNAME` for scheduled simulations. Results are attributed to the campaign and distinguish simulated deliveries from suppressed recipients.
- **Integrations.** HIS/EHR, lab/radiology, pharmacy, billing, and external portal adapters are marked **Awaiting setup**. The Integrations screen records local mock checks, failures, and retries without transmitting records. Before implementing a vendor adapter, confirm endpoint access, authentication, patient identity mapping, sources of truth, and reconciliation with the facility. The local portal is separate from the external portal adapter.
- **Reports.** Period dates are inclusive IST dates. OPD wait time is the mean duration from check-in to the first recorded encounter start among visits with both timestamps. Net collections are legacy cash receipts plus deposits/payments less recorded refunds in the period. Outstanding dues are the current per-invoice positive balances. Referral conversion is the share of referrals created in the period with a completed linked visit. NPS is the percentage of promoters (9–10) minus detractors (0–6). Bed occupancy and pharmacy/supply availability are current facility snapshots. Insurer settlements are tracked separately from patient receipts. Patient lifetime value and care-plan adherence stay unavailable until their sources and definitions are configured.
- **Patient portal.** A facility admin with reception access can provision a patient account from Patient 360°. The patient uses **Patient portal** on the starting page to book an appointment and view their own released records. Only a reviewer can release a reviewed lab or radiology result. Report uploads accept PNG and JPEG. Reception can also download released reports from a patient's profile under **Patients**; each staff download is recorded in audit history.

## Hospital operations tools

The signed-in Dashboard lists the new operations tools available for the active facility and staff role. Each also has its own sidebar page.

- **Check-in kiosk and waiting-room display.** Reception issues the booking QR/reference from Appointments. Start the kiosk or the department display from its module and open the 12-hour station link in a dedicated browser profile. Treat station links as credentials. The kiosk verifies a booking reference and date of birth on the scheduled IST day, and locks the reference after five failed attempts. Reception can reissue the reference or check the patient in at the desk. The QR contains only the reference and works with a keyboard-style QR reader. The display refreshes every eight seconds and reads only the chosen queue's token, room or counter, and status. Confirm the date-of-birth verification policy and station placement before a pilot.
- **Handover and housekeeping.** Handover tasks retain their original ward, department, shift, and owner across shifts. A separate incoming staff member acknowledges the task. After discharge, the bed is unavailable until the assigned housekeeper or an admin starts cleaning and marks it ready. Existing occupied beds and historical discharges are preserved.
- **Equipment and theatre.** Biomedical staff manage service tickets and mark repaired assets operational when no open breakdown remains. Equipment labels open a facility-scoped issue form after staff sign-in. Theatre managers configure rooms and schedule procedures. The server checks overlapping room, patient, clinician, and equipment reservations.
- **Consent, quality, and international documents.** These modules accept PDF, PNG, or JPEG evidence. Downloads use scoped endpoints, are audited, and are returned as attachments. Consent versions require facility approval. A digital-signature provider is awaiting setup. The international desk must be enabled for each facility by an administrator. Staff with the relevant desk and reception permissions can convert international enquiries through the existing appointment workflow.
- **Transport and purchasing.** Transport staff see their assigned requests, and ward staff can manage assignment or cancellation. Configure a facility approval limit and use a separate administrator to approve purchase orders. Confirmed partial deliveries update the existing Inventory ledger once per receipt, including retries. Invoice references are recorded as supplier references.
