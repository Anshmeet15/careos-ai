# ADR 0004 — Deferred local AI

Status · Accepted for Phase 1

Add OCR after the core clinic workflow works end to end. Run it locally using
Phase 5 document processing with Celery and Redis. Store the source document
separately from the editable OCR draft. Show job progress and let staff review
and correct the draft. Record the model version, license, and checksum and
verify OCR with outbound internet disabled.

Add a locally run translation pair only if the pilot requires it. The OCR
model, supported documents, and any translation language pair are Pending.
Voice and text-to-speech are outside the core build.
