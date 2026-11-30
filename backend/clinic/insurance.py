from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import AuditEvent, Bill, Coverage, InsuranceClaim, Patient, RoleAssignment
from .workflow import clean, conflict, event

Status = InsuranceClaim.Status


class SearchForm(serializers.Serializer):
    query = serializers.CharField(max_length=150)


class CoverageForm(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)
    payer = serializers.CharField(max_length=120)
    member_number = serializers.CharField(max_length=80)


class ClaimForm(serializers.Serializer):
    bill = serializers.IntegerField(min_value=1)
    coverage = serializers.IntegerField(min_value=1)


class PatientFilter(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)


class StatusForm(serializers.Serializer):
    status = serializers.ChoiceField(choices=[Status.SUBMITTED, Status.APPROVED, Status.DENIED])
    reference = serializers.CharField(max_length=100, required=False)


def scope(request, organization_id, facility_id):
    role = RoleAssignment.Role
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={role.ADMIN, role.INSURANCE})
    return facility


def insurance_bills(facility):
    return Bill.objects.filter(visit__patient__facility=facility).select_related("visit__patient")


def present(row):
    return {
        "id": row.pk, "visit": row.bill.visit_id, "patient": row.bill.visit.patient.name,
        "bill": f"B-{row.bill_id:06}", "amount": str(row.bill.total), "payer": row.coverage.payer,
        "status": row.status, "reference": row.reference, "updated_at": row.updated_at,
    }


@never_cache
@api_view(["POST"])
def patient_search(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    query = clean(SearchForm, request.data)["query"]
    match = Q(name__icontains=query)
    number = query.upper().removeprefix("P-")
    if number.isascii() and number.isdigit() and len(number) <= 18:
        match |= Q(pk=int(number))
    return Response(list(Patient.objects.filter(match, facility=facility).order_by("name", "pk").values("id", "name")[:30]))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def coverage(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    items = Coverage.objects.filter(patient__facility=facility)
    if request.method == "POST":
        data = clean(CoverageForm, request.data)
        patient = get_object_or_404(Patient, pk=data.pop("patient"), facility=facility)
        row, created = items.get_or_create(patient=patient, **data)
        if created:
            event(request, facility, "insurance.coverage_added", row)
        return Response({"id": row.pk}, status=201 if created else 200)
    if "patient" in request.query_params:
        items = items.filter(patient_id=clean(PatientFilter, request.query_params)["patient"])
    return Response(list(items.order_by("-pk").values("id", "patient_id", "patient__name", "payer", "member_number")[:100]))


@never_cache
@api_view(["GET"])
def bills(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    rows = insurance_bills(facility).filter(insuranceclaim__isnull=True).order_by("-pk")[:100]
    return Response([{"id": bill.pk, "visit": bill.visit_id, "patient_id": bill.visit.patient_id,
                      "patient": bill.visit.patient.name, "amount": str(bill.total)} for bill in rows])


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def claims(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    rows = InsuranceClaim.objects.filter(bill__visit__patient__facility=facility).select_related("bill__visit__patient", "coverage")
    if request.method == "GET":
        return Response([present(row) for row in rows.order_by("-pk")[:100]])
    data = clean(ClaimForm, request.data)
    bill = get_object_or_404(insurance_bills(facility).select_for_update(of=("self",)), pk=data["bill"])
    policy = get_object_or_404(Coverage, pk=data["coverage"], patient_id=bill.visit.patient_id)
    existing = rows.filter(bill=bill).first()
    if existing:
        if existing.coverage_id != policy.pk:
            return conflict("This bill already has a claim with different coverage.")
        return Response(present(existing))
    row = InsuranceClaim.objects.create(bill=bill, coverage=policy)
    event(request, facility, "insurance.claim_created", row)
    return Response(present(row), status=201)


@never_cache
@api_view(["POST"])
@transaction.atomic
def change(request, organization_id, facility_id, claim_id):
    facility = scope(request, organization_id, facility_id)
    rows = InsuranceClaim.objects.filter(bill__visit__patient__facility=facility).select_related("bill__visit__patient", "coverage")
    claim = get_object_or_404(rows.select_for_update(of=("self",)), pk=claim_id)
    data = clean(StatusForm, request.data)
    target = data["status"]
    reference = data.get("reference", claim.reference)
    if target == claim.status and reference == claim.reference:
        return Response(present(claim))
    valid = {Status.DRAFT: {Status.SUBMITTED}, Status.SUBMITTED: {Status.APPROVED, Status.DENIED}}
    if target not in valid.get(claim.status, set()):
        return conflict("This claim status change is not available.")
    if target == Status.SUBMITTED and not reference:
        raise serializers.ValidationError({"reference": "Enter the external submission reference."})
    if target != Status.SUBMITTED and reference != claim.reference:
        return conflict("Keep the original submission reference when recording a decision.")
    claim.status, claim.reference = target, reference
    claim.save(update_fields=["status", "reference", "updated_at"])
    AuditEvent.objects.create(facility=facility, actor=request.user, subject_id=claim.pk,
                              action=f"insurance.claim_{target}")
    return Response(present(claim))
