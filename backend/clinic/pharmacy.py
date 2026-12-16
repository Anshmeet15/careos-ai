from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .access import facility_scope
from .models import Medicine, MedicineBatch, PharmacyMovement, Prescription, RoleAssignment, Visit
from .workflow import clean, conflict, event


class CatalogForm(serializers.Serializer):
    name = serializers.CharField(max_length=120)


class MovementForm(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    request_id = serializers.UUIDField()
    visit = serializers.IntegerField(min_value=1, required=False)

    prescription = serializers.IntegerField(min_value=1, required=False)
    batch = serializers.IntegerField(min_value=1, required=False)
    lot = serializers.CharField(max_length=80, required=False)
    expires_on = serializers.DateField(required=False)
    returned_from = serializers.IntegerField(min_value=1, required=False)
    restock = serializers.BooleanField(default=False)

    def validate(self, data):
        kinds = sum(key in data for key in ("visit", "prescription", "lot", "returned_from"))
        if (kinds > 1 or ("lot" in data) != ("expires_on" in data)
                or ("batch" in data) != ("prescription" in data)
                or (data["restock"] and "returned_from" not in data)):
            raise serializers.ValidationError("Choose one stock operation and provide its required batch details.")
        return data


def scope(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={RoleAssignment.Role.PHARMACY})
    return facility


def eligible_visits(facility):
    return Visit.objects.filter(patient__facility=facility, status=Visit.Status.COMPLETE,
                                note__signed_at__isnull=False)


def movement_data(movement):
    return {
        "id": movement.pk, "medicine_id": movement.medicine_id, "medicine": movement.medicine.name, "visit": movement.visit_id,
        "patient": movement.visit.patient.name if movement.visit_id else None,
        "batch": movement.batch_id, "prescription": movement.prescription_id, "returned_from": movement.returned_from_id,
        "restocked": movement.restocked, "quantity": movement.quantity, "remaining": movement.remaining, "created_at": movement.created_at,
    }


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def catalog(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    medicines = Medicine.objects.filter(facility=facility)
    if request.method == "POST":
        medicine, created = medicines.get_or_create(facility=facility, **clean(CatalogForm, request.data))
        if created:
            event(request, facility, "pharmacy.medicine_added", medicine)
        return Response({"id": medicine.pk, "name": medicine.name, "stock": medicine.stock},
                        status=201 if created else 200)
    return Response(list(medicines.order_by("name", "pk").values("id", "name", "stock")))


@never_cache
@api_view(["GET"])
def visits(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    return Response(list(eligible_visits(facility).order_by("-pk").values("id", "patient__name")[:100]))


@never_cache
@api_view(["GET"])
def history(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    movements = PharmacyMovement.objects.filter(medicine__facility=facility).select_related("medicine", "visit__patient")
    return Response([movement_data(row) for row in movements.order_by("-pk")[:50]])


@never_cache
@api_view(["POST"])
@transaction.atomic
def movement(request, organization_id, facility_id, medicine_id):
    facility = scope(request, organization_id, facility_id)
    medicine = get_object_or_404(Medicine.objects.select_for_update(), pk=medicine_id, facility=facility)
    data = clean(MovementForm, request.data)
    quantity = data["quantity"]
    visit = prescription = batch = original = None
    restock = data["restock"]
    existing = PharmacyMovement.objects.filter(medicine=medicine, request_id=data["request_id"]).select_related("batch").first()
    if existing:
        old_lot = existing.batch.lot if not existing.visit_id and existing.batch_id else None
        old_expiry = existing.batch.expires_on if old_lot else None
        if (existing.quantity != quantity or (not existing.returned_from_id and existing.prescription_id != data.get("prescription"))
                or existing.returned_from_id != data.get("returned_from") or existing.restocked != restock
                or (not existing.prescription_id and not existing.returned_from_id
                    and existing.visit_id != data.get("visit"))
                or (data.get("batch") and existing.batch_id != data["batch"])
                or old_lot != data.get("lot") or old_expiry != data.get("expires_on")):
            return conflict("This request already recorded a different stock movement.")
        return Response(movement_data(existing))

    if "returned_from" in data:
        original = get_object_or_404(PharmacyMovement, pk=data["returned_from"], medicine=medicine,
                                     visit__isnull=False, returned_from__isnull=True)
        returned = original.pharmacymovement_set.aggregate(total=Sum("quantity"))["total"] or 0
        if returned + quantity > original.quantity:
            return conflict("Return quantity exceeds what was dispensed.")
        visit, prescription, batch = original.visit, original.prescription, original.batch
        if restock and batch and batch.expires_on < timezone.localdate():
            return conflict("Expired stock cannot be returned to available inventory.")
        change = quantity if restock else 0
    elif "prescription" in data:
        prescription = get_object_or_404(Prescription.objects.select_related("visit__patient"),
                                          pk=data["prescription"], medicine=medicine,
                                          visit__in=eligible_visits(facility))
        batch = get_object_or_404(MedicineBatch, pk=data["batch"], medicine=medicine)
        dispensed = PharmacyMovement.objects.filter(prescription=prescription, returned_from__isnull=True).aggregate(
            total=Sum("quantity"))["total"] or 0
        if dispensed + quantity > prescription.quantity:
            return conflict("Quantity exceeds the prescription.")
        if batch.expires_on < timezone.localdate() or batch.stock < quantity:
            return conflict("Select an unexpired batch with sufficient stock.")
        visit = prescription.visit
        change = -quantity
    elif "visit" in data:
        visit = get_object_or_404(eligible_visits(facility).select_related("patient"), pk=data["visit"])
        tracked = MedicineBatch.objects.filter(medicine=medicine).aggregate(total=Sum("stock"))["total"] or 0
        if medicine.stock - tracked < quantity:
            return conflict("Insufficient unbatched stock. Use prescription dispensing for tracked batches.")
        change = -quantity
    else:
        if "lot" in data:
            if data["expires_on"] < timezone.localdate():
                return conflict("Expired stock cannot be received.")
            batch, _ = MedicineBatch.objects.get_or_create(
                medicine=medicine, lot=data["lot"], defaults={"expires_on": data["expires_on"]},
            )
            if batch.expires_on != data["expires_on"]:
                return conflict("This batch already has a different expiry date.")
        change = quantity
    if not 0 <= medicine.stock + change <= 2_147_483_647:
        return conflict("Stock would exceed the supported quantity.")
    medicine.stock += change
    medicine.save(update_fields=["stock"])
    if batch and change:
        batch.stock += change
        batch.save(update_fields=["stock"])
    record = PharmacyMovement.objects.create(medicine=medicine, visit=visit, actor=request.user,
                                              batch=batch, prescription=prescription, returned_from=original,
                                              restocked=restock, quantity=quantity, remaining=medicine.stock,
                                              request_id=data["request_id"])
    action = "pharmacy.returned" if original else "pharmacy.dispensed" if visit else "pharmacy.stock_received"
    event(request, facility, action, record)
    return Response(movement_data(record), status=201)



class PrescriptionForm(serializers.Serializer):
    visit = serializers.IntegerField(min_value=1)
    medicine = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    instructions = serializers.CharField(max_length=500)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def prescriptions(request, organization_id, facility_id):
    role = RoleAssignment.Role
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={role.DOCTOR, role.PHARMACY})
    rows = Prescription.objects.filter(visit__patient__facility=facility).select_related("visit__patient", "medicine")
    if request.method == "POST":
        if role.DOCTOR not in roles:
            raise PermissionDenied()
        data = clean(PrescriptionForm, request.data)
        visit = get_object_or_404(Visit.objects.select_for_update(), pk=data["visit"], doctor=request.user,
                                  patient__facility=facility, status=Visit.Status.CONSULTATION)
        medicine = get_object_or_404(Medicine, pk=data["medicine"], facility=facility)
        record, created = Prescription.objects.get_or_create(
            visit=visit, medicine=medicine, defaults={"author": request.user, "quantity": data["quantity"],
                                                     "instructions": data["instructions"]},
        )
        if created:
            event(request, facility, "pharmacy.prescription_created", record)
        elif (record.quantity, record.instructions) != (data["quantity"], data["instructions"]):
            return conflict("This medicine is already prescribed on the visit.")
    if role.PHARMACY not in roles:
        rows = rows.filter(visit__doctor=request.user)
    elif role.DOCTOR in roles and "visit" in request.query_params:
        rows = rows.filter(Q(visit__doctor=request.user) | Q(visit__note__signed_at__isnull=False))
    else:
        rows = rows.filter(visit__note__signed_at__isnull=False)
    if "visit" in request.query_params:
        rows = rows.filter(visit_id=serializers.IntegerField(min_value=1).run_validation(request.query_params["visit"]))
    return Response(list(rows.order_by("-pk").values("id", "visit_id", "visit__patient__name", "medicine_id", "medicine__name",
                                                      "quantity", "instructions")[:100]))


class PrescriptionDraftChange(serializers.Serializer):
    action = serializers.ChoiceField(["update", "remove"])
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000, required=False)
    instructions = serializers.CharField(max_length=500, required=False)


@never_cache
@api_view(["POST"])
@transaction.atomic
def prescription_draft(request, organization_id, facility_id, visit_id, prescription_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={RoleAssignment.Role.DOCTOR})
    visit = get_object_or_404(Visit.objects.select_for_update(), pk=visit_id, patient__facility=facility,
                              doctor=request.user)
    if visit.status != Visit.Status.CONSULTATION or getattr(getattr(visit, "note", None), "signed_at", None):
        return conflict("Only draft prescriptions can be changed.")
    item = get_object_or_404(Prescription, pk=prescription_id, visit=visit)
    data = clean(PrescriptionDraftChange, request.data)
    if data["action"] == "remove":
        event(request, facility, "pharmacy.prescription_draft_removed", item)
        item.delete()
    else:
        if "quantity" not in data or "instructions" not in data:
            return conflict("Enter the quantity and dosage instructions.")
        item.quantity, item.instructions = data["quantity"], data["instructions"]
        item.save(update_fields=["quantity", "instructions"])
        event(request, facility, "pharmacy.prescription_draft_updated", item)
    return Response({"saved": True})


@never_cache
@api_view(["GET"])
def medicine_stock(request, organization_id, facility_id):
    role = RoleAssignment.Role
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={role.ADMIN, role.INVENTORY, role.PHARMACY, role.DOCTOR})
    medicines = Medicine.objects.filter(facility=facility).order_by("name", "pk")
    batches = MedicineBatch.objects.filter(medicine__facility=facility).order_by("expires_on", "pk")
    return Response({"medicines": list(medicines.values("id", "name", "stock")),
                     "batches": list(batches.values("id", "medicine_id", "lot", "expires_on", "stock"))})
