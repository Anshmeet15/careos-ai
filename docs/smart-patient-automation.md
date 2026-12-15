# Smart Patient Automation

## Workflows

- In the Patient Portal, choosing a doctor and slot creates an enquiry. The request appears under My Appointments as awaiting confirmation and does not reserve the slot. Reception can confirm the chosen time from Enquiries or arrange a different slot. Confirmation checks current availability under the facility lock before creating the appointment and its OPD token. The older direct-booking APIs preserve their existing contracts for legacy clients.
- Tokens are numbered separately by facility, department, doctor, date and morning or afternoon. Reception and the assigned doctor can call, skip and recall checked-in patients and start consultations. Completion runs through the existing authorized Note Review sign-off. The patient sees their token, the serving token, the number ahead and an estimate. The portal and OPD Automation refresh every 12 seconds while visible. The estimate uses the configured slot length, active consultation and patients already checked in. It is an estimate of clinic workload.
- Doctors can add and revise draft medicines and document a diagnosis and follow-up recommendation. The reviewer receives the draft medication list and signs against its current revision. Sign-off stores the PDF snapshot in the database and makes it available only through the patient's authenticated Records API. The document uses the facility name and its approved logo when configured. Reports and diagnoses are excluded from WhatsApp messages.
- An explicit follow-up date takes priority. The default interval applies only when the clinician requests follow-up. Clinicians and reception can move or cancel eligible reminders in the existing Follow-ups worklist. A booking made through that worklist or an approved patient follow-up request closes the linked reminder.
- WhatsApp delivery checks the patient's preference, the phone bound to that preference and reception's recorded care consent at dispatch. Changing the phone or opting out makes the previous preference ineligible. The outbox records queued, accepted, delivered, simulated, failed and suppressed states. The worker retries a definitive provider rate limit with bounded backoff. A timeout or otherwise ambiguous result is recorded as failed for reconciliation with the signed provider webhook, since retrying could send twice.

## Local verification and scheduling

Migrations `0033_smart_patient_automation` and `0034_existing_opd_tokens` add the new records and assign tokens to existing upcoming bookings and active same-day visits. Backfilling tokens does not queue booking messages.

```sh
python manage.py migrate --noinput
CAREOS_WHATSAPP_PROVIDER=mock python manage.py run_patient_automation --watch
python manage.py test clinic --noinput
```

The mock provider advances eligible messages to **simulated** without sending anything. The Compose `patient-automation` service runs every 30 seconds. On deployments without a long-running service, invoke `python manage.py run_patient_automation` from a recurring backend scheduler. The default `off` setting allows work to be queued, with delivery disabled. Keep the worker and Django API on the same database. A browser tab is not required.

For the Chrome smoke test, use a loopback synthetic installation with the patient and staff autofill accounts, an active doctor and future openings. The test creates and confirms real synthetic requests in that local database. Install Playwright Core in the test environment, or set `CAREOS_PLAYWRIGHT_MODULE` to its installed path.

```sh
npm --prefix frontend run build
node frontend/tests/smart-opd.cjs
```

## WhatsApp Cloud API configuration

Configure the server-side variables in [.env.example](../.env.example). Set `CAREOS_WHATSAPP_PROVIDER=meta` with the Graph version, phone number ID, access token and signed webhook credentials. Leave demo OTP disabled for delivery. Configure each approved utility template and its language. The worker sends template values in the following order.

| Template variable suffix | Body parameters |
| --- | --- |
| `BOOKING` | Token, doctor name, appointment time in IST, facility and OPD location |
| `QUEUE_SOON`, `QUEUE_DELAY` | Token, current estimated minutes |
| `CALLED` | Token |
| `PRESCRIPTION` | None. Use neutral wording and a static link to the authenticated Patient Portal |
| `FOLLOW_UP` | Follow-up date. Use a static link to the authenticated booking page at `/?patient=1&access=existing#book` |

Register the HTTPS callback at `/api/v1/whatsapp/webhook/` and subscribe to WhatsApp message status updates. Verify the phone ID, templates, recipient consent process, accepted and delivered callbacks, failure handling, worker monitoring and fallback reception workflow with the facility before enabling delivery. Choose the default recommended follow-up interval using `CAREOS_FOLLOWUP_DAYS` (7 by default). [Meta WhatsApp Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview)
