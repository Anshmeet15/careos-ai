from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import Admission, Bed, Bill, InsuranceClaim, LabOrder, Medicine, PharmacyMovement, RoleAssignment, Supply, SupplyMovement, Visit
from .workflow import clean

IST = ZoneInfo("Asia/Kolkata")


class DateRange(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()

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
    dates = clean(DateRange, {"start": request.query_params.get("start", today.replace(day=1)),
                              "end": request.query_params.get("end", today)})
    start = datetime.combine(dates["start"], time.min, IST)
    end = datetime.combine(dates["end"] + timedelta(days=1), time.min, IST)

    def within(field):
        return {f"{field}__gte": start, f"{field}__lt": end}

    visits = Visit.objects.filter(patient__facility=facility, **within("scheduled_at")).aggregate(
        total=Count("pk"), cancelled=Count("pk", filter=Q(status=Visit.Status.CANCELLED)),
        completed=Count("pk", filter=Q(status=Visit.Status.COMPLETE)),
    )
    bills = Bill.objects.filter(visit__patient__facility=facility, **within("issued_at")).aggregate(
        issued=Count("pk"), total=Sum("total", default=Decimal("0.00")),
    )
    bills["total"] = str(bills["total"].quantize(Decimal("0.01")))
    lab = LabOrder.objects.filter(visit__patient__facility=facility, **within("ordered_at")).aggregate(
        ordered=Count("pk"), reviewed=Count("pk", filter=Q(reviewed_at__isnull=False)),
    )
    medicines = Medicine.objects.filter(facility=facility)
    supplies = Supply.objects.filter(facility=facility)
    pharmacy = {
        **stock_summary(medicines),
        "dispenses": PharmacyMovement.objects.filter(medicine__facility=facility, visit__isnull=False,
                                                      **within("created_at")).count(),
    }
    inventory = {
        **stock_summary(supplies),
        "issues": SupplyMovement.objects.filter(supply__facility=facility, department__isnull=False,
                                                **within("created_at")).count(),
    }
    admissions = Admission.objects.filter(patient__facility=facility)
    total_beds = Bed.objects.filter(facility=facility).count()
    occupied = admissions.filter(discharged_at__isnull=True).count()
    beds = {"total": total_beds, "occupied": occupied, "available": total_beds - occupied,
            "admitted": admissions.filter(**within("admitted_at")).count(),
            "discharged": admissions.filter(**within("discharged_at")).count()}
    claims = InsuranceClaim.objects.filter(bill__visit__patient__facility=facility, **within("created_at")).aggregate(
        total=Count("pk"), approved=Count("pk", filter=Q(status=InsuranceClaim.Status.APPROVED)),
        denied=Count("pk", filter=Q(status=InsuranceClaim.Status.DENIED)),
    )
    return Response({**dates, "appointments": visits, "billing": bills, "laboratory": lab, "pharmacy": pharmacy,
                     "inventory": inventory, "beds": beds, "insurance": claims})
