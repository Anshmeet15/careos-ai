# CareOS AI

CareOS AI is a clinic management project for patient registration, appointments,
check-in, queues, clinical note sign-off, billing, receipts, and audit history.

## Local development

Install Docker with the Compose plugin and start the Docker engine. From the
repository root, copy the environment template and edit the two
`replace-with-…` values in your local `.env`.

```powershell
Copy-Item .env.example .env
```

On macOS or Linux, use `cp .env.example .env`. Then run:

```sh
docker compose up --build -d --wait
docker compose ps
```

Open [http://localhost:5173](http://localhost:5173). The React PWA reports
backend liveness and PostgreSQL readiness through the same origin.
If port 5173 is in use, set `CAREOS_FRONTEND_PORT=15173` in `.env` before
starting Compose and open [http://localhost:15173](http://localhost:15173).

| Endpoint | Expected result |
| --- | --- |
| `GET /api/v1/health/` | HTTP 200 when Django is responding |
| `GET /api/v1/ready/` | HTTP 200 when a PostgreSQL query succeeds, HTTP 503 when it fails |

Compose runs migrations before starting Django. To run migrations and checks
against the running stack:

```sh
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T backend python manage.py check
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T backend python manage.py test
```

To verify readiness during a database outage, stop PostgreSQL, select **Check
again** on the status page, then start PostgreSQL and check again. The API
should stay **Online** while PostgreSQL changes to **Unavailable**, then back
to **Ready** once the database is accepting connections.

```sh
docker compose stop db
docker compose start db
```

Run `docker compose down` when finished. The named PostgreSQL volume persists
across restarts. Rebuild with `docker compose up --build -d --wait` after changing
app files. Use synthetic patient data for development and testing.

## Project documentation

- [Implementation roadmap](docs/implementation-roadmap.md)
- [Implementation plan and architecture decisions](docs/implementation-plan.md)
- [Pilot workflow checklist](docs/pilot-workflow-checklist.md)
- [Project instructions](AGENTS.md)
