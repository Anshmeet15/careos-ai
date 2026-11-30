# CareOS AI local handoff

Use the application at **http://127.0.0.1:15175/** on the Windows PC running Docker Desktop. From the repository root in PowerShell:

```powershell
docker compose --env-file .env.rebuild up --build -d --wait --wait-timeout 120
docker compose --env-file .env.rebuild ps
curl.exe -fsS http://127.0.0.1:15175/api/v1/ready/
```

For a new database, create the local configuration and seed the synthetic account using the [README](../README.md). The existing demo username is `synthetic-demo`. The password remains in the ignored local demo password file or is chosen at setup for a new database. Use separate synthetic staff accounts for doctor, reviewer, and lab technician actions. Facility Setup creates scoped staff accounts.

| Area | Local workflow |
| --- | --- |
| Clinic | Patient registration and search, appointment booking and changes, check-in, queue, encounter draft, separate sign-off, billing and receipt |
| Documents | Optional English PNG or JPEG uploads, local OCR, editable draft and original download |
| Laboratory | Visit-linked order, result entry, clinician review |
| Pharmacy and Inventory | Stock receipt, signed-visit dispensing, department supply issue and movement audit |
| Beds and IPD | Ward and bed setup, admission, available-bed transfer and discharge |
| Insurance | Coverage, bill-linked claim draft, manual external reference and decision tracking |
| Reports | Facility-scoped aggregates with an inclusive IST date range and current bed/stock snapshots |

To stop the application while retaining data, run `docker compose --env-file .env.rebuild stop`. The [local recovery guide](local-recovery.md) covers encrypted rehearsal backups and restoring into an empty project. Keep the backup recovery key in separate private storage.

The default network binding is localhost. Physical facility LAN validation, automated backup scheduling, real-data approval and migration, jurisdiction-specific billing and claims requirements, and hosting are pending. The app uses synthetic data for its local handoff.
