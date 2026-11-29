import logging
import subprocess
from time import perf_counter, time

from billiard.exceptions import SoftTimeLimitExceeded
from celery import shared_task
from django.conf import settings

from .models import Attachment


logger = logging.getLogger(__name__)


@shared_task(bind=True, acks_late=True, reject_on_worker_lost=True, soft_time_limit=40, time_limit=45)
def extract_document(self, job):
    queued_at = (self.request.headers or {}).get("queued_at")
    wait_ms = max(0, (time() - queued_at) * 1000) if isinstance(queued_at, (int, float)) else None
    start = perf_counter()
    rows = Attachment.objects.filter(job_id=job, status__in=[Attachment.Status.QUEUED, Attachment.Status.RUNNING])
    if not rows.update(status=Attachment.Status.RUNNING):
        return
    document = rows.first()
    if not document:
        return
    running = rows.filter(status=Attachment.Status.RUNNING)
    try:
        with document.original.open("rb") as source:
            result = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "eng"], input=source.read(),
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                check=True, timeout=30, env={"OMP_THREAD_LIMIT": "1"},
            )
        text = result.stdout.decode("utf-8", errors="replace").strip()
        if not text or len(text) > 50000:
            raise ValueError("OCR output is empty or too long.")
    except (OSError, subprocess.SubprocessError, SoftTimeLimitExceeded, ValueError):
        running.update(status=Attachment.Status.FAILED)
        log_timing("failed", wait_ms, start)
        return
    running.update(status=Attachment.Status.READY, draft=text, version=1)
    log_timing("ready", wait_ms, start)


def log_timing(status, wait_ms, start):
    if settings.CAREOS_TIMING and wait_ms is not None:
        logger.warning("ocr_timing status=%s queue_ms=%.3f runtime_ms=%.3f",
                       status, wait_ms, (perf_counter() - start) * 1000)
