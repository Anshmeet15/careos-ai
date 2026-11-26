# ADR 0003 — Authentication and audit

Status · Accepted for Phase 1

Use Django login and logout with server-side sessions. Use secure, HttpOnly
session cookies in production and Django CSRF validation for login and other
unsafe requests. The React client sends the CSRF token on same-origin writes.
Enforce role and scope permissions on the server for every protected operation.

Keep clinical notes in draft until an authorized clinician signs them.
Record sensitive changes in a restricted audit history with the actor,
action, timestamp, scope, record reference, and outcome as applicable. Keep
patient details and clinical text out of logs, metrics, and service worker
caches. Verify in Phase 3 that protected operations require authentication
and that unsafe requests without valid CSRF protection are rejected.

Clinician sign-off authority and the pilot staff role matrix are Pending.
