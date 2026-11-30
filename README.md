# CareOS AI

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

Enter a new local demo password when prompted. Visit **http://127.0.0.1:15175/** and sign in as `synthetic-demo`. Run the seed command once per fresh database. To change the existing demo password, run `docker compose --env-file .env.rebuild exec backend python manage.py changepassword synthetic-demo`.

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
