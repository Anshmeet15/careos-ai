from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import Department, RoleAssignment, Supply, SupplyMovement
from .workflow import clean, conflict, event


class SupplyForm(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    unit = serializers.CharField(max_length=40)


class MovementForm(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=1_000_000)
    request_id = serializers.UUIDField()
    department = serializers.IntegerField(min_value=1, required=False)


def scope(request, organization_id, facility_id):
    role = RoleAssignment.Role
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={role.ADMIN, role.INVENTORY})
    return facility


def present(row):
    return {
        "id": row.pk, "name": row.supply.name, "unit": row.supply.unit, "quantity": row.quantity,
        "department": row.department.name if row.department_id else None,
        "remaining": row.remaining, "created_at": row.created_at,
    }


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def supplies(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    items = Supply.objects.filter(facility=facility)
    if request.method == "GET":
        return Response(list(items.order_by("name", "unit", "pk").values("id", "name", "unit", "stock")))
    supply, created = items.get_or_create(facility=facility, **clean(SupplyForm, request.data))
    if created:
        event(request, facility, "inventory.supply_added", supply)
    return Response({"id": supply.pk, "name": supply.name, "unit": supply.unit, "stock": supply.stock},
                    status=201 if created else 200)


@never_cache
@api_view(["GET"])
def history(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    rows = SupplyMovement.objects.filter(supply__facility=facility).select_related("supply", "department")
    return Response([present(row) for row in rows.order_by("-pk")[:50]])


@never_cache
@api_view(["POST"])
@transaction.atomic
def movement(request, organization_id, facility_id, supply_id):
    facility = scope(request, organization_id, facility_id)
    supply = get_object_or_404(Supply.objects.select_for_update(), pk=supply_id, facility=facility)
    data = clean(MovementForm, request.data)
    quantity = data["quantity"]
    destination = data.get("department")
    prior = SupplyMovement.objects.filter(supply=supply, request_id=data["request_id"]).first()
    if prior:
        if prior.department_id != destination or prior.quantity != quantity:
            return conflict("This request already recorded a different movement.")
        return Response(present(prior))
    department = None
    if destination is not None:
        department = get_object_or_404(Department, facility=facility, pk=destination)
        if supply.stock < quantity:
            return conflict("Insufficient stock. Refresh inventory before issuing supplies.")
        supply.stock -= quantity
    else:
        if supply.stock + quantity > 2_147_483_647:
            return conflict("Stock would exceed the supported quantity.")
        supply.stock += quantity
    supply.save(update_fields=["stock"])
    entry = SupplyMovement.objects.create(supply=supply, department=department, actor=request.user,
                                          request_id=data["request_id"], quantity=quantity, remaining=supply.stock)
    event(request, facility, "inventory.issued" if department else "inventory.received", entry)
    return Response(present(entry), status=201)
