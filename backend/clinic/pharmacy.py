from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import Medicine, PharmacyMovement, RoleAssignment, Visit
from .workflow import clean, conflict, event


class CatalogForm(serializers.Serializer):
    name = serializers.CharField(max_length=120)


class MovementForm(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    request_id = serializers.UUIDField()
    visit = serializers.IntegerField(min_value=1, required=False)


def scope(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={RoleAssignment.Role.PHARMACY})
    return facility


def eligible_visits(facility):
    return Visit.objects.filter(patient__facility=facility, status=Visit.Status.COMPLETE,
                                note__signed_at__isnull=False)


def movement_data(movement):
    return {
        "id": movement.pk, "medicine": movement.medicine.name, "visit": movement.visit_id,
        "patient": movement.visit.patient.name if movement.visit_id else None,
        "quantity": movement.quantity, "remaining": movement.remaining, "created_at": movement.created_at,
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
    visit_id = data.get("visit")
    quantity = data["quantity"]
    existing = PharmacyMovement.objects.filter(medicine=medicine, request_id=data["request_id"]).first()
    if existing:
        if existing.visit_id != visit_id or existing.quantity != quantity:
            return conflict("This request already recorded a different stock movement.")
        return Response(movement_data(existing))
    visit = None
    if visit_id is not None:
        visit = get_object_or_404(eligible_visits(facility).select_related("patient"), pk=visit_id)
        if medicine.stock < quantity:
            return conflict("Insufficient stock. Refresh the catalog before dispensing.")
        medicine.stock -= quantity
    else:
        if medicine.stock + quantity > 2_147_483_647:
            return conflict("Stock would exceed the supported quantity.")
        medicine.stock += quantity
    medicine.save(update_fields=["stock"])
    record = PharmacyMovement.objects.create(medicine=medicine, visit=visit, actor=request.user,
                                              quantity=quantity, remaining=medicine.stock,
                                              request_id=data["request_id"])
    action = "pharmacy.dispensed" if visit else "pharmacy.stock_received"
    event(request, facility, action, record)
    return Response(movement_data(record), status=201)
