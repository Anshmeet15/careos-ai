# Local offline and recovery rehearsal

The rehearsal uses a separate Compose project and an internal Docker LAN. It loads the same application images as the localhost stack. Neither rehearsal network has internet egress or a published HTTP port. The client checks outbound connectivity, loads the frontend assets and sends same-origin requests through the gateway. Use synthetic data only.

## Start a clean rehearsal

Run from the repository root in PowerShell with Docker Desktop running and `.env.rebuild` configured as in the README. Supply the synthetic demo password through standard input. The recovery verification requires the synthetic demo account to have Billing and Doctor roles in that rehearsal facility.

```powershell
$lan = @('compose','-p','careos-rebuild-lan','--env-file','.env.rebuild','-f','compose.yaml','-f','compose.lan.yaml','--profile','rehearsal')
docker @lan up --build -d --wait
docker @lan exec backend python manage.py seed_demo
docker @lan exec backend python manage.py shell -c "from django.contrib.auth import get_user_model; from clinic.models import Facility; from clinic.access import grant_role; u=get_user_model().objects.get(username='synthetic-demo'); f=Facility.objects.get(name='Demo Main Facility',organization__name='Synthetic Demo Hospital'); [grant_role(user=u,facility=f,role=r,actor=u) for r in ('billing','doctor')]"
```

Keep the seeded password in an ignored local file for these commands.

```powershell
$secret = Get-Content -LiteralPath .careos-local/lan-rebuild-password.txt
$secret | docker @lan exec -T client python /rehearsal/rehearse_local.py workflow | Tee-Object -FilePath .careos-local/rebuild-lan-proof.json
$secret | docker @lan exec -T client python /rehearsal/rehearse_local.py measure
```

## Backup and restore

Requires Python and 7-Zip. Keep the archive and its recovery password private and in separate storage. The script quiesces the LAN gateway, worker and backend while capturing the PostgreSQL dump and document tar. It writes an AES-encrypted 7z archive with encrypted headers, plus an internal checksum manifest. The archive password is prompted unless a local key file is explicitly provided.

```powershell
python ops/backup_local.py backup careos-rebuild-lan .careos-local/backups/lan-rehearsal.7z
foreach ($service in @('backend','frontend','worker','client')) {
    docker tag "careos-rebuild-lan-${service}:latest" "careos-rebuild-restore-${service}:latest"
}
python ops/backup_local.py restore careos-rebuild-restore .careos-local/backups/lan-rehearsal.7z
```

The restore uses a single internal Docker network, validates both internal checksums and refuses to write into a target with existing database tables, document files, or running application services. The check reads the bill, corrected OCR draft and original image through the restored gateway and compares them with the source proof.

```powershell
$proof = Get-Content -LiteralPath .careos-local/rebuild-lan-proof.json -Raw
@($secret,$proof) | docker compose -p careos-rebuild-restore --env-file .env.rebuild -f compose.yaml -f compose.lan.yaml -f compose.restore.yaml --profile rehearsal exec -T client python /rehearsal/rehearse_local.py restore
```

The desktop demo uses the separate `careos-rebuild` project. Physical facility network acceptance, backup scheduling, retention and clinic data remain pending.
