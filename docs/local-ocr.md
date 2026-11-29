# Local document OCR

Open **Documents**, find a synthetic patient by name or patient number, and select an attachment. Reception and doctors can upload or retry. Reception, doctors, and clinician reviewers can browse attachment history and download original images at assigned facilities. Doctors and clinician reviewers can correct OCR text. The server scopes every document request to the organization, facility and patient.

Uploads support one English PNG or JPEG image, up to 8 MiB and 12 megapixels. A submission returns a job ID and the UI follows its state. Blank or unreadable results show an OCR failure. Retry creates a new job and reuses the same original. Documents are optional for all core clinic workflows. OCR output is an editable document draft and does not enter the signed encounter note automatically.

Django stores originals in the private `careos-rebuild_documents` volume. The Celery worker reads this volume through a read-only mount. PostgreSQL stores job state and draft text, while Redis carries queued job IDs. Worker access is limited to the internal Compose network. Tesseract receives image bytes locally and needs no external API.

## Measured on the rebuild worker

| Item | Verified value |
| --- | --- |
| OCR engine | Tesseract 5.5.0 |
| English language package | Debian `tesseract-ocr-eng` version `1:4.1.0-2` |
| Model license | Apache-2.0, from the installed package copyright file |
| Model SHA-256 | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` |
| English model disk usage | 4,113,088 bytes |
| All installed tessdata files | 14,679,928 bytes |
| Worker image size from Docker | 116,680,366 bytes |
| Peak OCR process RSS | 37,160 KiB for a single 1300 × 450 synthetic grayscale PNG, one OCR thread |

These measurements describe the installed build and the stated input. Peak RSS covers the extraction process. To recheck the installed engine and model:

```powershell
docker compose --env-file .env.rebuild exec -T worker tesseract --version
docker compose --env-file .env.rebuild exec -T worker sha256sum /usr/share/tesseract-ocr/5/tessdata/eng.traineddata
```

Pilot document formats, PDF upload, translation and clinic-specific reviewer requirements remain pending.
