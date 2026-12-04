from django.conf import settings
from django.db import models


class CheckInPass(models.Model):
    visit = models.OneToOneField("Visit", on_delete=models.PROTECT)
    reference = models.CharField(max_length=32, unique=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)


class Handover(models.Model):
    class Shift(models.TextChoices):
        DAY = "day", "Day"
        EVENING = "evening", "Evening"
        NIGHT = "night", "Night"

    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    department = models.ForeignKey("Department", on_delete=models.PROTECT)
    ward = models.CharField(max_length=100, blank=True)
    shift = models.CharField(max_length=12, choices=Shift.choices)
    shift_date = models.DateField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=150)
    notes = models.TextField(max_length=1000, blank=True)
    due_at = models.DateTimeField()
    acknowledged_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                         null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class BedTurnover(models.Model):
    class Status(models.TextChoices):
        AWAITING = "awaiting", "Awaiting cleaning"
        CLEANING = "cleaning", "Cleaning"
        READY = "ready", "Ready for admission"

    bed = models.ForeignKey("Bed", on_delete=models.PROTECT)
    admission = models.OneToOneField("Admission", on_delete=models.PROTECT)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.AWAITING)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                   null=True, blank=True)
    finished_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                    null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["bed"], condition=~models.Q(status="ready"),
                                                name="one_open_turnover_per_bed")]


class EquipmentAsset(models.Model):
    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    department = models.ForeignKey("Department", on_delete=models.PROTECT)
    asset_id = models.CharField(max_length=60)
    name = models.CharField(max_length=120)
    location = models.CharField(max_length=120)
    service_due = models.DateField()
    operational = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "asset_id"], name="unique_facility_equipment_asset")]


class EquipmentTicket(models.Model):
    asset = models.ForeignKey(EquipmentAsset, on_delete=models.PROTECT)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    technician = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                   null=True, blank=True)
    description = models.CharField(max_length=1000)
    maintenance_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    resolution = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class TheatreRoom(models.Model):
    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "name"], name="unique_facility_theatre_room")]


class TheatreBooking(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        CANCELLED = "cancelled", "Cancelled"
        POSTPONED = "postponed", "Postponed"

    theatre = models.ForeignKey(TheatreRoom, on_delete=models.PROTECT)
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT)
    admission = models.ForeignKey("Admission", on_delete=models.PROTECT, null=True, blank=True)
    surgeon = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    anaesthetist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    equipment = models.ManyToManyField(EquipmentAsset, blank=True)
    procedure = models.CharField(max_length=150)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    preop_ready = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.BOOKED)
    reason = models.CharField(max_length=500, blank=True)


class ConsentTemplate(models.Model):
    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    title = models.CharField(max_length=120)
    language = models.CharField(max_length=30)
    version = models.PositiveIntegerField()
    body = models.TextField(max_length=8000)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "title", "language", "version"],
                                                name="unique_consent_language_version")]


class ConsentRecord(models.Model):
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT)
    procedure = models.ForeignKey(TheatreBooking, on_delete=models.PROTECT, null=True, blank=True)
    template = models.ForeignKey(ConsentTemplate, on_delete=models.PROTECT)
    signer = models.CharField(max_length=150)
    relationship = models.CharField(max_length=80, blank=True)
    evidence = models.FileField(max_length=140)
    mime = models.CharField(max_length=24)
    signed_at = models.DateTimeField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                     null=True, blank=True)
    withdrawal_reason = models.CharField(max_length=500, blank=True)


class TransportRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        ASSIGNED = "assigned", "Assigned"
        PICKED_UP = "picked_up", "Picked up"
        ARRIVED = "arrived", "Arrived"
        CANCELLED = "cancelled", "Cancelled"

    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    department = models.ForeignKey("Department", on_delete=models.PROTECT)
    visit = models.ForeignKey("Visit", on_delete=models.PROTECT, null=True, blank=True)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                 null=True, blank=True)
    mode = models.CharField(max_length=12, choices=[("porter", "Porter"), ("wheelchair", "Wheelchair"), ("stretcher", "Stretcher")])
    pickup = models.CharField(max_length=120)
    destination = models.CharField(max_length=120)
    requested_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.REQUESTED)
    cancellation_reason = models.CharField(max_length=240, blank=True)


class Incident(models.Model):
    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                 null=True, blank=True)
    category = models.CharField(max_length=40)
    location = models.CharField(max_length=120)
    occurred_at = models.DateTimeField()
    description = models.TextField(max_length=3000)
    corrective_action = models.TextField(max_length=1000, blank=True)
    due_date = models.DateField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class IncidentAttachment(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT)
    label = models.CharField(max_length=100)
    file = models.FileField(max_length=140)
    mime = models.CharField(max_length=24)


class Supplier(models.Model):
    facility = models.ForeignKey("Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    contact = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["facility", "name"], name="unique_facility_supplier")]


class PurchaseRequest(models.Model):
    supply = models.ForeignKey("Supply", on_delete=models.PROTECT)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                    null=True, blank=True)
    quantity = models.PositiveIntegerField()
    purpose = models.CharField(max_length=500)
    approved_quote = models.OneToOneField("SupplierQuote", on_delete=models.PROTECT, null=True, blank=True,
                                          related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)


class SupplierQuote(models.Model):
    purchase = models.ForeignKey(PurchaseRequest, on_delete=models.PROTECT)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=100)


class PurchaseLimit(models.Model):
    facility = models.OneToOneField("Facility", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=14, decimal_places=2)


class GoodsReceipt(models.Model):
    purchase = models.ForeignKey(PurchaseRequest, on_delete=models.PROTECT)
    movement = models.OneToOneField("SupplyMovement", on_delete=models.PROTECT)
    request_id = models.UUIDField()
    invoice_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["purchase", "request_id"], name="unique_purchase_receipt_request")]


class InternationalDeskSetting(models.Model):
    facility = models.OneToOneField("Facility", on_delete=models.PROTECT)
    enabled = models.BooleanField(default=False)


class InternationalCase(models.Model):
    enquiry = models.OneToOneField("Enquiry", on_delete=models.PROTECT)
    country = models.CharField(max_length=80)
    language = models.CharField(max_length=80)
    interpreter_needed = models.BooleanField(default=False)
    requested_appointment = models.CharField(max_length=240)
    next_action = models.CharField(max_length=240)


class TravelDocument(models.Model):
    case = models.ForeignKey(InternationalCase, on_delete=models.PROTECT)
    label = models.CharField(max_length=100)
    file = models.FileField(max_length=140)
    mime = models.CharField(max_length=24)
