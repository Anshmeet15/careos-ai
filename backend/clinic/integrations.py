from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import IntegrationRun, RoleAssignment
from .workflow import clean, conflict, event

ADAPTERS = {
    "his": ("HIS / EHR", "CareOS for local encounters; upstream clinical records require an agreed ownership mapping."),
    "lab": ("Lab / radiology", "CareOS for local orders and releases; the lab owns results generated in its system."),
    "pharmacy": ("Pharmacy", "CareOS for local prescriptions and stock movements; external stock ownership requires agreement."),
    "billing": ("Billing", "CareOS for local invoices and receipts; external ledger ownership requires reconciliation."),
    "portal": ("External patient portal", "CareOS for local patient ownership and record release."),
}


class MockAdapter:
    def check(self, simulate_failure=False):
        if simulate_failure:
            return False, "Simulated vendor connection failure."
        return True, "Local adapter check passed. No vendor contacted and no records transferred."


class RunInput(serializers.Serializer):
    adapter = serializers.ChoiceField(choices=list(ADAPTERS))
    simulate_failure = serializers.BooleanField(default=False)
    retry_of = serializers.IntegerField(min_value=1, required=False)


def describe(row):
    return {"id": row.pk, "adapter": row.adapter, "succeeded": row.succeeded, "detail": row.detail,
            "actor": row.actor.get_username(), "at": row.created_at, "retry_of": row.retry_of_id,
            "retry_available": not row.succeeded and not hasattr(row, "integrationrun")}


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def adapters(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={RoleAssignment.Role.ADMIN})
    rows = IntegrationRun.objects.filter(facility=facility).select_related("actor", "integrationrun")
    if request.method == "POST":
        data = clean(RunInput, request.data)
        retry = None
        if "retry_of" in data:
            retry = get_object_or_404(rows.select_for_update(of=("self",)), pk=data["retry_of"], adapter=data["adapter"])
            if retry.succeeded:
                return conflict("Only a failed check can be retried.")
            previous_retry = rows.filter(retry_of=retry).first()
            if previous_retry:
                return Response(describe(previous_retry))
        succeeded, detail = MockAdapter().check(data["simulate_failure"])
        row = IntegrationRun.objects.create(facility=facility, actor=request.user, adapter=data["adapter"],
                                           succeeded=succeeded, detail=detail, retry_of=retry)
        event(request, facility, "integration.mock_check_recorded", row)
        return Response(describe(row), status=201)
    history = list(rows.order_by("-pk")[:100])
    latest = {}
    for row in history:
        latest.setdefault(row.adapter, row)
    return Response({"adapters": [
        {"id": key, "name": name, "ownership": ownership, "status": "Awaiting setup",
         "latest": describe(latest[key]) if key in latest else None}
        for key, (name, ownership) in ADAPTERS.items()
    ], "history": [describe(row) for row in history]})
