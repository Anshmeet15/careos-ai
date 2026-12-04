from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .access import facility_scope
from .models import Admission, Bill, EncounterInvoice, InvoiceTransaction, RoleAssignment, Visit
from .workflow import BillForm, clean, conflict, event, visits_at

Role = RoleAssignment.Role
Kind = InvoiceTransaction.Kind


class AccountForm(serializers.Serializer):
    visit = serializers.IntegerField(min_value=1)
    admission = serializers.IntegerField(min_value=1, required=False)


class PaymentForm(serializers.Serializer):
    request_id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=Kind.choices)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    reference = serializers.CharField(max_length=100, allow_blank=True, default="")


def invoices_at(facility):
    return EncounterInvoice.objects.filter(visit__patient__facility=facility).select_related("visit__patient", "admission")


def present(row):
    entries = list(row.invoicetransaction_set.order_by("pk"))
    received = sum((entry.amount if entry.kind != Kind.REFUND else -entry.amount for entry in entries), Decimal(0))
    return {"id": row.pk, "number": f"INV-{row.pk:06}", "patient": row.visit.patient.name,
            "visit": row.visit_id, "admission": row.admission_id, "items": row.items,
            "total": str(row.total), "issued_at": row.issued_at, "received": str(received),
            "balance": str(max(row.total - received, Decimal(0))),
            "credit": str(max(received - row.total, Decimal(0))),
            "transactions": [{"id": entry.pk, "kind": entry.kind, "amount": str(entry.amount),
                              "receipt": f"{'RF' if entry.kind == Kind.REFUND else 'RC'}-{entry.pk:06}",
                              "reference": entry.reference, "created_at": entry.created_at} for entry in entries]}


@never_cache
@api_view(["GET"])
def encounters(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.BILLING})
    rows = visits_at(facility).filter(Q(note__signed_at__isnull=False) | Q(admission__isnull=False))
    return Response(list(rows.order_by("-pk").values("id", "patient__name", "admission__id")[:150]))


@never_cache
@api_view(["POST"])
@transaction.atomic
def open_account(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.BILLING})
    values = clean(AccountForm, request.data)
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=values["visit"])
    admission = None
    if "admission" in values:
        admission = get_object_or_404(Admission, pk=values["admission"], visit=visit, patient=visit.patient,
                                      bed__facility=facility)
    else:
        if Bill.objects.filter(visit=visit).exists():
            return conflict("This visit already has a cash bill and receipt.")
        if visit.status != Visit.Status.COMPLETE or not getattr(getattr(visit, "note", None), "signed_at", None):
            return conflict("The clinician must sign the encounter before invoicing.")
    invoice, created = EncounterInvoice.objects.get_or_create(visit=visit, admission=admission)
    if created:
        event(request, facility, "invoice.opened", invoice)
    return Response(present(invoice), status=201 if created else 200)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def invoice_detail(request, organization_id, facility_id, invoice_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.BILLING})
    invoice = get_object_or_404(invoices_at(facility).select_for_update(of=("self",)), pk=invoice_id)
    if request.method == "GET":
        return Response(present(invoice))
    items = clean(BillForm, request.data)["items"]
    normalized = [{"description": item["description"], "amount": str(item["amount"])} for item in items]
    if invoice.issued_at:
        return Response(present(invoice)) if invoice.items == normalized else conflict("This invoice was already issued.")
    invoice.items = normalized
    invoice.total = sum(item["amount"] for item in items)
    invoice.issued_at = timezone.now()
    invoice.save(update_fields=["items", "total", "issued_at"])
    event(request, facility, "invoice.issued", invoice)
    return Response(present(invoice))


@never_cache
@api_view(["POST"])
@transaction.atomic
def payment(request, organization_id, facility_id, invoice_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.BILLING})
    invoice = get_object_or_404(invoices_at(facility).select_for_update(of=("self",)), pk=invoice_id)
    values = clean(PaymentForm, request.data)
    kind = values["kind"]
    if kind == Kind.REFUND and Role.ADMIN not in roles:
        raise PermissionDenied("Refunds require billing and facility administrator roles.")
    existing = invoice.invoicetransaction_set.filter(request_id=values["request_id"]).first()
    if existing:
        if (existing.kind, existing.amount, existing.reference) != (kind, values["amount"], values["reference"]):
            return conflict("This transaction request was already used with different details.")
        return Response(present(invoice))
    state = present(invoice)
    if kind == Kind.PAYMENT and (not invoice.issued_at or values["amount"] > Decimal(state["balance"])):
        return conflict("Issue the invoice first and record a payment within the outstanding balance.")
    if kind == Kind.REFUND and (not values["reference"] or values["amount"] > Decimal(state["received"])):
        return conflict("Enter a refund reason and an amount within the net receipts.")
    entry = InvoiceTransaction.objects.create(invoice=invoice, actor=request.user, **values)
    event(request, facility, f"invoice.{kind}_recorded", entry)
    return Response(present(invoice), status=201)
