from django.conf import settings
from django.db import models


class OPDSession(models.Model):
    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    department = models.ForeignKey("Department", on_delete=models.PROTECT)
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    day = models.DateField()
    period = models.CharField(max_length=2)
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["facility", "department", "doctor", "day", "period"], name="unique_opd_session",
        )]


class OPDToken(models.Model):
    visit = models.OneToOneField("Visit", on_delete=models.PROTECT, related_name="opd_token")
    session = models.ForeignKey(OPDSession, on_delete=models.PROTECT, related_name="tokens")
    number = models.PositiveIntegerField()
    called_at = models.DateTimeField(null=True)
    skipped_at = models.DateTimeField(null=True)
    started_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["session", "number"], name="unique_opd_token_number")]


class PatientNotification(models.Model):
    class Kind(models.TextChoices):
        BOOKING = "booking"
        QUEUE_SOON = "queue_soon"
        QUEUE_DELAY = "queue_delay"
        CALLED = "called"
        PRESCRIPTION = "prescription"
        FOLLOW_UP = "follow_up"

    class Status(models.TextChoices):
        PENDING = "pending"
        SENDING = "sending"
        ACCEPTED = "accepted"
        DELIVERED = "delivered"
        SIMULATED = "simulated"
        FAILED = "failed"
        SUPPRESSED = "suppressed"

    visit = models.ForeignKey("Visit", on_delete=models.PROTECT, related_name="notifications")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    occurrence = models.CharField(max_length=80, default="")
    due_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    provider_id = models.CharField(max_length=255, blank=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["visit", "kind", "occurrence"], name="unique_patient_notification_event",
        )]


class ReleasedPrescription(models.Model):
    visit = models.OneToOneField("Visit", on_delete=models.PROTECT, related_name="released_prescription")
    # Store the immutable PDF inside the database. It has no public storage URL.
    pdf = models.BinaryField(editable=False)
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    released_at = models.DateTimeField(auto_now_add=True)
