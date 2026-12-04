from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import Admission, AdmissionPreauthorization, AuditEvent, Bill, Coverage, EncounterInvoice, InsuranceClaim, Patient, RoleAssignment
from .workflow import clean, conflict, event

Status = InsuranceClaim.Status


class SearchForm(serializers.Serializer):
    query = serializers.CharField(max_length=150)


class CoverageForm(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)
    payer = serializers.CharField(max_length=120)
    member_number = serializers.CharField(max_length=80)


class ClaimForm(serializers.Serializer):
    bill = serializers.IntegerField(min_value=1, required=False)
    invoice = serializers.IntegerField(min_value=1, required=False)
    coverage = serializers.IntegerField(min_value=1)


    def validate(self, data):
        if ("bill" in data) == ("invoice" in data):
            raise serializers.ValidationError("Choose one bill or invoice.")
        return data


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


def facility_claims(facility):
    return InsuranceClaim.objects.filter(coverage__patient__facility=facility).select_related(
        "bill__visit__patient", "invoice__visit__patient", "coverage", "document_owner",
    )


def present(row):
    source = row.bill or row.invoice
    number = f"B-{row.bill_id:06}" if row.bill_id else f"INV-{row.invoice_id:06}"
    return {
        "id": row.pk, "visit": source.visit_id, "patient": source.visit.patient.name,
        "admission": getattr(source.visit, "admission", None).pk if hasattr(source.visit, "admission") else None,
        "bill": number, "amount": str(source.total), "payer": row.coverage.payer,
        "status": row.status, "reference": row.reference, "updated_at": row.updated_at,
        "preauthorization": row.preauthorization, "preauth_reference": row.preauth_reference,
        "missing_documents": row.missing_documents, "document_owner": row.document_owner_id,
        "settlement_amount": str(row.settlement_amount) if row.settlement_amount is not None else None,
        "settlement_reference": row.settlement_reference,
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
    invoices = EncounterInvoice.objects.filter(visit__patient__facility=facility, insuranceclaim__isnull=True,
                                                issued_at__isnull=False).select_related("visit__patient").order_by("-pk")[:100]
    return Response([{"id": row.pk, "kind": kind, "visit": row.visit_id, "patient_id": row.visit.patient_id,
                      "patient": row.visit.patient.name, "amount": str(row.total)}
                     for kind, source in (("bill", rows), ("invoice", invoices)) for row in source])



@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def claims(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    rows = facility_claims(facility)
    if request.method == "GET":
        if request.query_params.get("status") == "pending":
            rows = rows.filter(status__in=[Status.DRAFT, Status.SUBMITTED])
        return Response([present(row) for row in rows.order_by("-pk")[:100]])
    data = clean(ClaimForm, request.data)
    if "bill" in data:
        source = get_object_or_404(insurance_bills(facility).select_for_update(of=("self",)), pk=data["bill"])
        key = {"bill": source}
    else:
        source = get_object_or_404(EncounterInvoice.objects.filter(
            visit__patient__facility=facility, issued_at__isnull=False,
        ).select_related("visit__patient").select_for_update(of=("self",)), pk=data["invoice"])
        key = {"invoice": source}
    policy = get_object_or_404(Coverage, pk=data["coverage"], patient_id=source.visit.patient_id)
    existing = rows.filter(**key).first()
    if existing:
        if existing.coverage_id != policy.pk:
            return conflict("This bill already has a claim with different coverage.")
        return Response(present(existing))
    row = InsuranceClaim.objects.create(coverage=policy, **key)
    event(request, facility, "insurance.claim_created", row)
    return Response(present(row), status=201)


@never_cache
@api_view(["POST"])
@transaction.atomic
def change(request, organization_id, facility_id, claim_id):
    facility = scope(request, organization_id, facility_id)
    rows = facility_claims(facility)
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


class TrackingForm(serializers.Serializer):
    preauthorization = serializers.ChoiceField(choices=InsuranceClaim.Preauthorization.choices, allow_blank=True)
    preauth_reference = serializers.CharField(max_length=100, allow_blank=True)
    missing_documents = serializers.CharField(max_length=500, allow_blank=True)
    document_owner = serializers.IntegerField(min_value=1, allow_null=True)

    def validate(self, data):
        if data["missing_documents"] and not data["document_owner"]:
            raise serializers.ValidationError({"document_owner": "Assign an owner for missing documents."})
        if data["preauthorization"] in {"requested", "approved", "denied"} and not data["preauth_reference"]:
            raise serializers.ValidationError({"preauth_reference": "Enter the external pre-authorization reference."})
        return data


class SettlementForm(serializers.Serializer):
    settlement_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    settlement_reference = serializers.CharField(max_length=100)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def tracking(request, organization_id, facility_id, claim_id):
    facility = scope(request, organization_id, facility_id)
    claim = get_object_or_404(facility_claims(facility).select_for_update(of=("self",)), pk=claim_id)
    staff = RoleAssignment.objects.filter(facility=facility, user__is_active=True).order_by("user__username")
    if request.method == "POST":
        values = clean(TrackingForm, request.data)
        owner = values.pop("document_owner")
        if owner and not staff.filter(user_id=owner).exists():
            raise serializers.ValidationError({"document_owner": "Choose active staff from this facility."})
        claim.document_owner_id = owner
        for field, value in values.items():
            setattr(claim, field, value)
        claim.save(update_fields=[*values, "document_owner", "updated_at"])
        event(request, facility, "insurance.tracking_updated", claim)
    return Response({"claim": present(claim),
                     "staff": list(staff.values("user_id", "user__username").distinct())})


@never_cache
@api_view(["POST"])
@transaction.atomic
def settlement(request, organization_id, facility_id, claim_id):
    facility = scope(request, organization_id, facility_id)
    claim = get_object_or_404(facility_claims(facility).select_for_update(of=("self",)), pk=claim_id)
    data = clean(SettlementForm, request.data)
    if claim.settlement_amount is not None:
        if (claim.settlement_amount, claim.settlement_reference) == (
            data["settlement_amount"], data["settlement_reference"],
        ):
            return Response(present(claim))
        return conflict("Settlement is already recorded.")
    if claim.status != Status.APPROVED or data["settlement_amount"] > (claim.bill or claim.invoice).total:
        return conflict("Record settlement only for an approved claim and within the billed total.")
    claim.settlement_amount = data["settlement_amount"]
    claim.settlement_reference = data["settlement_reference"]
    claim.save(update_fields=["settlement_amount", "settlement_reference", "updated_at"])
    event(request, facility, "insurance.settlement_recorded", claim)
    return Response(present(claim))


class PreauthorizationInput(serializers.Serializer):
    coverage = serializers.IntegerField(min_value=1)
    admission = serializers.IntegerField(min_value=1)
    status = serializers.ChoiceField(choices=InsuranceClaim.Preauthorization.choices)
    reference = serializers.CharField(max_length=100, allow_blank=True, default="")

    def validate(self, values):
        if values["status"] != InsuranceClaim.Preauthorization.PENDING and not values["reference"]:
            raise serializers.ValidationError({"reference": "Enter the external pre-authorization reference."})
        return values


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def preauthorizations(request, organization_id, facility_id, patient_id):
    facility = scope(request, organization_id, facility_id)
    patient = get_object_or_404(Patient, pk=patient_id, facility=facility)
    admissions = Admission.objects.filter(patient=patient, bed__facility=facility).select_related("bed")
    if request.method == "POST":
        values = clean(PreauthorizationInput, request.data)
        admission = get_object_or_404(admissions.select_for_update(of=("self",)), pk=values.pop("admission"))
        policy = get_object_or_404(Coverage, patient=patient, pk=values.pop("coverage"))
        row, _ = AdmissionPreauthorization.objects.update_or_create(admission=admission, coverage=policy, defaults=values)
        event(request, facility, "insurance.admission_preauthorization_updated", row)
    rows = AdmissionPreauthorization.objects.filter(admission__in=admissions).select_related("coverage")
    return Response({
        "admissions": list(admissions.order_by("-pk").values("id", "bed__ward", "discharged_at")[:100]),
        "records": [{"id": row.pk, "admission": row.admission_id, "payer": row.coverage.payer,
                     "status": row.get_status_display(), "reference": row.reference} for row in rows.order_by("-changed_at")[:100]],
    })
