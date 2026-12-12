from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .automation_queue import schedule
from .engagement import SurveyForm, survey
from .laboratory import open_report, report_text
from .models import (
    Bill, Department, EncounterInvoice, Facility, HospitalProfile, LabOrder, Patient, PatientPortalAccount,
    Prescription, RoleAssignment, Visit, WorkflowRule,
)
from .workflow import bill_data, clean, conflict, doctor_name, event

Role = RoleAssignment.Role


class AccountForm(serializers.Serializer):
    username = serializers.RegexField(r"^[\w.@+-]+$", max_length=150)
    password = serializers.CharField(max_length=1024, trim_whitespace=False)


class AppointmentForm(serializers.Serializer):
    department = serializers.IntegerField(min_value=1)
    doctor = serializers.IntegerField(min_value=1)
    scheduled_at = serializers.DateTimeField()


def account_for(request):
    account = PatientPortalAccount.objects.filter(user=request.user).select_related("patient__facility").first()
    if not account:
        raise PermissionDenied("This account does not have access to the patient portal.")
    return account


def active_doctors(facility):
    return RoleAssignment.objects.filter(facility=facility, role=Role.DOCTOR, user__is_active=True)


def queue_status(patient):
    """Today's position per checked-in visit. Returns counts only, never other patients' details."""
    clinic_time = ZoneInfo("Asia/Kolkata")
    start = timezone.now().astimezone(clinic_time).replace(hour=0, minute=0, second=0, microsecond=0)
    active = Visit.objects.filter(checked_in_at__gte=start,
                                  status__in=[Visit.Status.WAITING, Visit.Status.CONSULTATION])
    rows = []
    for visit in active.filter(patient=patient).select_related("department").order_by("checked_in_at", "pk"):
        ahead = 0
        if visit.status == Visit.Status.WAITING:
            ahead = active.filter(patient__facility=patient.facility, doctor_id=visit.doctor_id).filter(
                Q(status=Visit.Status.CONSULTATION) | Q(checked_in_at__lt=visit.checked_in_at)
                | Q(checked_in_at=visit.checked_in_at, pk__lt=visit.pk),
            ).count()
        rows.append({"id": visit.pk, "department": visit.department.name, "status": visit.status, "ahead": ahead})
    return rows


def contacts(facility):
    profile = HospitalProfile.objects.filter(facility=facility).first()
    return {key: getattr(profile, key, "") for key in ("emergency_phone", "reception_phone", "opd_hours", "address")}


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def provision(request, organization_id, facility_id, patient_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    if Role.RECEPTION not in roles:
        raise PermissionDenied("Patient access setup requires facility admin and reception roles.")
    patients = Patient.objects.filter(facility=facility)
    if request.method == "GET":
        patient = get_object_or_404(patients, pk=patient_id)
        account = PatientPortalAccount.objects.filter(patient=patient).select_related("user").first()
        return Response({
            "account": {"username": account.user.get_username(), "active": account.user.is_active} if account else None,
        })
    patient = get_object_or_404(patients.select_for_update(), pk=patient_id)
    if PatientPortalAccount.objects.filter(patient=patient).exists():
        return conflict("A portal account already exists for this patient.")
    data = clean(AccountForm, request.data)
    users = get_user_model()
    try:
        validate_password(data["password"], users(username=data["username"]))
        with transaction.atomic():
            user = users.objects.create_user(username=data["username"], password=data["password"])
    except PasswordError as error:
        raise ValidationError({"password": error.messages}) from error
    except IntegrityError:
        return conflict("Choose an unused username.")
    record = PatientPortalAccount.objects.create(patient=patient, user=user)
    event(request, facility, "portal.account_created", record)
    return Response({"id": record.pk}, status=201)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def home(request):
    account = account_for(request)
    patient, facility = account.patient, account.patient.facility
    if request.method == "POST":
        data = clean(AppointmentForm, request.data)
        if data["scheduled_at"] <= timezone.now():
            raise ValidationError({"scheduled_at": "Select a future appointment time."})
        Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
        department = get_object_or_404(Department, facility=facility, pk=data["department"])
        doctor = get_object_or_404(active_doctors(facility), user_id=data["doctor"])
        slot = Visit.objects.filter(patient__facility=facility, doctor_id=doctor.user_id,
                                    scheduled_at=data["scheduled_at"]).exclude(
            status__in=[Visit.Status.CANCELLED, Visit.Status.NO_SHOW],
        )
        existing = slot.filter(patient=patient, department=department).first()
        if existing:
            return Response({"id": existing.pk})
        if slot.exists():
            return conflict("This time is no longer available. Choose another time.")
        visit = Visit.objects.create(patient=patient, department=department, doctor_id=doctor.user_id,
                                    scheduled_at=data["scheduled_at"])
        schedule(facility, visit, WorkflowRule.Trigger.CONFIRMATION, WorkflowRule.Trigger.REMINDER)
        event(request, facility, "portal.appointment_booked", visit)
        return Response({"id": visit.pk}, status=201)

    reports = LabOrder.objects.filter(visit__patient=patient, released_at__isnull=False).order_by("-released_at")
    invoices = EncounterInvoice.objects.filter(visit__patient=patient, issued_at__isnull=False).prefetch_related(
        "invoicetransaction_set",
    )
    # Prescriptions stay hidden until an authorized clinician signs the visit note.
    medicines = Prescription.objects.filter(visit__patient=patient, visit__note__signed_at__isnull=False)
    return Response({
        "queue": queue_status(patient),
        "medicines": [{"id": row.pk, "name": row.medicine.name, "quantity": row.quantity,
                       "instructions": row.instructions, "visit_at": row.visit.scheduled_at, "visit_id": row.visit_id}
                      for row in medicines.select_related("medicine", "visit").order_by("-visit__scheduled_at", "pk")[:100]],
        "contacts": contacts(facility),
        "patient": patient.name,
        "facility": facility.name,
        "departments": list(Department.objects.filter(facility=facility).order_by("name").values("id", "name")),
        "doctors": [{"id": row.user_id, "name": doctor_name(row.user, [row])}
                    for row in active_doctors(facility).select_related("user", "doctorprofile").order_by("user__username")],
        "appointments": list(Visit.objects.filter(patient=patient).order_by("-scheduled_at").values(
            "id", "scheduled_at", "status", "department__name", "patientfeedback__id",
        )[:100]),
        "reports": [{"id": row.pk, "name": row.name, "result": row.result, "released_at": row.released_at,
                     "has_report": bool(row.report_file), "visit_id": row.visit_id} for row in reports[:100]],
        "bills": [{**bill_data(row), "visit_id": row.visit_id}
                  for row in Bill.objects.filter(visit__patient=patient).select_related("visit__patient")],
        "invoices": [{"id": row.pk, "visit_id": row.visit_id, "items": row.items, "total": str(row.total),
                      "receipts": [{"id": receipt.pk, "amount": str(receipt.amount), "kind": receipt.kind}
                                   for receipt in row.invoicetransaction_set.all()]} for row in invoices],
    })


@never_cache
@api_view(["GET"])
def report(request, report_id):
    account = account_for(request)
    row = get_object_or_404(LabOrder, pk=report_id, visit__patient=account.patient, released_at__isnull=False)
    return open_report(row)


@never_cache
@api_view(["GET"])
def summary(request, report_id):
    account = account_for(request)
    row = get_object_or_404(LabOrder, pk=report_id, visit__patient=account.patient, released_at__isnull=False)
    return report_text(account.patient, row)


@never_cache
@api_view(["POST"])
@transaction.atomic
def feedback(request, visit_id):
    account = account_for(request)
    visit = get_object_or_404(Visit, pk=visit_id, patient=account.patient, status=Visit.Status.COMPLETE)
    return survey(request, visit, clean(SurveyForm, request.data))
