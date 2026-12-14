"""Public content is opt-in and limited to the configured portal facility."""
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Department, Facility, HospitalProfile


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@csrf_protect
def hospital(request):
    if request.method == "GET" and not settings.PATIENT_PORTAL_FACILITY_ID:
        return Response({"branch": "", "profile": {}, "departments": []})
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    departments = Department.objects.filter(facility=facility, name__in=settings.PUBLIC_DEPARTMENTS)
    if request.method == "POST":
        key = serializers.IntegerField(min_value=1, max_value=2**63-1).run_validation(
            request.data.get("department") if hasattr(request.data, "get") else None
        )
        department = get_object_or_404(departments, pk=key)
        request.session["booking_department"] = department.pk
        return Response({"selected": True})
    profile = {}
    if settings.PUBLIC_HOSPITAL_PROFILE:
        profile = HospitalProfile.objects.filter(facility=facility).values(
            "name", "description", "address", "opd_hours", "reception_phone", "emergency_phone",
        ).first() or {}
    return Response({"branch": facility.name, "profile": profile,
                     "departments": list(departments.order_by("name").values("id", "name"))})
