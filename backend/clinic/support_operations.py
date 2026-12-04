from decimal import Decimal
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .inpatient import facility_lock
from .models import (
    Enquiry, GoodsReceipt, Incident, IncidentAttachment, InternationalCase, InternationalDeskSetting, PurchaseLimit,
    PurchaseRequest, RoleAssignment, Supplier, SupplierQuote, Supply, SupplyMovement, TravelDocument,
)
from .private_upload import download, evidence_bytes
from .shift_operations import staff_list, team
from .workflow import clean, conflict, event

Role = RoleAssignment.Role
BUYERS = {Role.ADMIN, Role.INVENTORY}
INTL_TEAM = {Role.ADMIN, Role.INTERNATIONAL}


class IncidentInput(serializers.Serializer):
    category = serializers.ChoiceField(choices=["near miss", "safety incident", "equipment incident", "other"])
    location = serializers.CharField(max_length=120)
    occurred_at = serializers.DateTimeField()
    description = serializers.CharField(max_length=3000)


class IncidentUpdate(serializers.Serializer):
    reviewer = serializers.IntegerField(min_value=1)
    corrective_action = serializers.CharField(max_length=1000, allow_blank=True)
    due_date = serializers.DateField()
    close = serializers.BooleanField(default=False)


class FileInput(serializers.Serializer):
    label = serializers.CharField(max_length=100)
    file = serializers.FileField()


def write_file(request, facility, prefix, cls, relation, subject, action):
    data = clean(FileInput, request.data)
    body, suffix, mime = evidence_bytes(data["file"])
    filename = default_storage.save(f"{prefix}/{uuid4().hex}.{suffix}", ContentFile(body))
    try:
        with transaction.atomic():
            row = cls.objects.create(**{relation: subject}, label=data["label"], file=filename, mime=mime)
            event(request, facility, action, row)
    except Exception:
        default_storage.delete(filename)
        raise
    return Response({"id": row.pk}, status=201)


def incident_scope(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    rows = Incident.objects.filter(facility=facility)
    if Role.QUALITY not in roles:
        rows = rows.filter(reporter=request.user)
    return facility, roles, rows


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def incidents(request, organization_id, facility_id):
    facility, roles, rows = incident_scope(request, organization_id, facility_id)
    if request.method == "POST":
        row = Incident.objects.create(facility=facility, reporter=request.user, **clean(IncidentInput, request.data))
        event(request, facility, "quality.incident_reported", row)
        return Response({"id": row.pk}, status=201)
    return Response({"reviewers": staff_list(team(facility, {Role.QUALITY})) if Role.QUALITY in roles else [],
        "may_review": Role.QUALITY in roles,
        "cases": [{"id": row.pk, "category": row.category, "location": row.location, "occurred_at": row.occurred_at,
                   "reporter": row.reporter.get_username(), "description": row.description, "due_date": row.due_date,
                   "reviewer": row.reviewer.get_username() if row.reviewer else None, "closed_at": row.closed_at,
                   "corrective_action": row.corrective_action,
                   "files": [{"id": file.pk, "label": file.label} for file in row.incidentattachment_set.all()]}
                  for row in rows.select_related("reporter", "reviewer").prefetch_related("incidentattachment_set")
                  .order_by("-pk")[:150]]})


@never_cache
@api_view(["POST"])
@transaction.atomic
def incident_review(request, organization_id, facility_id, case_id):
    facility, roles, rows = incident_scope(request, organization_id, facility_id)
    if Role.QUALITY not in roles:
        raise PermissionDenied()
    row = get_object_or_404(rows.select_for_update(), pk=case_id)
    if row.closed_at:
        return conflict("This incident is closed.")
    values = clean(IncidentUpdate, request.data)
    assignee = get_object_or_404(team(facility, {Role.QUALITY}).values("user_id").distinct(), user_id=values["reviewer"])
    if values["close"] and not values["corrective_action"]:
        raise ValidationError({"corrective_action": "Record corrective action before closing this case."})
    row.reviewer_id, row.due_date = assignee["user_id"], values["due_date"]
    row.corrective_action = values["corrective_action"]
    if values["close"]:
        row.closed_at = timezone.now()
    row.save(update_fields=["reviewer", "due_date", "corrective_action", "closed_at"])
    event(request, facility, "quality.incident_closed" if row.closed_at else "quality.incident_reviewed", row)
    return Response({"id": row.pk})


@never_cache
@api_view(["POST"])
def incident_upload(request, organization_id, facility_id, case_id):
    facility, _, rows = incident_scope(request, organization_id, facility_id)
    row = get_object_or_404(rows, pk=case_id)
    if row.closed_at:
        return conflict("This incident is closed.")
    return write_file(request, facility, "incidents", IncidentAttachment, "incident", row, "quality.attachment_uploaded")


@never_cache
@api_view(["GET"])
def incident_download(request, organization_id, facility_id, case_id, file_id):
    facility, _, rows = incident_scope(request, organization_id, facility_id)
    file = get_object_or_404(IncidentAttachment, incident__in=rows, incident_id=case_id, pk=file_id)
    response = download(file.file, file.mime)
    event(request, facility, "quality.attachment_accessed", file)
    return response


class SupplierInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    contact = serializers.CharField(max_length=160, allow_blank=True, default="")


class PurchaseInput(serializers.Serializer):
    supply = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    purpose = serializers.CharField(max_length=500)


class QuoteInput(serializers.Serializer):
    supplier = serializers.IntegerField(min_value=1)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    reference = serializers.CharField(max_length=100)


class ApproveInput(serializers.Serializer):
    quote = serializers.IntegerField(min_value=1)


class LimitInput(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))


class ReceiptInput(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    request_id = serializers.UUIDField()
    invoice_reference = serializers.CharField(max_length=100, allow_blank=True, default="")


def purchasing_scope(request, organization_id, facility_id):
    return facility_scope(request.user, organization_id, facility_id, allowed_roles=BUYERS)


@never_cache
@api_view(["POST"])
@transaction.atomic
def suppliers(request, organization_id, facility_id):
    facility, _ = purchasing_scope(request, organization_id, facility_id)
    values = clean(SupplierInput, request.data)
    row, created = Supplier.objects.get_or_create(facility=facility, name=values["name"],
                                                  defaults={"contact": values["contact"]})
    if created:
        event(request, facility, "purchase.supplier_added", row)
    return Response({"id": row.pk}, status=201 if created else 200)


@never_cache
@api_view(["POST"])
@transaction.atomic
def approval_limit(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    values = clean(LimitInput, request.data)
    facility_lock(facility)
    row, _ = PurchaseLimit.objects.update_or_create(facility=facility, defaults=values)
    event(request, facility, "purchase.approval_limit_updated", row)
    return Response({"id": row.pk})


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def purchases(request, organization_id, facility_id):
    facility, roles = purchasing_scope(request, organization_id, facility_id)
    if request.method == "POST":
        values = clean(PurchaseInput, request.data)
        supply = get_object_or_404(Supply, facility=facility, pk=values.pop("supply"))
        row = PurchaseRequest.objects.create(supply=supply, requester=request.user, **values)
        event(request, facility, "purchase.request_created", row)
        return Response({"id": row.pk}, status=201)
    rows = PurchaseRequest.objects.filter(supply__facility=facility).select_related("supply", "requester")
    limit = PurchaseLimit.objects.filter(facility=facility).first()
    result = []
    for row in rows.prefetch_related("supplierquote_set__supplier", "goodsreceipt_set__movement").order_by("-pk")[:150]:
        receipts = list(row.goodsreceipt_set.all())
        remaining = row.quantity - sum(entry.movement.quantity for entry in receipts)
        result.append({"id": row.pk, "supply": row.supply.name, "quantity": row.quantity, "remaining": remaining,
                       "purpose": row.purpose, "requester": row.requester.get_username(),
                       "order": f"PO-{row.pk:06}" if row.approved_at else None, "approved_quote": row.approved_quote_id,
                       "can_approve": Role.ADMIN in roles and request.user.pk != row.requester_id,
                       "quotes": [{"id": quote.pk, "supplier": quote.supplier.name, "unit_price": str(quote.unit_price),
                                   "reference": quote.reference} for quote in row.supplierquote_set.all()],
                       "receipts": [{"id": entry.pk, "quantity": entry.movement.quantity, "reference": entry.invoice_reference}
                                    for entry in receipts]})
    return Response({"may_configure": Role.ADMIN in roles, "approval_limit": str(limit.amount) if limit else None,
                     "suppliers": list(Supplier.objects.filter(facility=facility).order_by("name").values("id", "name", "contact")),
                     "supplies": list(Supply.objects.filter(facility=facility).order_by("name").values("id", "name")), "orders": result})


@never_cache
@api_view(["POST"])
@transaction.atomic
def quote(request, organization_id, facility_id, purchase_id):
    facility, _ = purchasing_scope(request, organization_id, facility_id)
    purchase = get_object_or_404(PurchaseRequest.objects.select_for_update(of=("self",)), supply__facility=facility, pk=purchase_id)
    if purchase.approved_at:
        return conflict("Quotes are locked once a purchase order is approved.")
    values = clean(QuoteInput, request.data)
    supplier = get_object_or_404(Supplier, facility=facility, pk=values.pop("supplier"))
    row = SupplierQuote.objects.create(purchase=purchase, supplier=supplier, **values)
    event(request, facility, "purchase.quote_recorded", row)
    return Response({"id": row.pk}, status=201)


@never_cache
@api_view(["POST"])
@transaction.atomic
def purchase_approve(request, organization_id, facility_id, purchase_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    facility_lock(facility)
    row = get_object_or_404(PurchaseRequest.objects.select_for_update(of=("self",)), supply__facility=facility, pk=purchase_id)
    if row.requester_id == request.user.pk:
        raise PermissionDenied("A different facility administrator must approve the request.")
    values = clean(ApproveInput, request.data)
    quote = get_object_or_404(SupplierQuote, purchase=row, pk=values["quote"])
    if row.approved_at:
        if row.approved_quote_id == quote.pk:
            return Response({"order": f"PO-{row.pk:06}"})
        return conflict("The purchase order was already approved.")
    limit = PurchaseLimit.objects.filter(facility=facility).first()
    if not limit or quote.unit_price * row.quantity > limit.amount:
        return conflict("Set an approval limit or select a quote within the facility limit.")
    row.approved_quote, row.approved_at, row.approved_by = quote, timezone.now(), request.user
    row.save(update_fields=["approved_quote", "approved_at", "approved_by"])
    event(request, facility, "purchase.order_approved", row)
    return Response({"order": f"PO-{row.pk:06}"})


@never_cache
@api_view(["POST"])
@transaction.atomic
def receipt(request, organization_id, facility_id, purchase_id):
    facility, _ = purchasing_scope(request, organization_id, facility_id)
    order = get_object_or_404(PurchaseRequest.objects.select_for_update(of=("self",)), supply__facility=facility, pk=purchase_id)
    if not order.approved_at:
        return conflict("Approve the order before recording a delivery.")
    values = clean(ReceiptInput, request.data)
    quantity = values["quantity"]
    previous = GoodsReceipt.objects.filter(purchase=order, request_id=values["request_id"]).select_related("movement").first()
    if previous:
        if previous.movement.quantity != quantity or previous.invoice_reference != values["invoice_reference"]:
            return conflict("The receipt request was already used with different details.")
        return Response({"id": previous.pk, "remaining_stock": previous.movement.remaining})
    received = GoodsReceipt.objects.filter(purchase=order).aggregate(total=Sum("movement__quantity", default=0))["total"]
    if received + quantity > order.quantity:
        return conflict("Delivery quantity exceeds the pending purchase quantity.")
    supply = Supply.objects.select_for_update().get(pk=order.supply_id)
    if supply.stock + quantity > 2_147_483_647:
        return conflict("Stock would exceed the supported quantity.")
    supply.stock += quantity
    supply.save(update_fields=["stock"])
    movement = SupplyMovement.objects.create(supply=supply, department=None, actor=request.user,
                                            request_id=uuid4(), quantity=quantity, remaining=supply.stock)
    row = GoodsReceipt.objects.create(purchase=order, movement=movement, request_id=values["request_id"],
                                      invoice_reference=values["invoice_reference"])
    event(request, facility, "inventory.received", movement)
    event(request, facility, "purchase.goods_received", row)
    return Response({"id": row.pk, "remaining_stock": movement.remaining}, status=201)


class DeskSetting(serializers.Serializer):
    enabled = serializers.BooleanField()


class InternationalInput(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=30, allow_blank=True, default="")
    source = serializers.ChoiceField(choices=Enquiry.Source.choices)
    due_date = serializers.DateField()
    coordinator = serializers.IntegerField(min_value=1)
    country = serializers.CharField(max_length=80)
    language = serializers.CharField(max_length=80)
    interpreter_needed = serializers.BooleanField(default=False)
    requested_appointment = serializers.CharField(max_length=240)
    next_action = serializers.CharField(max_length=240)


class InternationalUpdate(serializers.Serializer):
    coordinator = serializers.IntegerField(min_value=1)
    interpreter_needed = serializers.BooleanField()
    requested_appointment = serializers.CharField(max_length=240)
    next_action = serializers.CharField(max_length=240)


def desk_scope(request, organization_id, facility_id, *, require_enabled=True):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=INTL_TEAM)
    enabled = InternationalDeskSetting.objects.filter(facility=facility, enabled=True).exists()
    if require_enabled and not enabled:
        raise PermissionDenied("The international desk is disabled at this facility.")
    return facility, roles, enabled


@never_cache
@api_view(["POST"])
@transaction.atomic
def desk_settings(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    values = clean(DeskSetting, request.data)
    facility_lock(facility)
    row, _ = InternationalDeskSetting.objects.update_or_create(facility=facility, defaults=values)
    event(request, facility, "international.desk_setting_changed", row)
    return Response({"enabled": row.enabled})


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def international(request, organization_id, facility_id):
    facility, roles, enabled = desk_scope(request, organization_id, facility_id, require_enabled=False)
    staff = team(facility, INTL_TEAM)
    if request.method == "POST":
        if not enabled:
            raise PermissionDenied("Enable the international desk before using it.")
        values = clean(InternationalInput, request.data)
        coordinator = get_object_or_404(staff.values("user_id").distinct(), user_id=values.pop("coordinator"))
        enquiry_values = {key: values.pop(key) for key in ("name", "phone", "source", "due_date")}
        enquiry = Enquiry.objects.create(facility=facility, assignee_id=coordinator["user_id"], **enquiry_values)
        row = InternationalCase.objects.create(enquiry=enquiry, **values)
        event(request, facility, "enquiry.created", enquiry)
        event(request, facility, "international.case_created", row)
        return Response({"id": row.pk}, status=201)
    rows = InternationalCase.objects.filter(enquiry__facility=facility).select_related("enquiry__assignee")
    return Response({"enabled": enabled, "may_configure": Role.ADMIN in roles, "staff": staff_list(staff) if enabled else [],
        "cases": [{"id": row.pk, "enquiry": row.enquiry_id, "name": row.enquiry.name, "country": row.country,
                   "language": row.language, "interpreter_needed": row.interpreter_needed, "coordinator_id": row.enquiry.assignee_id,
                   "coordinator": row.enquiry.assignee.get_username(), "due_date": row.enquiry.due_date,
                   "requested_appointment": row.requested_appointment, "next_action": row.next_action,
                   "appointment": row.enquiry.appointment_id, "patient": row.enquiry.patient_id,
                   "closed": bool(row.enquiry.completed_at),
                   "documents": [{"id": file.pk, "label": file.label} for file in row.traveldocument_set.all()]}
                  for row in rows.prefetch_related("traveldocument_set").order_by("enquiry__due_date", "pk")[:150]] if enabled else []})


@never_cache
@api_view(["POST"])
@transaction.atomic
def international_update(request, organization_id, facility_id, case_id):
    facility, _, _ = desk_scope(request, organization_id, facility_id)
    row = get_object_or_404(InternationalCase.objects.select_for_update(of=("self",)), enquiry__facility=facility, pk=case_id)
    data = clean(InternationalUpdate, request.data)
    coordinator = get_object_or_404(team(facility, INTL_TEAM).values("user_id").distinct(),
                                     user_id=data.pop("coordinator"))
    Enquiry.objects.filter(pk=row.enquiry_id).update(assignee_id=coordinator["user_id"])
    for field, value in data.items():
        setattr(row, field, value)
    row.save(update_fields=list(data))
    event(request, facility, "international.case_updated", row)
    return Response({"id": row.pk})


@never_cache
@api_view(["POST"])
def travel_upload(request, organization_id, facility_id, case_id):
    facility, _, _ = desk_scope(request, organization_id, facility_id)
    row = get_object_or_404(InternationalCase, enquiry__facility=facility, pk=case_id)
    return write_file(request, facility, "international-travel", TravelDocument, "case", row,
                      "international.travel_document_uploaded")


@never_cache
@api_view(["GET"])
def travel_download(request, organization_id, facility_id, case_id, file_id):
    facility, _, _ = desk_scope(request, organization_id, facility_id)
    file = get_object_or_404(TravelDocument, case__enquiry__facility=facility, case_id=case_id, pk=file_id)
    response = download(file.file, file.mime)
    event(request, facility, "international.travel_document_accessed", file)
    return response
