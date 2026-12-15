from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .followups import active_staff
from .front_desk import CLINIC_TIME
from .models import Enquiry, RoleAssignment
from .workflow import clean, conflict, event


class EnquiryInput(serializers.ModelSerializer):
    assignee_id = serializers.IntegerField(min_value=1)

    class Meta:
        model = Enquiry
        fields = ("name", "phone", "source", "assignee_id", "due_date", "notes")


class EnquiryUpdate(serializers.Serializer):
    assignee_id = serializers.IntegerField(min_value=1)
    due_date = serializers.DateField()
    notes = serializers.CharField(max_length=2000, allow_blank=True)
    outcome = serializers.CharField(max_length=500, allow_blank=True)
    complete = serializers.BooleanField(default=False)

    def validate(self, values):
        if values["complete"] and not values["outcome"]:
            raise serializers.ValidationError({"outcome": "Enter an outcome before completing this enquiry."})
        return values


def reception_facility(request, organization_id, facility_id):
    return facility_scope(request.user, organization_id, facility_id,
                          allowed_roles={RoleAssignment.Role.RECEPTION})[0]


def assignee_at(facility, pk):
    return get_object_or_404(active_staff(facility).filter(
        roleassignment__facility=facility, roleassignment__role=RoleAssignment.Role.RECEPTION,
    ).distinct(), pk=pk)


def present(row):
    portal = getattr(row, "portalrequest", None)
    requested = ({"doctor": portal.doctor.user_id, "department": portal.doctor.clinichours.department_id,
                  "at": portal.preferred_at} if portal and portal.preferred_at and portal.doctor
                 and hasattr(portal.doctor, "clinichours") else None)
    return {"requested": requested, **EnquiryInput(row).data, "id": row.pk, "assignee": row.assignee.get_username(),
            "patient_id": row.patient_id, "appointment_id": row.appointment_id, "outcome": row.outcome,
            "completed_at": row.completed_at}


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def collection(request, organization_id, facility_id):
    facility = reception_facility(request, organization_id, facility_id)
    if request.method == "POST":
        values = clean(EnquiryInput, request.data)
        assignee = assignee_at(facility, values.pop("assignee_id"))
        row = Enquiry.objects.create(facility=facility, assignee=assignee, **values)
        event(request, facility, "enquiry.created", row)
        return Response(present(row), status=201)
    today = timezone.localdate(timezone=CLINIC_TIME)
    period = request.query_params.get("view", "today")
    days = {"today": {"due_date": today}, "overdue": {"due_date__lt": today}, "upcoming": {"due_date__gt": today}}
    rows = Enquiry.objects.filter(facility=facility).select_related("assignee", "portalrequest__doctor__clinichours")
    if period == "completed":
        rows = rows.filter(completed_at__isnull=False).order_by("-completed_at", "-pk")
    elif period in days:
        rows = rows.filter(completed_at__isnull=True, **days[period]).order_by("due_date", "pk")
    else:
        raise serializers.ValidationError({"view": "Select today, overdue, upcoming or completed."})
    return Response([present(row) for row in rows])


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def detail(request, organization_id, facility_id, enquiry_id):
    facility = reception_facility(request, organization_id, facility_id)
    rows = Enquiry.objects.filter(facility=facility)
    if request.method == "POST":
        rows = rows.select_for_update()
    row = get_object_or_404(rows, pk=enquiry_id)
    if request.method == "GET":
        return Response(present(row))
    if row.completed_at:
        return conflict("This enquiry is already complete.")
    values = clean(EnquiryUpdate, request.data)
    if values.pop("complete"):
        row.completed_at = timezone.now()
    row.assignee = assignee_at(facility, values.pop("assignee_id"))
    for field, value in values.items():
        setattr(row, field, value)
    row.save(update_fields=["assignee", "due_date", "notes", "outcome", "completed_at"])
    event(request, facility, "enquiry.completed" if row.completed_at else "enquiry.updated", row)
    return Response(present(row))


@never_cache
@api_view(["GET"])
def assignees(request, organization_id, facility_id):
    facility = reception_facility(request, organization_id, facility_id)
    assignments = RoleAssignment.objects.filter(facility=facility, role=RoleAssignment.Role.RECEPTION,
                                                user__is_active=True).select_related("user")
    return Response([{"id": row.user_id, "username": row.user.get_username()}
                     for row in assignments.order_by("user__username")])
