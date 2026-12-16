"""Public content is opt-in and limited to the configured portal facility."""
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .availability import openings
from .demo_otp import demo_facility
from .models import AuditEvent, Department, DoctorProfile, Enquiry, Facility, HospitalProfile, RoleAssignment
from .patient_portal import PatientLoginThrottle
from .workflow import clean, conflict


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


def public_profiles(facility):
    allowed = Q(public_directory=True, demo=False)
    if facility.name == "Demo Main Facility" and facility.organization.name == "Synthetic Demo Hospital":
        allowed |= Q(public_directory=True, demo=True)
    if facility == demo_facility():
        allowed |= Q(demo=True)
    return DoctorProfile.objects.filter(
        allowed, assignment__facility=facility, assignment__role=RoleAssignment.Role.DOCTOR,
        assignment__user__is_active=True,
    ).exclude(display_name="")


@never_cache
@api_view(["GET"])
@permission_classes([AllowAny])
def doctor_photo(request, pk):
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    profile = get_object_or_404(public_profiles(facility), pk=pk)
    if not profile.photo:
        raise Http404
    try:
        return FileResponse(profile.photo.open("rb"))
    except FileNotFoundError as exc:
        raise Http404 from exc


class VisitRequest(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    phone = serializers.RegexField(r"^\+?[0-9]{7,15}$")
    department = serializers.IntegerField(required=False, min_value=1)
    doctor = serializers.IntegerField(required=False, min_value=1)
    preferred = serializers.DateTimeField(required=False)
    mode = serializers.ChoiceField(choices=["clinic", "video"], default="clinic")
    specialty = serializers.CharField(max_length=150, required=False)

    def validate(self, data):
        if data["mode"] == "clinic" and "preferred" not in data:
            raise serializers.ValidationError({"preferred": "Choose a visit time."})
        return data


class VisitThrottle(PatientLoginThrottle):
    scope = "visit_request"
    rate = "20/min"


class CallbackRequest(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    phone = serializers.RegexField(r"^[0-9]{10}$")


class CallbackThrottle(VisitThrottle):
    scope = "reception_callback"
    rate = "5/min"


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([CallbackThrottle])
@csrf_protect
def reception_callback(request):
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    data = clean(CallbackRequest, request.data)
    return website_enquiry(facility, data, ["Reception callback · Non-urgent"], "reception.callback_requested")


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([VisitThrottle])
@csrf_protect
def appointments(request):
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    profiles = public_profiles(facility)
    if request.method == "GET":
        rows = []
        for profile in profiles.select_related("assignment__clinichours__department").order_by("display_name"):
            row = {"id": profile.pk, "display_name": profile.display_name, "specialty": profile.specialty,
                   "subspecialty": profile.subspecialty, "credentials": profile.credentials,
                   "experience_years": profile.experience_years, "has_photo": bool(profile.photo), "demo": profile.demo,
                   "bio": profile.bio if profile.public_directory and not profile.demo else ""}
            hours = getattr(profile.assignment, "clinichours", None)
            if (hours and hours.department.facility_id == facility.pk
                    and hours.department.name in settings.PUBLIC_DEPARTMENTS):
                row["department"] = hours.department_id
                if not hours.staff_only:
                    row["next_opening"] = next(iter(openings(hours)), None)
            rows.append(row)
        return Response(rows)
    data = clean(VisitRequest, request.data)
    if data.get("preferred") and data["preferred"] <= timezone.now():
        return conflict("Choose a future date and time.")
    video = data["mode"] == "video"
    notes = ["Video consultation request" if video else "Appointment request"]
    if data.get("preferred"):
        notes.append(data["preferred"].astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y %H:%M IST"))
    else:
        notes.append("First available")
    if video and data.get("specialty"):
        specialty = data["specialty"]
        if not (profiles.filter(specialty=specialty).exists() or Department.objects.filter(
                facility=facility, name=specialty, name__in=settings.PUBLIC_DEPARTMENTS).exists()):
            return conflict("Choose a listed specialty.")
        profiles = profiles.filter(specialty=specialty)
        notes.append(specialty)
    if data.get("department"):
        department = get_object_or_404(Department, pk=data["department"], facility=facility,
                                       name__in=settings.PUBLIC_DEPARTMENTS)
        if video:
            profiles = profiles.filter(assignment__clinichours__department=department)
        notes.append(department.name)
    if data.get("doctor"):
        profile = get_object_or_404(profiles.select_related("assignment__clinichours__department"), pk=data["doctor"])
        hours = getattr(profile.assignment, "clinichours", None)
        if (video and data.get("preferred") and hours and not hours.staff_only
                and hours.department.facility_id == facility.pk
                and hours.department.name in settings.PUBLIC_DEPARTMENTS
                and data["preferred"] not in openings(hours)):
            return conflict("That time is no longer a listed opening. Reopen the request to check availability.")
        notes.append(profile.display_name)
    action = "video_consult.requested" if video else "appointment.requested"
    return website_enquiry(facility, data, notes, action)


def website_enquiry(facility, data, notes, action):
    staff = RoleAssignment.objects.filter(facility=facility, role=RoleAssignment.Role.RECEPTION,
                                           user__is_active=True).order_by("pk").first()
    if not staff:
        return conflict("Online requests are unavailable. Please call reception.")
    with transaction.atomic():
        row = Enquiry.objects.create(facility=facility, source="website", assignee=staff.user,
                                     name=data["name"], phone=data["phone"], notes=" · ".join(notes),
                                     due_date=timezone.localdate(timezone=ZoneInfo("Asia/Kolkata")))
        AuditEvent.objects.create(facility=facility, action=action, subject_id=row.pk)
    return Response({"id": row.pk}, status=201)
