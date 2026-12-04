import csv
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Avg, Count, F, OuterRef, Q, Subquery, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import (
    Admission, AuditEvent, Bed, BedTurnover, Bill, Campaign, Communication, Department, EncounterInvoice, InsuranceClaim,
    InvoiceTransaction, LabOrder, Medicine, PatientFeedback, PharmacyMovement, Referral, RoleAssignment,
    Supply, SupplyMovement, Visit,
)
from .workflow import clean

IST = ZoneInfo("Asia/Kolkata")


class DateRange(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()
    department = serializers.IntegerField(min_value=1, required=False)

    def validate(self, data):
        if data["start"] > data["end"]:
            raise serializers.ValidationError({"end": "End date must be on or after start date."})
        if data["end"].year >= 9999:
            raise serializers.ValidationError({"end": "Enter an end date before year 9999."})
        return data


def stock_summary(rows):
    return rows.aggregate(items=Count("pk"), out_of_stock=Count("pk", filter=Q(stock=0)))


@never_cache
@api_view(["GET"])
def summary(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={RoleAssignment.Role.ADMIN})
    today = timezone.localdate(timezone=IST)
    inputs = {"start": request.query_params.get("start", today.replace(day=1)),
              "end": request.query_params.get("end", today)}
    if "department" in request.query_params:
        inputs["department"] = request.query_params["department"]
    dates = clean(DateRange, inputs)
    if "department" in dates:
        get_object_or_404(Department, pk=dates["department"], facility=facility)
    start = datetime.combine(dates["start"], time.min, IST)
    end = datetime.combine(dates["end"] + timedelta(days=1), time.min, IST)

    def within(field):
        return {f"{field}__gte": start, f"{field}__lt": end}

    visit_scope = Visit.objects.filter(patient__facility=facility)
    if "department" in dates:
        visit_scope = visit_scope.filter(department_id=dates["department"])
    visits = visit_scope.filter(**within("scheduled_at")).aggregate(
        total=Count("pk"), cancelled=Count("pk", filter=Q(status=Visit.Status.CANCELLED)),
        completed=Count("pk", filter=Q(status=Visit.Status.COMPLETE)),
    )
    bills = Bill.objects.filter(visit__in=visit_scope, **within("issued_at")).aggregate(
        issued=Count("pk"), total=Sum("total", default=Decimal("0.00")),
    )
    bills["total"] = str(bills["total"].quantize(Decimal("0.01")))
    lab = LabOrder.objects.filter(visit__in=visit_scope, **within("ordered_at")).aggregate(
        ordered=Count("pk"), reviewed=Count("pk", filter=Q(reviewed_at__isnull=False)),
    )
    medicines = Medicine.objects.filter(facility=facility)
    supplies = Supply.objects.filter(facility=facility)
    pharmacy = {
        **stock_summary(medicines),
        "dispenses": PharmacyMovement.objects.filter(medicine__facility=facility, visit__in=visit_scope,
                                                      returned_from__isnull=True, **within("created_at")).count(),
    }
    issues = SupplyMovement.objects.filter(supply__facility=facility, department__isnull=False, **within("created_at"))
    if "department" in dates:
        issues = issues.filter(department_id=dates["department"])
    inventory = {
        **stock_summary(supplies),
        "issues": issues.count(),
    }
    admissions = Admission.objects.filter(visit__in=visit_scope)
    total_beds = Bed.objects.filter(facility=facility).count()
    occupied = Admission.objects.filter(bed__facility=facility, discharged_at__isnull=True).count()
    cleaning = BedTurnover.objects.filter(bed__facility=facility).exclude(status=BedTurnover.Status.READY).count()
    beds = {"total": total_beds, "occupied": occupied, "available": total_beds - occupied - cleaning,
            "admitted": admissions.filter(**within("admitted_at")).count(),
            "discharged": admissions.filter(**within("discharged_at")).count()}
    claim_scope = InsuranceClaim.objects.filter(
        coverage__patient__facility=facility,
    ).filter(Q(bill__visit__in=visit_scope) | Q(invoice__visit__in=visit_scope))
    claims = claim_scope.filter(**within("created_at")).aggregate(
        total=Count("pk"), approved=Count("pk", filter=Q(status=InsuranceClaim.Status.APPROVED)),
        denied=Count("pk", filter=Q(status=InsuranceClaim.Status.DENIED)),
    )
    encounter_started = AuditEvent.objects.filter(
        facility=facility, action="encounter.started", subject_id=OuterRef("pk"),
    ).order_by("created_at").values("created_at")[:1]
    waiting = visit_scope.filter(**within("checked_in_at")).annotate(
        started_at=Subquery(encounter_started),
    ).filter(started_at__gte=F("checked_in_at")).aggregate(
        average=Avg(F("started_at") - F("checked_in_at")), sample=Count("pk"),
    )
    legacy_cash = Decimal(bills["total"])
    invoices = EncounterInvoice.objects.filter(visit__in=visit_scope)
    transaction_totals = InvoiceTransaction.objects.filter(
        invoice__in=invoices, **within("created_at"),
    ).aggregate(
        collected=Sum("amount", filter=~Q(kind=InvoiceTransaction.Kind.REFUND), default=Decimal(0)),
        refunded=Sum("amount", filter=Q(kind=InvoiceTransaction.Kind.REFUND), default=Decimal(0)),
    )
    balances = invoices.filter(issued_at__isnull=False).annotate(
        collected=Sum("invoicetransaction__amount", filter=~Q(invoicetransaction__kind=InvoiceTransaction.Kind.REFUND),
                      default=Decimal(0)),
        refunded=Sum("invoicetransaction__amount", filter=Q(invoicetransaction__kind=InvoiceTransaction.Kind.REFUND),
                     default=Decimal(0)),
    ).annotate(due=F("total") - F("collected") + F("refunded"))
    outstanding = balances.filter(due__gt=0).aggregate(total=Sum("due", default=Decimal(0)))["total"]
    referrals = Referral.objects.filter(facility=facility, **within("created_at"))
    if "department" in dates:
        referrals = referrals.filter(appointment__in=visit_scope)
    referral_counts = referrals.aggregate(total=Count("pk"), completed=Count("pk", filter=Q(appointment__status=Visit.Status.COMPLETE)))
    feedback = PatientFeedback.objects.filter(visit__in=visit_scope, **within("created_at")).aggregate(
        total=Count("pk"), promoters=Count("pk", filter=Q(recommendation__gte=9)),
        detractors=Count("pk", filter=Q(recommendation__lte=6)), satisfaction=Avg("satisfaction"),
    )
    executions = Campaign.objects.filter(facility=facility, **within("executed_at"))
    metrics = {
        "no_shows": visit_scope.filter(status=Visit.Status.NO_SHOW, **within("scheduled_at")).count(),
        "opd_wait_minutes": round(waiting["average"].total_seconds() / 60, 1) if waiting["average"] is not None else None,
        "opd_wait_sample": waiting["sample"],
        "net_collections": f'{legacy_cash + transaction_totals["collected"] - transaction_totals["refunded"]:.2f}',
        "outstanding": f"{outstanding:.2f}",
        "invoices_issued": invoices.filter(**within("issued_at")).count(),
        "occupancy_percent": round(occupied * 100 / total_beds, 1) if total_beds else None,
        "pending_claims": claim_scope.filter(status__in=[InsuranceClaim.Status.DRAFT, InsuranceClaim.Status.SUBMITTED]).count(),
        "referrals": referral_counts["total"], "completed_referrals": referral_counts["completed"],
        "referral_conversion": round(referral_counts["completed"] * 100 / referral_counts["total"], 1) if referral_counts["total"] else None,
        "satisfaction": round(feedback["satisfaction"], 1) if feedback["satisfaction"] is not None else None,
        "nps": round((feedback["promoters"] - feedback["detractors"]) * 100 / feedback["total"], 1) if feedback["total"] else None,
        "survey_responses": feedback["total"],
        "campaigns_executed": executions.count(),
        "simulated_deliveries": Communication.objects.filter(campaign__in=executions, status="simulated").count(),
        "campaign_suppressed": executions.aggregate(total=Sum("suppressed", default=0))["total"],
        "patient_lifetime_value": None,
        "care_plan_adherence": None,
    }
    if request.query_params.get("export") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="careos-kpis.csv"'
        writer = csv.writer(response)
        writer.writerow(["Start (IST)", "End (IST)", "Department ID", "Metric", "Value"])
        for label, value in metrics.items():
            writer.writerow([dates["start"], dates["end"], dates.get("department", ""), label, value])
        AuditEvent.objects.create(facility=facility, actor=request.user, action="reports.kpis_exported",
                                  subject_id=facility.pk)
        return response
    return Response({**dates, "appointments": visits, "billing": bills, "laboratory": lab, "pharmacy": pharmacy,
                     "inventory": inventory, "beds": beds, "insurance": claims, "kpis": metrics})
