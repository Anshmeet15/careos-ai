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


class HospitalProfile(models.Model):
    facility = models.OneToOneField(Facility, on_delete=models.CASCADE, related_name="hospital_profile")
    name = models.CharField(max_length=150, blank=True)
    tagline = models.CharField(max_length=160, blank=True)
    description = models.TextField(blank=True, max_length=1200)
    specialties = models.CharField(max_length=400, blank=True)
    address = models.CharField(max_length=300, blank=True)
    reception_phone = models.CharField(max_length=40, blank=True)
    emergency_phone = models.CharField(max_length=40, blank=True)
    opd_hours = models.CharField(max_length=200, blank=True)
    logo = models.FileField(upload_to="branding/", blank=True)
    cover_photo = models.FileField(upload_to="branding/", blank=True)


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
        HOUSEKEEPING = "housekeeping", "Housekeeping"
        BIOMEDICAL = "biomedical", "Biomedical technician"
        THEATRE = "theatre", "Theatre coordinator"
        CONSENT = "consent", "Consent coordinator"
        TRANSPORT = "transport", "Patient transport"
        QUALITY = "quality", "Quality reviewer"
        INTERNATIONAL = "international", "International desk"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    role = models.CharField(max_length=24, choices=Role.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "facility", "role"], name="unique_facility_user_role"),
            models.CheckConstraint(condition=models.Q(role__in=[
                "admin", "reception", "doctor", "clinician_reviewer", "billing", "lab_tech", "pharmacy", "inventory", "inpatient", "insurance", "housekeeping", "biomedical", "theatre", "consent", "transport", "quality", "international",
            ]), name="valid_facility_role"),
        ]

    def __str__(self):
        return f"{self.user} / {self.facility} / {self.get_role_display()}"


class PatientPortalAccount(models.Model):
    demo_otp = models.BooleanField(default=False)
    patient = models.OneToOneField("Patient", on_delete=models.PROTECT)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)


class DoctorProfile(models.Model):
    assignment = models.OneToOneField(RoleAssignment, on_delete=models.PROTECT)
    display_name = models.CharField(max_length=150, blank=True)
    specialty = models.CharField(max_length=150, blank=True)
    credentials = models.CharField(max_length=150, blank=True)
    bio = models.TextField(max_length=1000, blank=True)
    subspecialty = models.CharField(max_length=150, blank=True)
    experience_years = models.PositiveSmallIntegerField(null=True, blank=True)
    photo = models.FileField(upload_to="doctor-portraits/", max_length=140, blank=True)
    demo = models.BooleanField(default=False)
    public_directory = models.BooleanField(default=False)
    assistant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)


class ConsultationChat(models.Model):
    doctor = models.ForeignKey(RoleAssignment, on_delete=models.PROTECT)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    assistant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["doctor", "requester", "assistant"], name="one_chat_per_doctor_staff_pair",
        )]


class ConsultationMessage(models.Model):
    chat = models.ForeignKey(ConsultationChat, on_delete=models.PROTECT)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    text = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)


class ContactMessage(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    request_key = models.UUIDField()
    name = models.CharField(max_length=150)
    email = models.EmailField()
    message = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "request_key"], name="unique_facility_contact_request")]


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
    class Modality(models.TextChoices):
        LAB = "lab", "Laboratory"
        RADIOLOGY = "radiology", "Radiology"

    modality = models.CharField(max_length=12, choices=Modality.choices, default=Modality.LAB)
    collected_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    report_file = models.FileField(max_length=140, blank=True)
    report_mime = models.CharField(max_length=24, blank=True)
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


class MedicineBatch(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT)
    lot = models.CharField(max_length=80)
    expires_on = models.DateField()
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["medicine", "lot"], name="unique_medicine_batch")]


class Prescription(models.Model):
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT)
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    instructions = models.CharField(max_length=500)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["visit", "medicine"], name="one_medicine_per_prescription_visit")]


class PharmacyMovement(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT)
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT, null=True)
    batch = models.ForeignKey(MedicineBatch, on_delete=models.PROTECT, null=True, blank=True)
    prescription = models.ForeignKey(Prescription, on_delete=models.PROTECT, null=True, blank=True)
    returned_from = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    restocked = models.BooleanField(default=False)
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
    room = models.CharField(max_length=60, blank=True)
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


class DischargeTask(models.Model):
    class Task(models.TextChoices):
        SUMMARY = "summary", "Discharge summary readiness"
        PHARMACY = "pharmacy", "Pharmacy clearance"
        BILLING = "billing", "Final billing or insurance"
        FOLLOW_UP = "follow_up", "Follow-up booking"

    admission = models.ForeignKey(Admission, on_delete=models.PROTECT)
    task = models.CharField(max_length=12, choices=Task.choices)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    completed_at = models.DateTimeField(null=True, blank=True)
    detail = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["admission", "task"], name="one_discharge_task_per_kind")]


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

    bill = models.OneToOneField("Bill", on_delete=models.PROTECT, null=True, blank=True)
    invoice = models.OneToOneField("EncounterInvoice", on_delete=models.PROTECT, null=True, blank=True)
    coverage = models.ForeignKey(Coverage, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Preauthorization(models.TextChoices):
        PENDING = "pending", "Pending"
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        DENIED = "denied", "Denied"

    preauthorization = models.CharField(max_length=12, choices=Preauthorization.choices, blank=True)
    preauth_reference = models.CharField(max_length=100, blank=True)
    missing_documents = models.CharField(max_length=500, blank=True)
    document_owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    settlement_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    settlement_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=models.Q(bill__isnull=False, invoice__isnull=True) |
            models.Q(bill__isnull=True, invoice__isnull=False),
            name="insurance_claim_requires_one_bill_source",
        )]


class AdmissionPreauthorization(models.Model):
    coverage = models.ForeignKey(Coverage, on_delete=models.PROTECT)
    admission = models.ForeignKey(Admission, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=InsuranceClaim.Preauthorization.choices)
    reference = models.CharField(max_length=100, blank=True)
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["coverage", "admission"],
                                                name="one_preauthorization_per_policy_admission")]


# Register the workflow models with Django's app registry.
from .workflow_models import (  # noqa: E402, F401
    Bill, Campaign, CareReview, Communication, EncounterInvoice, Enquiry, LabRequest, FollowUp, IntegrationRun, InvoiceTransaction, MessageTemplate,
    Note, Patient, PatientConsent, PatientFeedback, Referral, ReferralContact, Visit, WorkflowRule, WorkflowTask,
)

from .smart_models import (  # noqa: E402, F401
    OPDSession, OPDToken, PatientNotification, ReleasedPrescription,
)

from .operations_models import (  # noqa: E402, F401
    BedTurnover, CheckInPass, ConsentRecord, ConsentTemplate, EquipmentAsset, EquipmentTicket, Handover,
    GoodsReceipt, Incident, IncidentAttachment, InternationalCase, InternationalDeskSetting, PurchaseLimit, PurchaseRequest,
    Supplier, SupplierQuote, TheatreBooking, TheatreRoom, TransportRequest, TravelDocument,
)


class PortalAccess(models.Model):
    account = models.OneToOneField(PatientPortalAccount, on_delete=models.PROTECT)
    digest = models.CharField(max_length=128, blank=True)
    expires = models.DateTimeField(null=True)
    reminders = models.BooleanField(default=True)
    correction = models.BooleanField(default=False)
    whatsapp_phone = models.CharField(max_length=18, blank=True, default="")


class ClinicHours(models.Model):
    assignment = models.OneToOneField(RoleAssignment, on_delete=models.PROTECT)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    location = models.CharField(max_length=100)
    minutes = models.PositiveIntegerField()
    weekly = models.JSONField()
    exceptions = models.JSONField(default=dict)
    staff_only = models.BooleanField(default=False)


class PortalBooking(models.Model):
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT)
    key = models.UUIDField(unique=True)
    origin_visit = models.ForeignKey("Visit", null=True, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=20)
    scheduled_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class ChartEntry(models.Model):
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT)
    kind = models.CharField(max_length=24)
    title = models.CharField(max_length=150)
    day = models.DateField()
    status = models.CharField(max_length=24)
    instructions = models.TextField(blank=True)
    clinician = models.ForeignKey(RoleAssignment, null=True, on_delete=models.PROTECT)
    followup = models.ForeignKey("FollowUp", null=True, on_delete=models.PROTECT)
    published = models.BooleanField(default=False)
    theatre = models.OneToOneField(TheatreBooking, null=True, on_delete=models.PROTECT)
    regimen = models.JSONField(default=dict)
    archive = models.FileField(blank=True, max_length=160)
    checksum = models.CharField(max_length=64, blank=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["visit", "checksum"], condition=~models.Q(checksum=""),
                                               name="unique_visit_archive")]


class ChartRevision(models.Model):
    entry = models.ForeignKey(ChartEntry, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    snapshot = models.JSONField()


class ArchiveIntake(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    source = models.CharField(max_length=80)
    external_id = models.CharField(max_length=120)
    day = models.DateField()
    category = models.CharField(max_length=60)
    original = models.FileField(max_length=160)
    checksum = models.CharField(max_length=64)
    entry = models.ForeignKey(ChartEntry, null=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "source", "external_id"],
                                               name="archive_intake_identity")]


class PortalRequest(models.Model):
    enquiry = models.OneToOneField(Enquiry, on_delete=models.PROTECT)
    doctor = models.ForeignKey(RoleAssignment, null=True, on_delete=models.PROTECT)
    message = models.CharField(max_length=600)
    origin_visit = models.ForeignKey("Visit", null=True, on_delete=models.PROTECT, related_name="+")
    preferred_at = models.DateTimeField(null=True)
    request_key = models.UUIDField(null=True, unique=True)


class AmbulanceRequest(models.Model):
    class Status(models.TextChoices):
        RECEIVED = "received", "Request Received"
        PENDING = "pending", "Pending Confirmation"
        ASSIGNED = "assigned", "Ambulance Assigned"
        DISPATCHED = "dispatched", "Ambulance Dispatched"
        ARRIVED = "arrived", "Reached Pickup Location"
        PICKED_UP = "picked_up", "Patient Picked Up"
        UNAVAILABLE = "unavailable", "No Ambulance Available"

    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    reference = models.UUIDField(unique=True, editable=False)
    tracking_digest = models.CharField(max_length=64, unique=True, editable=False)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=16)
    alternate_phone = models.CharField(max_length=16, blank=True)
    address = models.CharField(max_length=300)
    locality = models.CharField(max_length=150)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    emergency_type = models.CharField(max_length=32)
    notes = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECEIVED)
    vehicle = models.CharField(max_length=24, blank=True)
    driver = models.CharField(max_length=120, blank=True)
    driver_phone = models.CharField(max_length=16, blank=True)
    history = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["facility", "-created_at"])]


# Keep the models introduced by the patient automation migrations registered
# so Django's migration state and database cleanup include their tables.
from .smart_models import OPDSession, OPDToken, PatientNotification, ReleasedPrescription  # noqa: E402, F401
