from django.conf import settings
from django.db import models

from .models import Department, Facility


class Patient(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    birth_date = models.DateField()
    phone = models.CharField(max_length=30, blank=True)

    class Meta:
        indexes = [models.Index(fields=["facility", "name"])]


class Visit(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked"
        WAITING = "waiting"
        CONSULTATION = "consultation"
        COMPLETE = "complete"
        CANCELLED = "cancelled"
        NO_SHOW = "no_show", "No-show"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    scheduled_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.BOOKED)
    checked_in_at = models.DateTimeField(null=True)
    walk_in = models.BooleanField(default=False)


class Note(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.PROTECT)
    text = models.TextField()
    diagnosis = models.CharField(max_length=500, blank=True, default="")
    follow_up_on = models.DateField(blank=True, null=True)
    follow_up_requested = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    signed_at = models.DateTimeField(null=True)


class Bill(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.PROTECT)
    items = models.JSONField()
    total = models.DecimalField(max_digits=12, decimal_places=2)
    issued_at = models.DateTimeField(auto_now_add=True)


class FollowUp(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    visit = models.OneToOneField(Visit, on_delete=models.PROTECT, null=True, related_name="reminder_followup")
    due_date = models.DateField()
    reason = models.CharField(max_length=240, blank=True)
    outcome = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["assignee", "due_date"])]

class Enquiry(models.Model):
    class Source(models.TextChoices):
        PHONE = "phone", "Phone"
        WEBSITE = "website", "Website"
        WHATSAPP = "whatsapp", "WhatsApp"

    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, null=True, blank=True)
    appointment = models.OneToOneField(Visit, on_delete=models.PROTECT, null=True, blank=True)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    source = models.CharField(max_length=12, choices=Source.choices)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    due_date = models.DateField()
    notes = models.TextField(max_length=2000, blank=True)
    outcome = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["facility", "due_date"])]


class WorkflowRule(models.Model):
    class Trigger(models.TextChoices):
        CONFIRMATION = "confirmation", "Booking confirmation"
        REMINDER = "reminder", "Appointment reminder"
        NO_SHOW = "no_show", "No-show follow-up"
        DISCHARGE = "discharge", "Discharge follow-up"
        POST_VISIT = "post_visit", "Post-visit follow-up"

    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    trigger = models.CharField(max_length=16, choices=Trigger.choices)
    enabled = models.BooleanField(default=False)
    offset_minutes = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "trigger"], name="one_workflow_rule_per_trigger")]


class WorkflowTask(models.Model):
    rule = models.ForeignKey(WorkflowRule, on_delete=models.PROTECT)
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT)
    due_at = models.DateTimeField()
    cancelled = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["rule", "visit"], name="one_workflow_task_per_trigger")]


class EncounterInvoice(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT)
    admission = models.OneToOneField("Admission", on_delete=models.PROTECT, null=True, blank=True)
    items = models.JSONField(default=list)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["visit"], condition=models.Q(admission__isnull=True),
                                                name="single_opd_encounter_invoice")]


class InvoiceTransaction(models.Model):
    class Kind(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        PAYMENT = "payment", "Payment"
        REFUND = "refund", "Refund"

    invoice = models.ForeignKey(EncounterInvoice, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=100, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["invoice", "request_id"], name="unique_invoice_transaction_request")]


class PatientConsent(models.Model):
    class Channel(models.TextChoices):
        CALL = "call", "Phone call"
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Purpose(models.TextChoices):
        CARE = "care", "Care coordination"
        CAMPAIGN = "campaign", "Campaign"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    channel = models.CharField(max_length=12, choices=Channel.choices)
    purpose = models.CharField(max_length=12, choices=Purpose.choices)
    allowed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["patient", "channel", "purpose"], name="one_channel_purpose_consent")]


class MessageTemplate(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    language = models.CharField(max_length=2, choices=[("en", "English"), ("hi", "Hindi")])
    body = models.TextField(max_length=1200)
    approved_at = models.DateTimeField(null=True, blank=True)


class Campaign(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    template = models.ForeignKey(MessageTemplate, on_delete=models.PROTECT)
    channel = models.CharField(max_length=12, choices=PatientConsent.Channel.choices)
    scheduled_at = models.DateTimeField()
    selected_patients = models.ManyToManyField(Patient, blank=True, related_name="+")
    executed_at = models.DateTimeField(null=True, blank=True)
    suppressed = models.PositiveIntegerField(default=0)


class Communication(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    channel = models.CharField(max_length=12, choices=PatientConsent.Channel.choices)
    purpose = models.CharField(max_length=12, choices=PatientConsent.Purpose.choices)
    body = models.TextField(max_length=1200)
    status = models.CharField(max_length=24)
    request_id = models.UUIDField()
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["patient", "request_id"], name="unique_communication_request"),
            models.UniqueConstraint(fields=["campaign", "patient"], condition=models.Q(campaign__isnull=False),
                                    name="no_duplicate_campaign_delivery"),
        ]


class ReferralContact(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    clinician_name = models.CharField(max_length=150, blank=True)
    facility_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)


class Referral(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    contact = models.ForeignKey(ReferralContact, on_delete=models.PROTECT)
    direction = models.CharField(max_length=8, choices=[("inbound", "Inbound"), ("outbound", "Outbound")])
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    next_action = models.CharField(max_length=240)
    appointment = models.ForeignKey(Visit, on_delete=models.PROTECT, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PatientFeedback(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.PROTECT)
    satisfaction = models.PositiveSmallIntegerField()
    recommendation = models.PositiveSmallIntegerField()
    complaint = models.CharField(max_length=1000, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    resolution = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)


class CareReview(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.PROTECT)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    risk = models.CharField(max_length=12, choices=[("routine", "Routine"), ("elevated", "Elevated"), ("high", "High")])
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)


class IntegrationRun(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    adapter = models.CharField(max_length=24)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    retry_of = models.OneToOneField("self", on_delete=models.PROTECT, null=True, blank=True)
    succeeded = models.BooleanField(default=False)
    detail = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)


class LabRequest(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, null=True)
    guest_facility = models.ForeignKey(Facility, on_delete=models.PROTECT, null=True)
    guest_name = models.CharField(max_length=150, blank=True)
    items = models.JSONField(default=list)
    mode = models.CharField(max_length=12)
    phone = models.CharField(max_length=30)
    address = models.CharField(max_length=300, blank=True)
    preferred = models.DateTimeField(null=True)
    prescription = models.BinaryField(null=True)
    mime = models.CharField(max_length=16, blank=True)
    status = models.CharField(max_length=16, default="pending", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
