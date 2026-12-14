from django.contrib.auth import authenticate, login, logout
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import AuditEvent, Department, Facility, PatientPortalAccount, RoleAssignment


def is_patient_account(user):
    return user.is_authenticated and PatientPortalAccount.objects.filter(user=user).exists()


def session_data(request):
    return {
        "username": request.user.get_username() if request.user.is_authenticated else None,
        "patientPortal": is_patient_account(request.user),
        "csrfToken": get_token(request),
    }


@never_cache
@require_GET
def session(request):
    return JsonResponse(session_data(request))


class Credentials(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=1024, trim_whitespace=False)
    workspace = serializers.ChoiceField(choices=["staff", "patient"], required=False)


@never_cache
@require_POST
@csrf_protect
def sign_in(request):
    import json

    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeError):
        return JsonResponse({"detail": "Enter a username and password."}, status=400)
    form = Credentials(data=data)
    if not form.is_valid():
        return JsonResponse({"detail": "Enter a username and password."}, status=400)
    credentials = dict(form.validated_data)
    workspace = credentials.pop("workspace", None)
    from django.core.cache import cache
    from django.utils.crypto import salted_hmac
    key = "login:" + salted_hmac("login", request.META.get("REMOTE_ADDR", "")).hexdigest()
    cache.add(key, 0, 60)
    if cache.incr(key) > 20:
        return JsonResponse({"detail": "Try again in a minute."}, status=429)
    user = authenticate(request, **credentials)
    if user is None:
        return JsonResponse({"detail": "Invalid username or password."}, status=401)
    if workspace == "staff" and is_patient_account(user):
        return JsonResponse({"detail": "Use a staff account to access CRM tools."}, status=403)
    if workspace == "patient" and not is_patient_account(user):
        return JsonResponse({"detail": "Please sign in with a patient account."}, status=403)
    login(request, user)
    if is_patient_account(user):
        request.session.set_expiry(1800)
    return JsonResponse(session_data(request))


@never_cache
@require_POST
@csrf_protect
def sign_out(request):
    logout(request)
    return JsonResponse(session_data(request))


@never_cache
@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


@never_cache
@require_GET
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"database": "unavailable"}, status=503)
    return JsonResponse({"database": "ok"})


@never_cache
@api_view(["GET"])
def facilities(request):
    rows = Facility.objects.filter(roleassignment__user=request.user).select_related("organization").distinct()
    return Response([
        {"id": row.pk, "name": row.name, "organizationId": row.organization_id, "organization": row.organization.name}
        for row in rows.order_by("organization__name", "name", "pk")
    ])


@never_cache
@api_view(["GET"])
def workspace(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    departments = Department.objects.filter(facility=facility).order_by("name", "pk")
    return Response({
        "roles": sorted(roles),
        "departments": list(departments.values("id", "name")),
    })


@never_cache
@api_view(["GET"])
def audit_history(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={RoleAssignment.Role.ADMIN})
    return Response(list(AuditEvent.objects.filter(facility=facility).values(
        "action", "subject_id", "actor_id", "created_at",
    )[:50]))
