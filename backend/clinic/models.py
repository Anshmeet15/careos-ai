import uuid

from django.conf import settings
from django.db import models


class Organization(models.Model):
    name = models.CharField(max_length=150, unique=True)

    def __str__(self):
        return self.name


class Facility(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="unique_org_facility")]

    def __str__(self):
        return f"{self.organization} / {self.name}"


class Department(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "name"], name="unique_facility_department")]

    def __str__(self):
        return f"{self.facility} / {self.name}"


class RoleAssignment(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Facility administrator"
        RECEPTION = "reception", "Reception"
        DOCTOR = "doctor", "Doctor"
        REVIEWER = "clinician_reviewer", "Clinician reviewer"
        BILLING = "billing", "Billing"
        LAB = "lab_tech", "Lab technician"
        PHARMACY = "pharmacy", "Pharmacy"
        INVENTORY = "inventory", "Inventory"
        INPATIENT = "inpatient", "Inpatient desk"
        INSURANCE = "insurance", "Insurance desk"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    role = models.CharField(max_length=24, choices=Role.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "facility", "role"], name="unique_facility_user_role"),
            models.CheckConstraint(condition=models.Q(role__in=[
                "admin", "reception", "doctor", "clinician_reviewer", "billing", "lab_tech", "pharmacy", "inventory", "inpatient", "insurance",
            ]), name="valid_facility_role"),
        ]

    def __str__(self):
        return f"{self.user} / {self.facility} / {self.get_role_display()}"


class AuditEvent(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=80)
    subject_id = models.PositiveBigIntegerField()
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["facility", "-created_at", "-id"])]


class Attachment(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        READY = "ready"
        FAILED = "failed"

    patient = models.ForeignKey("Patient", on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    original = models.FileField(max_length=140)
    mime = models.CharField(max_length=16)
    job_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.QUEUED)
    draft = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)


class LabOrder(models.Model):
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    request_id = models.UUIDField()
    ordered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    ordered_at = models.DateTimeField(auto_now_add=True)
    result = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=0)
    resulted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    resulted_at = models.DateTimeField(null=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    reviewed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["visit", "request_id"], name="unique_lab_visit_request")]


class Medicine(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "name"], name="unique_facility_medicine")]


class PharmacyMovement(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT)
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT, null=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    quantity = models.PositiveIntegerField()
    remaining = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["medicine", "request_id"], name="unique_medicine_movement_request"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="positive_pharmacy_quantity"),
        ]


class Supply(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=40)
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "name", "unit"], name="unique_facility_supply")]


class SupplyMovement(models.Model):
    supply = models.ForeignKey(Supply, on_delete=models.PROTECT)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, null=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    quantity = models.PositiveIntegerField()
    remaining = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["supply", "request_id"], name="unique_supply_movement_request"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="positive_supply_quantity"),
        ]


class Bed(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    ward = models.CharField(max_length=100)
    label = models.CharField(max_length=60)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "ward", "label"], name="unique_facility_bed")]


class Admission(models.Model):
    visit = models.OneToOneField("Visit", on_delete=models.PROTECT)
    patient = models.ForeignKey("Patient", on_delete=models.PROTECT)
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT)
    admitted_at = models.DateTimeField(auto_now_add=True)
    discharged_at = models.DateTimeField(null=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bed"], condition=models.Q(discharged_at__isnull=True),
                                    name="unique_active_bed_admission"),
            models.UniqueConstraint(fields=["patient"], condition=models.Q(discharged_at__isnull=True),
                                    name="unique_active_patient_admission"),
        ]


class Coverage(models.Model):
    patient = models.ForeignKey("Patient", on_delete=models.PROTECT)
    payer = models.CharField(max_length=120)
    member_number = models.CharField(max_length=80)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["patient", "payer", "member_number"], name="unique_patient_coverage")]


class InsuranceClaim(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        SUBMITTED = "submitted"
        APPROVED = "approved"
        DENIED = "denied"

    bill = models.OneToOneField("Bill", on_delete=models.PROTECT)
    coverage = models.ForeignKey(Coverage, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


# Register the workflow models with Django's app registry.
from .workflow_models import Bill, Note, Patient, Visit  # noqa: E402, F401
